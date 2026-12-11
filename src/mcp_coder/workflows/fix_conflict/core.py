"""Jenkins-side execution of the merge-conflict fix.

Rebases the current branch onto its base - git-only first, then the LLM
rebase on conflict / rebase_failed - polls the resulting PR's
``mergeable_state`` until it settles, and transitions the workflow label
accordingly. Runs inside the Jenkins job's own checkout, dispatched from
``status-71:merge-conflict`` via the ``fix-conflict`` CLI verb.
"""

import logging
import time
from pathlib import Path

from mcp_coder.mcp_workspace_git import (
    extract_issue_number_from_branch,
    get_current_branch_name,
)
from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflow_steps.merge import resolve_merge_issue_number, run_auto_merge
from mcp_coder.workflow_steps.merge_finish import finish_auto_merge
from mcp_coder.workflow_steps.rebase import (
    BRANCH_MOVED_NEXT_STEP,
    BRANCH_MOVED_REASON,
    RebaseOutcome,
    _poll_mergeable_state,
)
from mcp_coder.workflow_utils.failure_handling import (
    WorkflowFailure,
    build_failure_comment,
    format_elapsed_time,
    handle_workflow_failure,
    post_issue_comment,
    run_guarded,
)
from mcp_coder.workflow_utils.label_transitions import apply_final_label
from mcp_coder.workflow_utils.phase_log import log_phase
from mcp_coder.workflows.rebase_automated import rebase_with_llm_fallback

logger = logging.getLogger(__name__)

# Plain words for every not-ok RebaseReason, for the end line and the banner.
_PLAIN_REASONS: dict[str, str] = {
    "dirty_tree": "uncommitted changes in the working tree",
    "no_base": "no base branch detected",
    "base_missing": "base branch not found on origin",
    "conflict": "rebase stopped on conflicts",
    "rebase_failed": "git rebase failed",
    "push_failed": "push failed",
    "branch_moved": "origin/{branch} has commits this checkout does not have",
}


def _plain_reason(outcome: RebaseOutcome, branch: str) -> str:
    """Return the outcome's reason in plain words, followed by ``llm_detail``.

    Args:
        outcome: The rebase outcome
        branch: Current branch, filled into ``{branch}``

    Returns:
        The plain reason (the raw reason when unknown), with
        `` - <llm_detail>`` appended when the LLM rebase left a detail.
    """
    text = _PLAIN_REASONS.get(outcome.reason, outcome.reason).format(branch=branch)
    return f"{text} - {outcome.llm_detail}" if outcome.llm_detail else text


def _ok_facts(outcome: RebaseOutcome) -> str:
    """Return the key facts of an ``ok`` outcome for the end line.

    Args:
        outcome: An ``ok`` rebase outcome

    Returns:
        ``"git-only rebase"`` when no LLM rebase ran, else the LLM rebase's
        resolved-file and regression counts.
    """
    stats = outcome.llm_stats
    if stats is None:
        return "git-only rebase"
    fixes = (
        f"{stats.regressions_fixed} regression(s) fixed"
        if stats.regressions_fixed
        else "no regressions"
    )
    return f"LLM rebase, {stats.files_resolved} file(s) resolved, {fixes}"


def _fail(project_dir: Path, verdict: str, outcome: RebaseOutcome, branch: str) -> None:
    """status-74 verdict: "Fix Conflict Failed" comment + pr_merge_conflict label."""
    files_label = (
        "Likely conflicting files"
        if outcome.reason == "conflict"
        else "Uncommitted files"
    )
    fields = [
        ("Verdict", verdict),
        ("Reason", None if outcome.ok else outcome.reason),
        ("Base", outcome.base_branch),
        (files_label, ", ".join(outcome.files) if outcome.files else None),
        ("LLM rebase", outcome.llm_detail),
        (
            "Next step",
            BRANCH_MOVED_NEXT_STEP if outcome.reason == "branch_moved" else None,
        ),
    ]
    comment = build_failure_comment(
        project_dir, title="Fix Conflict", kind="Failed", fields=fields
    )
    handle_workflow_failure(
        WorkflowFailure(
            category="pr_merge_conflict",
            stage="Merge-conflict verdict",
            message=(
                verdict
                if outcome.ok
                else f"{verdict} - {_plain_reason(outcome, branch)}"
            ),
        ),
        comment,
        project_dir,
        from_label_id="fixing_merge_conflict",
        update_issue_labels=True,
        post_issue_comments=True,
    )


def _post_branch_moved_comment(
    project_dir: Path, branch: str, outcome: RebaseOutcome
) -> None:
    """Post the settled-state comment for a rebase stopped by a moved branch."""
    issue_number = extract_issue_number_from_branch(branch)
    if issue_number is None:
        return
    comment = build_failure_comment(
        project_dir,
        title="Fix Conflict",
        kind="Failed",
        fields=[
            ("Stage", "Rebase"),
            ("Reason", BRANCH_MOVED_REASON),
            ("LLM rebase", outcome.llm_detail),
            ("Next step", BRANCH_MOVED_NEXT_STEP),
        ],
    )
    post_issue_comment(project_dir, issue_number, comment)


def run_fix_conflict_workflow(
    project_dir: Path,
    provider: str,
    mcp_config: str | None = None,
    settings_override: str | None = None,
    auto_merge: bool = False,
) -> int:
    """Rebase the current branch and resolve the merge-conflict escalation.

    With ``auto_merge``, a resolved conflict hands over to the auto-merge
    helper instead of returning to status-10; its CI poll waits for CI on
    the rebased HEAD before merging.

    Args:
        project_dir: Path to the project directory
        provider: LLM provider for the fallback rebase session
        mcp_config: MCP config path for the fallback rebase session
        settings_override: Already-resolved settings path; None uses the
            least-privilege rebase settings.
        auto_merge: Hand a resolved conflict over to the auto-merge helper.

    Returns:
        0 on status-10: a settled non-dirty state, or "unknown" after a
        successful rebase. 1 on status-74 ("dirty", no open PR, or "unknown"
        after a failed rebase; posted with a comment), when the current
        branch cannot be determined, when the status-10
        label could not be applied after one retry, or on a netted
        crash - the Jenkins shell template's watchdog line is a further
        safety net for a silent crash, this is just the reported exit code.
        With ``auto_merge``, a resolved conflict's exit code follows the
        merge outcome: 0 on merged / pr_created / failing_ci, 1 on
        pr_merge_conflict / merge_failed or a failed label write.
    """

    def body() -> int:
        started = time.monotonic()

        def total() -> str:
            return format_elapsed_time(time.monotonic() - started)

        with log_phase("branch_lookup") as phase:
            branch = get_current_branch_name(project_dir)
            if branch is None:
                phase.fail()
        if branch is None:
            logger.error("Could not determine current branch")
            return 1

        outcome = rebase_with_llm_fallback(
            project_dir, provider, mcp_config, settings_override
        )

        with log_phase("merge_verdict") as phase:
            state = _poll_mergeable_state(project_dir, branch)
            # "dirty" is GitHub's only verdict for a real unresolved merge conflict.
            verdict: str | None
            if state == "dirty":
                verdict = "still conflicting"
            elif state is None:
                verdict = "no open PR found for branch"
            elif state == "unknown" and not outcome.ok:
                verdict = "mergeable state unknown, rebase did not complete"
            else:
                verdict = None

            if verdict:
                phase.fail()
                _fail(project_dir, verdict, outcome, branch)
                return 1
        if outcome.reason == "branch_moved":
            _post_branch_moved_comment(project_dir, branch, outcome)
        if state == "unknown":
            # Safe: status-10 detection re-checks "dirty" on every poll.
            logger.log(
                OUTPUT,
                "GitHub has not computed the merge state yet; the rebase "
                "completed, so this is not a conflict",
            )
        extra = ", auto-merge next" if auto_merge else ""
        if outcome.ok:
            stats = outcome.llm_stats
            checks = (
                f", checks {format_elapsed_time(stats.checks_seconds)}" if stats else ""
            )
            logger.log(
                OUTPUT,
                "Fix conflict: ok - %s%s (%s%s)",
                _ok_facts(outcome),
                extra,
                total(),
                checks,
            )
        else:
            # push_failed can follow a completed (LLM) rebase: only the push failed.
            what = (
                "branch not pushed"
                if outcome.reason == "push_failed"
                else "rebase did not complete"
            )
            logger.warning(
                "Fix conflict: ok - %s (%s), but GitHub reports no conflict%s (%s)",
                what,
                _plain_reason(outcome, branch),
                extra,
                total(),
            )
        if auto_merge:
            issue_number = resolve_merge_issue_number(project_dir, branch)
            merge_outcome = run_auto_merge(project_dir, branch)
            return finish_auto_merge(
                project_dir,
                merge_outcome,
                from_label_id="fixing_merge_conflict",
                issue_number=issue_number,
                update_issue_labels=True,
                post_issue_comments=True,
            )
        return apply_final_label(project_dir, "fixing_merge_conflict", "pr_created")

    return run_guarded(
        body,
        project_dir=project_dir,
        from_label_id="fixing_merge_conflict",
        general_category="merge_conflict_failed",
        workflow_title="Fix Conflict",
        update_issue_labels=True,
        post_issue_comments=True,
    )
