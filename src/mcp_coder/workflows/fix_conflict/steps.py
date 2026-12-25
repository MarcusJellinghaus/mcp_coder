"""Steps of the fix_conflict workflow."""

import logging
import time

from mcp_coder.mcp_workspace_git import extract_issue_number_from_branch
from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflow_steps.notices import post_branch_moved_notice
from mcp_coder.workflow_steps.rebase import (
    BRANCH_MOVED_NEXT_STEP,
    RebaseOutcome,
    comment_reason,
    plain_reason,
    poll_mergeable_state,
    rebase_with_llm_fallback,
)
from mcp_coder.workflow_utils.failure_handling import (
    WorkflowAbort,
    format_elapsed_time,
)
from mcp_coder.workflow_utils.phase_log import log_phase
from mcp_coder.workflow_utils.runtime import RunContext

logger = logging.getLogger(__name__)

# Verdict and Reason when the LLM rebase stopped on its checks; the branch was reset.
CHECK_PROBLEM_TEXTS: dict[str, tuple[str, str]] = {
    "could_not_run": (
        "checks could not run, branch reset",
        "checks could not run after the LLM rebase",
    ),
    "still_failing": (
        "checks still fail, branch reset",
        "checks still fail after the LLM's fixes",
    ),
}


def rebase_onto_base(run: RunContext) -> RebaseOutcome:
    """Rebase the checked-out branch onto its base: git-only, then the LLM.

    Args:
        run: The run context.

    Returns:
        The rebase outcome.
    """
    return rebase_with_llm_fallback(
        run.project_dir, run.provider, run.mcp_config, run.settings_file
    )


def verdict_for(state: str | None, outcome: RebaseOutcome) -> str | None:
    """Return the failure verdict for the PR's settled merge state.

    Args:
        state: The PR's ``mergeable_state``; ``None`` when no open PR exists.
        outcome: The rebase outcome.

    Returns:
        The verdict text, or ``None`` when the conflict counts as resolved.
    """
    # "dirty" is GitHub's only verdict for a real unresolved merge conflict.
    if state == "dirty":
        texts = CHECK_PROBLEM_TEXTS.get(outcome.check_problem or "")
        return texts[0] if texts else "still conflicting"
    if state is None:
        return "no open PR found for branch"
    if state == "unknown" and not outcome.ok:
        return "mergeable state unknown, rebase did not complete"
    return None


def merge_verdict(
    run: RunContext, branch: str, outcome: RebaseOutcome, retry: bool = False
) -> tuple[str | None, str | None]:
    """Poll the PR's merge state and judge it, inside the ``merge_verdict`` phase.

    The phase ends with ``error`` when a verdict remains and no retry
    follows, so a successful second round shows no failed phase.

    Args:
        run: The run context.
        branch: The PR's head branch.
        outcome: The rebase outcome.
        retry: A ``dirty`` state is followed by a second rebase round.

    Returns:
        The settled ``mergeable_state`` (``None`` when no open PR exists) and
        the verdict (``None`` when the conflict counts as resolved).
    """
    with log_phase("merge_verdict") as phase:
        state = poll_mergeable_state(run.project_dir, branch)
        verdict = verdict_for(state, outcome)
        if verdict and not (retry and state == "dirty"):
            phase.fail()
    return state, verdict


def log_second_round(run: RunContext) -> None:
    """Log that the PR is still conflicting after an ok rebase and push.

    The base branch moved during the run; a second rebase round follows.

    Args:
        run: The run context (unused).
    """
    del run
    logger.log(
        OUTPUT,
        "PR still conflicting after the push; the base branch moved during "
        "the run - starting a second rebase round",
    )


def verdict_abort(verdict: str, outcome: RebaseOutcome, branch: str) -> WorkflowAbort:
    """Build the abort reporting ``verdict``; the script raises it.

    Args:
        verdict: The verdict from :func:`verdict_for`.
        outcome: The rebase outcome.
        branch: The PR's head branch.

    Returns:
        A ``general`` abort whose fields form the verdict comment.
    """
    files_label = (
        "Likely conflicting files"
        if outcome.reason == "conflict"
        else "Uncommitted files"
    )
    # A check problem is named as such, never as a conflict.
    texts = CHECK_PROBLEM_TEXTS.get(outcome.check_problem or "")
    if texts:
        reason = texts[1]
        detail = outcome.llm_detail
        plain = f"{reason} - {detail}" if detail else reason
    else:
        reason = comment_reason(outcome)
        plain = plain_reason(outcome, branch)
    fields = (
        ("Verdict", verdict),
        ("Reason", None if outcome.ok else reason),
        ("Base", outcome.base_branch),
        (files_label, ", ".join(outcome.files) if outcome.files else None),
        ("LLM rebase", outcome.llm_detail),
        (
            "Next step",
            BRANCH_MOVED_NEXT_STEP if outcome.reason == "branch_moved" else None,
        ),
    )
    message = verdict if outcome.ok else f"{verdict} - {plain}"
    return WorkflowAbort("general", "Merge-conflict verdict", message, fields=fields)


def notify_branch_moved(run: RunContext, branch: str, outcome: RebaseOutcome) -> None:
    """Post the notice for a rebase stopped by a moved branch; the run continues.

    Args:
        run: The run context.
        branch: The PR's head branch; its issue number gets the comment.
        outcome: The ``branch_moved`` rebase outcome.
    """
    post_branch_moved_notice(
        run,
        issue_number=extract_issue_number_from_branch(branch),
        stage="Rebase",
        llm_detail=outcome.llm_detail,
    )


def log_merge_state_unknown(run: RunContext) -> None:
    """Log that GitHub has not computed the merge state after a completed rebase.

    Safe to continue: status-10 detection re-checks ``dirty`` on every poll.

    Args:
        run: The run context (unused).
    """
    del run
    logger.log(
        OUTPUT,
        "GitHub has not computed the merge state yet; the rebase "
        "completed, so this is not a conflict",
    )


def log_end_line(run: RunContext, outcome: RebaseOutcome, branch: str) -> None:
    """Log the ``Fix conflict: ok`` end line, before any label or merge.

    OUTPUT for an ``ok`` rebase; WARNING when the rebase did not complete but
    GitHub reports no conflict.

    Args:
        run: The run context; ``auto_merge`` and ``start_time`` are used.
        outcome: The rebase outcome.
        branch: The PR's head branch.
    """
    extra = ", auto-merge next" if run.auto_merge else ""
    total = format_elapsed_time(time.time() - run.start_time)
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
            total,
            checks,
        )
        return
    # push_failed can follow a completed (LLM) rebase: only the push failed.
    what = (
        "branch not pushed"
        if outcome.reason == "push_failed"
        else "rebase did not complete"
    )
    logger.warning(
        "Fix conflict: ok - %s (%s), but GitHub reports no conflict%s (%s)",
        what,
        plain_reason(outcome, branch),
        extra,
        total,
    )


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
