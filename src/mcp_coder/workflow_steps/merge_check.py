"""Merge check and merge attempt shared by auto-merge, the hub and merge-pr.

Holds the pieces the three merge callers share: the PR lookup, the CI verdict
on one commit, the review judgement, the head re-read and the squash-merge
call. Results are neutral (a reason or an attempt kind); no labels, no
comments. Callers map them to their own outcomes.
"""

import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from mcp_coder.mcp_workspace_github import (
    CIResultsManager,
    CIStatusData,
    MergeResult,
    PRFeedback,
    PullRequestData,
    PullRequestManager,
)
from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflow_steps.ci_polling import _poll_for_ci_completion
from mcp_coder.workflow_steps.merge_alerts import run_alert_gate
from mcp_coder.workflow_steps.rebase import poll_mergeable_state
from mcp_coder.workflow_utils.failure_handling import exception_summary
from mcp_coder.workflow_utils.github_target import Target, manager_kwargs
from mcp_coder.workflow_utils.rate_limit import as_rate_limit

logger = logging.getLogger(__name__)

__all__ = [
    "READY_STATES",
    "AttemptKind",
    "CiVerdict",
    "MergeAttempt",
    "MergeCheck",
    "MergeReason",
    "check_ci_on_sha",
    "check_merge",
    "find_single_pr",
    "is_real_green",
    "pr_head_sha",
    "review_block",
    "squash_merge",
]

MergeReason = Literal[
    "pr_changed",
    "alerts_open",
    "alert_check_failed",
    "rate_limited",
    "dirty",
    "behind",
    "merge_failed",
    "threads",
    "changes_requested",
    "review_read_failed",
    "ci_failed",
    "ci_not_green",
    "not_mergeable",
]
CiVerdict = Literal["green", "failed", "soft"]
AttemptKind = Literal["merged", "pr_changed", "rate_limited", "refused", "error"]

READY_STATES: frozenset[str] = frozenset({"clean", "has_hooks"})

_ALERT_REASONS: dict[str, MergeReason] = {
    "check_failed": "alert_check_failed",
    "alerts": "alerts_open",
    "rate_limited": "rate_limited",
}
_STATE_REASONS: dict[str, MergeReason] = {"dirty": "dirty", "behind": "behind"}


@dataclass(frozen=True)
class MergeCheck:
    """Result of check_merge: ready (reason None) or why not.

    Attributes:
        reason: Why the PR may not be merged; None when it is ready.
        detail: Why the alert check failed, for ``alert_check_failed``; why
            the review threads could not be read, for ``review_read_failed``.
        feedback: The ``get_pr_feedback`` result the alert gate read.
        mergeable_state: The polled mergeable_state, when it was judged.
        rate_limit_reset: When the GitHub rate limit resets, for a
            ``rate_limited`` verdict of the alert gate.
    """

    reason: MergeReason | None = None
    detail: str | None = None
    feedback: PRFeedback | None = None
    mergeable_state: str | None = None
    rate_limit_reset: datetime | None = None

    @property
    def ready(self) -> bool:
        """True when no check blocks the merge."""
        return self.reason is None


@dataclass(frozen=True)
class MergeAttempt:
    """One squash-merge call: neutral kind plus the library's result.

    Attributes:
        kind: ``merged``; ``pr_changed`` for HTTP 409; ``rate_limited`` for
            HTTP 429; ``refused`` for any other refusal; ``error`` otherwise.
        result: The library's merge result, unchanged.
    """

    kind: AttemptKind
    result: MergeResult


def is_real_green(
    ci_status: CIStatusData | None, ci_ok: bool, expected_sha: str | None
) -> bool:
    """Return True only for a passed CI run on exactly ``expected_sha``.

    Args:
        ci_status: CI status from ``_poll_for_ci_completion`` (None = no CI found).
        ci_ok: Success flag from ``_poll_for_ci_completion``.
        expected_sha: Commit that must have been checked.

    Returns:
        True when CI passed and the run's ``commit_sha`` equals ``expected_sha``.
    """
    return (
        ci_status is not None
        and ci_ok
        and expected_sha is not None
        and ci_status.get("run", {}).get("commit_sha") == expected_sha
    )


def check_ci_on_sha(target: Target, branch: str, sha: str | None) -> CiVerdict:
    """Wait for CI on ``branch`` and judge the run on ``sha``. Logs nothing.

    Args:
        target: Project directory or GitHub repo URL.
        branch: Branch whose CI runs are polled.
        sha: Commit that must have been checked.

    Returns:
        ``failed`` for a finished, failed run; ``green`` for a passed run on
        exactly ``sha``; ``soft`` otherwise (no run, or not on ``sha``).
    """
    status, ok = _poll_for_ci_completion(
        CIResultsManager(**manager_kwargs(target)), branch, expected_sha=sha
    )
    if status is not None and not ok:
        return "failed"
    return "green" if is_real_green(status, ok, sha) else "soft"


def find_single_pr(target: Target, branch: str) -> PullRequestData | None:
    """Look up the branch's single open PR with a head SHA.

    Args:
        target: Project directory or GitHub repo URL.
        branch: Head branch of the PR.

    Returns:
        The PR, or None (with a warning) when there is not exactly one open
        PR or it has no head SHA.
    """
    prs = PullRequestManager(**manager_kwargs(target)).find_pull_request_by_head(branch)
    if len(prs) != 1 or not prs[0]["head_sha"]:
        logger.warning(
            "Auto-merge skipped: expected one open PR with a head SHA for %s, found %d",
            branch,
            len(prs),
        )
        return None
    return prs[0]


def pr_head_sha(target: Target, branch: str) -> str | None:
    """Re-read the branch's PR and return its head SHA.

    Args:
        target: Project directory or GitHub repo URL.
        branch: Head branch of the PR.

    Returns:
        The single open PR's ``head_sha``, or None when not exactly one PR.
    """
    prs = PullRequestManager(**manager_kwargs(target)).find_pull_request_by_head(branch)
    return prs[0]["head_sha"] if len(prs) == 1 else None


def review_block(feedback: PRFeedback) -> MergeReason | None:
    """Judge the review state of one ``get_pr_feedback`` read.

    Alert sections are ignored; the alert gate judges those. An unreadable
    comments section alone does not block: the threads carry the review state.

    Args:
        feedback: Result of ``get_pr_feedback``.

    Returns:
        ``review_read_failed``, ``threads`` or ``changes_requested``; None
        when the review state allows the merge.

    Raises:
        GitHubRateLimitError: If the threads or comments read hit a rate limit.
    """  # noqa: DOC502 - raised as a variable, type not visible to ruff
    unavailable = feedback["unavailable"]
    for section in ("threads", "comments"):
        exc = unavailable.get(section)
        if exc is not None:
            rate_limit = as_rate_limit(exc)
            if rate_limit is not None:
                raise rate_limit from exc
    if "threads" in unavailable:
        logger.warning("Review threads could not be read: %s", unavailable["threads"])
        return "review_read_failed"
    if feedback["unresolved_threads"]:
        return "threads"
    if feedback["changes_requested"]:
        return "changes_requested"
    return None


def check_merge(
    target: Target,
    branch: str,
    number: int,
    sha: str | None,
    *,
    wait_ci: bool = False,
    judge_mergeable: bool = False,
) -> MergeCheck:
    """Run the merge checks on one PR and SHA.

    Logs nothing besides the warning :func:`review_block` logs when the review
    threads could not be read.

    Order: CI wait (only ``wait_ci``), alert gate, mergeable state (only
    ``judge_mergeable``), review state of the feedback the gate read (always),
    head re-read. The first check that blocks ends it. A rate limit in the
    review read and any rate limit or 401/403 raised by GitHub propagate.

    Args:
        target: Project directory or GitHub repo URL.
        branch: Head branch of the PR.
        number: PR number.
        sha: Commit the PR head must be at; None when it is unknown.
        wait_ci: Wait for CI and require a passed run on ``sha``.
        judge_mergeable: Poll mergeable_state and require a ready state.

    Returns:
        The check result: ``reason`` None when ready, else why not.

    Raises:
        GitHubRateLimitError: If the review threads or comments read hit a
            rate limit (from :func:`review_block`).
    """  # noqa: DOC502 - raised by review_block
    if wait_ci:
        verdict = check_ci_on_sha(target, branch, sha)
        if verdict != "green":
            return MergeCheck("ci_failed" if verdict == "failed" else "ci_not_green")
    if sha is None:
        return MergeCheck("pr_changed")
    gate = run_alert_gate(target, number, sha)
    if gate.verdict != "clear":
        return MergeCheck(
            _ALERT_REASONS[gate.verdict],
            gate.detail,
            gate.feedback,
            rate_limit_reset=gate.rate_limit_reset,
        )
    state: str | None = None
    if judge_mergeable:
        state = poll_mergeable_state(target, branch)
        if state not in READY_STATES:
            return MergeCheck(
                _STATE_REASONS.get(state or "", "not_mergeable"),
                feedback=gate.feedback,
                mergeable_state=state,
            )
    # A clear gate always read the feedback.
    assert gate.feedback is not None  # noqa: S101  # nosec B101
    review = review_block(gate.feedback)
    if review == "review_read_failed":
        return MergeCheck(
            review,
            exception_summary(gate.feedback["unavailable"]["threads"]),
            gate.feedback,
            state,
        )
    if review is not None:
        return MergeCheck(review, feedback=gate.feedback, mergeable_state=state)
    if pr_head_sha(target, branch) != sha:
        return MergeCheck("pr_changed", feedback=gate.feedback, mergeable_state=state)
    return MergeCheck(feedback=gate.feedback, mergeable_state=state)


def _attempt_kind(result: MergeResult) -> AttemptKind:
    """Classify one merge result.

    Args:
        result: The library's merge result.

    Returns:
        The neutral attempt kind.
    """
    if result["outcome"] == "merged":
        return "merged"
    if result["status"] == 409:
        return "pr_changed"
    if result["status"] == 429:
        return "rate_limited"
    if result["outcome"] == "refused":
        return "refused"
    return "error"


def squash_merge(target: Target, pr: PullRequestData, sha: str) -> MergeAttempt:
    """Squash-merge ``pr`` with the SHA guard and log the attempt.

    Args:
        target: Project directory or GitHub repo URL.
        pr: The PR to merge.
        sha: Commit the PR head must still be at.

    Returns:
        The attempt's kind and the library's merge result, unchanged.
    """
    logger.log(OUTPUT, "Auto-merge: squash-merging PR #%d at %s", pr["number"], sha)
    result = PullRequestManager(**manager_kwargs(target)).merge_pull_request(
        pr["number"],
        "squash",
        sha=sha,
        commit_title=f"{pr['title']} (#{pr['number']})",
    )
    if result["outcome"] == "merged":
        logger.log(OUTPUT, "Auto-merge: PR #%d merged", pr["number"])
    return MergeAttempt(_attempt_kind(result), result)
