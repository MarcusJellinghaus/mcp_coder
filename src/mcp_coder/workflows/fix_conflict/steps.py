"""Steps of the fix_conflict workflow."""

import logging
import time
from collections.abc import Sequence
from pathlib import Path

from mcp_coder.mcp_workspace_git import (
    extract_issue_number_from_branch,
    get_latest_commit_sha,
    get_remote_branch_commit_sha,
)
from mcp_coder.mcp_workspace_github import PullRequestManager
from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflow_steps.notices import post_branch_moved_notice
from mcp_coder.workflow_steps.rebase import (
    BRANCH_MOVED_NEXT_STEP,
    RESTORE_FAILED_NOTE,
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
from mcp_coder.workflow_utils.github_target import manager_kwargs
from mcp_coder.workflow_utils.label_transitions import apply_final_label
from mcp_coder.workflow_utils.phase_log import log_phase
from mcp_coder.workflow_utils.rate_limit import raise_if_rate_limited
from mcp_coder.workflow_utils.runtime import RunContext

logger = logging.getLogger(__name__)

# Verdict and Reason when the LLM rebase stopped on its checks; the verdict
# gets the reset outcome appended by ``_check_problem_verdict``.
CHECK_PROBLEM_TEXTS: dict[str, tuple[str, str]] = {
    "could_not_run": (
        "checks could not run",
        "checks could not run after the LLM rebase",
    ),
    "still_failing": (
        "checks still fail",
        "checks still fail after the LLM's fixes",
    ),
}


def _check_problem_verdict(outcome: RebaseOutcome) -> str | None:
    """Return the check-problem verdict with the reset outcome, or None.

    The verdict claims a reset only when the engine did not report a failed
    restore, so it never contradicts the ``LLM rebase`` line.

    Args:
        outcome: The rebase outcome.

    Returns:
        E.g. ``"checks still fail, branch reset"`` or ``"checks still fail,
        branch reset FAILED"``; None without a check problem.
    """
    texts = CHECK_PROBLEM_TEXTS.get(outcome.check_problem or "")
    if texts is None:
        return None
    reset_failed = RESTORE_FAILED_NOTE in (outcome.llm_detail or "")
    return f"{texts[0]}, branch reset{' FAILED' if reset_failed else ''}"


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
        return _check_problem_verdict(outcome) or "still conflicting"
    if state is None:
        return "no open PR found for branch"
    if state == "unknown" and not outcome.ok:
        return "mergeable state unknown, rebase did not complete"
    return None


def head_sha(run: RunContext) -> str | None:
    """Return the full SHA of HEAD, or None when it cannot be read.

    Args:
        run: The run context.

    Returns:
        The full SHA of HEAD, or None.
    """
    return get_latest_commit_sha(run.project_dir)


def find_merged_pr(
    project_dir: Path, branch: str, shas: Sequence[str | None]
) -> int | None:
    """Return the number of a merged PR whose head is one of ``shas`` or ``origin/<branch>``.

    Each distinct SHA is looked up on its own; a failed lookup is a warning
    and the next SHA may still find the PR. A rate limit propagates.

    Args:
        project_dir: Path to the project directory.
        branch: The PR's head branch.
        shas: Full commit SHAs to try; ``None`` entries are skipped.

    Returns:
        The PR number of the first hit, or None when none is found or every
        lookup failed.
    """
    remote = get_remote_branch_commit_sha(project_dir, branch)
    candidates = dict.fromkeys(sha for sha in [*shas, remote] if sha)
    for sha in candidates:
        try:
            number = PullRequestManager(
                **manager_kwargs(project_dir)
            ).find_merged_pr_by_head_sha(sha)
        except Exception as exc:  # pylint: disable=broad-exception-caught  # another SHA may still answer
            raise_if_rate_limited(exc)
            logger.warning("Merged-PR lookup failed for %s: %s", sha[:7], exc)
            continue
        if number:
            return number
    return None


def merge_verdict(
    run: RunContext,
    branch: str,
    outcome: RebaseOutcome,
    shas: Sequence[str | None],
    retry: bool = False,
) -> tuple[str | None, str | None, int | None]:
    """Poll the PR's merge state and judge it, inside the ``merge_verdict`` phase.

    When no open PR exists, a merged PR with one of ``shas`` (or
    ``origin/<branch>``) as head is looked up; a found PR leaves no verdict.
    The phase ends with ``error`` when a verdict remains and no retry
    follows, so a successful second round shows no failed phase.

    Args:
        run: The run context.
        branch: The PR's head branch.
        outcome: The rebase outcome.
        shas: Full HEAD SHAs seen during the run, for the merged-PR lookup.
        retry: A ``dirty`` state is followed by a second rebase round.

    Returns:
        The settled ``mergeable_state`` (``None`` when no open PR exists),
        the verdict (``None`` when the conflict counts as resolved or the PR
        is merged) and the merged PR's number (set only when no open PR
        exists and a merged one was found).
    """
    merged_pr: int | None = None
    with log_phase("merge_verdict") as phase:
        state = poll_mergeable_state(run.project_dir, branch)
        verdict = verdict_for(state, outcome)
        if state is None:
            merged_pr = find_merged_pr(run.project_dir, branch, shas)
            if merged_pr:
                verdict = None
        if verdict and not (retry and state == "dirty"):
            phase.fail()
    return state, verdict, merged_pr


def end_as_merged(run: RunContext, branch: str, pr_number: int) -> int:
    """End the run for a PR that is already merged: ``merged`` label, no auto-merge.

    The issue number comes from the branch name and is passed explicitly, so
    the branch-linkage check (which fails after a merge) is skipped.

    Args:
        run: The run context.
        branch: The PR's head branch.
        pr_number: The merged PR's number.

    Returns:
        0, or ``apply_final_label``'s exit code (1 after its retry).
    """
    logger.log(OUTPUT, "Fix conflict: PR #%d is already merged", pr_number)
    issue = extract_issue_number_from_branch(branch)
    if issue is None:
        logger.warning("No issue number in branch %s - merged label skipped", branch)
        return 0
    if not run.update_issue_labels:
        return 0
    return apply_final_label(
        run.project_dir, run.definition.busy_label_id, "merged", issue
    )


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
