"""Auto-merge workflow step of the bot, for a project directory.

Squash-merges a branch's PR once the shared merge check in
:mod:`mcp_coder.workflow_steps.merge_check` passes (CI really green on the
HEAD commit, alert gate clear, no open review, PR head unchanged), with one
mechanical rebase + retry when GitHub reports the PR ``dirty`` or ``behind``.
Maps the neutral check and attempt results to the label the issue ends on,
the failure comment fields and the exit flag. LLM-free; shared by create-pr,
fix-ci and fix-conflict.
"""

import logging
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from mcp_coder.mcp_workspace_git import (
    extract_issue_number_from_branch,
    get_latest_commit_sha,
)
from mcp_coder.mcp_workspace_github import (
    GithubException,
    IssueBranchManager,
    MergeResult,
    PullRequestData,
)
from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflow_steps.merge_check import (
    MergeAttempt,
    MergeCheck,
    MergeReason,
    check_merge,
    find_single_pr,
    squash_merge,
)
from mcp_coder.workflow_steps.rebase import (
    BRANCH_MOVED_NEXT_STEP,
    RebaseOutcome,
    comment_reason,
    poll_mergeable_state,
    rebase_and_push_or_reset,
)
from mcp_coder.workflow_utils.branch_linkage import is_branch_linked_to_issue
from mcp_coder.workflow_utils.failure_handling import CommentField, exception_summary
from mcp_coder.workflow_utils.phase_log import log_phase
from mcp_coder.workflow_utils.rate_limit import as_rate_limit, log_rate_limit_stop

logger = logging.getLogger(__name__)

__all__ = [
    "MergeOutcome",
    "auth_failed_fields",
    "merge_failed_fields",
    "resolve_merge_issue_number",
    "run_auto_merge",
]


_EXIT_1_LABELS = frozenset({"pr_merge_conflict", "merge_failed"})
"""Labels whose outcome fails the run unless ``MergeOutcome.failed`` says otherwise."""


@dataclass(frozen=True)
class MergeOutcome:
    """Final label of an auto-merge attempt plus comment fields for 74 / 99f.

    Attributes:
        label_id: Internal id of the label the issue should end on.
        comment_fields: Fields for the failure comment; non-empty for
            ``merge_failed``, ``pr_merge_conflict`` and for ``pr_created``
            with reason ``review_read_failed``.
        reason: Why the PR was not merged; None for ``merged`` and for the
            outcomes only the bot path produces (``failing_ci``, soft-pass
            ``pr_created``, ``pr_merge_conflict``). Excluded from equality.
        rate_limit_reset: When the GitHub rate limit resets, if known, for
            ``reason == "rate_limited"``. Excluded from equality.
        failed: Explicit exit flag; None leaves it to the label (see
            :attr:`exit_failure`). True for an unreadable review state, which
            keeps ``pr_created`` but fails the run. Excluded from equality.
    """

    label_id: str
    comment_fields: tuple[CommentField, ...] = ()
    reason: MergeReason | None = field(default=None, compare=False)
    rate_limit_reset: datetime | None = field(default=None, compare=False)
    failed: bool | None = field(default=None, compare=False)

    @property
    def exit_failure(self) -> bool:
        """The explicit flag when set, else whether the label is an exit-1 label."""
        if self.failed is not None:
            return self.failed
        return self.label_id in _EXIT_1_LABELS


@log_phase("issue_resolution")
def resolve_merge_issue_number(project_dir: Path, branch: str) -> int | None:
    """Resolve the issue whose label an auto-merge should write. Never raises.

    Args:
        project_dir: Path to the project directory.
        branch: Current branch name.

    Returns:
        The branch-name issue number when the branch is linked to it or the
        linkage lookup failed; None when the branch carries no number or is
        not linked (label write skipped).
    """
    number = extract_issue_number_from_branch(branch)
    if number is None:
        logger.warning(
            "No issue number in branch %s - auto-merge label write skipped", branch
        )
        return None
    try:
        linked = is_branch_linked_to_issue(
            IssueBranchManager(project_dir=project_dir), number, branch
        )
    except Exception:  # pylint: disable=broad-exception-caught
        linked = None
    if linked is False:
        logger.warning(
            "Branch %s is not linked to issue #%d - auto-merge label write skipped",
            branch,
            number,
        )
        return None
    return number


def merge_failed_fields(
    result: MergeResult,
    state: str | None = None,
    rebase: RebaseOutcome | None = None,
) -> tuple[CommentField, ...]:
    """Build the ``merge_failed`` comment fields of a refused or failed merge.

    Args:
        result: The last merge attempt.
        state: The PR's mergeable_state, when it was polled.
        rebase: The failed rebase, if one was attempted.

    Returns:
        Stage, Error, Merge outcome, HTTP status and Mergeable state; after a
        failed rebase also Reason and Base, plus Next step for a moved branch.
    """
    status = result["status"]
    fields: list[CommentField] = [
        ("Stage", "Auto-merge"),
        ("Error", result["message"]),
        ("Merge outcome", result["outcome"]),
        ("HTTP status", str(status) if status is not None else None),
        ("Mergeable state", state),
    ]
    if rebase is not None:
        fields += [("Reason", comment_reason(rebase)), ("Base", rebase.base_branch)]
        if rebase.reason == "branch_moved":
            fields.append(("Next step", BRANCH_MOVED_NEXT_STEP))
    return tuple(fields)


def auth_failed_fields(exc: Exception) -> tuple[CommentField, ...]:
    """Build the ``merge_failed`` comment fields of a 401/403 from GitHub.

    Args:
        exc: The ``GithubException`` GitHub raised.

    Returns:
        Stage and Error.
    """
    return (("Stage", "Auto-merge"), ("Error", exception_summary(exc)))


def _failed(
    result: MergeResult,
    state: str | None = None,
    rebase: RebaseOutcome | None = None,
) -> MergeOutcome:
    """Build a ``merge_failed`` outcome from the merge (and rebase) results.

    Args:
        result: The last merge attempt.
        state: The PR's mergeable_state, when it was polled.
        rebase: The failed rebase, if one was attempted.

    Returns:
        MergeOutcome with label ``merge_failed`` and its comment fields.
    """
    logger.warning(
        "Auto-merge failed: %s (outcome=%s, status=%s, mergeable_state=%s)",
        result["message"],
        result["outcome"],
        result["status"],
        state,
    )
    return MergeOutcome(
        "merge_failed",
        merge_failed_fields(result, state, rebase),
        reason="merge_failed",
    )


def _conflict_fields(rebase: RebaseOutcome) -> tuple[CommentField, ...]:
    """Build the ``pr_merge_conflict`` comment fields for a conflicting rebase.

    Args:
        rebase: The rebase outcome with reason ``conflict``.

    Returns:
        Comment fields naming the base and the likely conflicting files.
    """
    return (
        ("Stage", "Auto-merge rebase"),
        ("Reason", comment_reason(rebase)),
        ("Base", rebase.base_branch),
        ("Likely conflicting files", ", ".join(rebase.files) or None),
    )


def _check_outcome(check: MergeCheck, number: int, sha: str | None) -> MergeOutcome:
    """Map a merge check that blocks the merge to the bot's outcome.

    Args:
        check: The blocking check result.
        number: PR number, for the review log lines.
        sha: Commit the check ran on.

    Returns:
        ``failing_ci`` for failed CI; ``merge_failed`` for a failed alert
        check; ``pr_created`` otherwise, with the check's reason, plus the
        comment fields and ``failed=True`` for an unreadable review state.
    """
    if check.reason == "ci_failed":
        logger.log(OUTPUT, "Auto-merge: CI failed on %s", sha)
        return MergeOutcome("failing_ci")
    if check.reason == "ci_not_green":
        logger.warning("Auto-merge skipped: no passed CI run for %s (soft pass)", sha)
        return MergeOutcome("pr_created")
    if check.reason == "alert_check_failed":
        detail = check.detail or "unknown"
        logger.warning("Auto-merge alert check failed: %s", detail)
        return MergeOutcome(
            "merge_failed",
            (("Stage", "Auto-merge alert check"), ("Error", detail)),
            reason="alert_check_failed",
        )
    if check.reason == "threads":
        logger.log(
            OUTPUT,
            "Auto-merge: PR #%d has unresolved review threads — not merging",
            number,
        )
    elif check.reason == "changes_requested":
        logger.log(
            OUTPUT,
            "Auto-merge: PR #%d has a changes-requested review — not merging",
            number,
        )
    elif check.reason == "review_read_failed":
        return MergeOutcome(
            "pr_created",
            (("Stage", "Auto-merge review check"), ("Error", check.detail)),
            reason="review_read_failed",
            failed=True,
        )
    elif check.reason == "pr_changed":
        logger.warning("Auto-merge skipped: PR head no longer matches verified %s", sha)
    return MergeOutcome(
        "pr_created", reason=check.reason, rate_limit_reset=check.rate_limit_reset
    )


def _attempt_outcome(attempt: MergeAttempt) -> MergeOutcome:
    """Map the final merge attempt to the bot's outcome.

    Args:
        attempt: The last squash-merge call.

    Returns:
        ``merged``; ``pr_created`` for a 409 or a 429; else ``merge_failed``.
    """
    if attempt.kind == "merged":
        return MergeOutcome("merged")
    if attempt.kind == "pr_changed":
        logger.warning("Auto-merge skipped: PR changed (409)")
        return MergeOutcome("pr_created", reason="pr_changed")
    if attempt.kind == "rate_limited":
        logger.warning("Auto-merge stopped: GitHub returned 429")
        return MergeOutcome("pr_created", reason="rate_limited")
    return _failed(attempt.result)


def _exception_outcome(exc: Exception) -> MergeOutcome:
    """Map a GitHub rate limit or a 401/403 to an outcome; re-raise the rest.

    Args:
        exc: The exception raised during the auto-merge.

    Returns:
        ``pr_created`` / ``rate_limited`` with the reset time, or
        ``merge_failed`` with the auth comment fields.

    Raises:
        Exception: ``exc`` itself when it is neither.
    """  # noqa: DOC502 - raised as a variable, type not visible to ruff
    rate_limit = as_rate_limit(exc)
    if rate_limit is not None:
        log_rate_limit_stop(rate_limit)
        return MergeOutcome(
            "pr_created", reason="rate_limited", rate_limit_reset=rate_limit.reset_at
        )
    status_code = exc.status if isinstance(exc, GithubException) else None
    if status_code in (401, 403):
        logger.warning("Auto-merge failed: %s", exception_summary(exc))
        return MergeOutcome(
            "merge_failed", auth_failed_fields(exc), reason="merge_failed"
        )
    raise exc


def _merge_with_rebase(
    project_dir: Path, branch: str, pr: PullRequestData, verified_sha: str | None
) -> MergeOutcome:
    """Check and merge the PR; on a ``dirty`` / ``behind`` refusal rebase once.

    Args:
        project_dir: Path to the project directory.
        branch: Head branch of the PR.
        pr: The branch's single open PR.
        verified_sha: Commit already seen really green; skips the first CI poll.

    Returns:
        The bot's outcome.
    """
    sha = verified_sha
    rebased = False
    while True:
        wait_ci = sha is None
        if wait_ci:
            sha = get_latest_commit_sha(project_dir)
        check = check_merge(project_dir, branch, pr["number"], sha, wait_ci=wait_ci)
        if not check.ready or sha is None:
            return _check_outcome(check, pr["number"], sha)
        merge = squash_merge(project_dir, pr, sha)
        if merge.kind != "refused" or rebased:
            return _attempt_outcome(merge)

        state = poll_mergeable_state(project_dir, branch)
        if state not in ("dirty", "behind"):
            return _failed(merge.result, state)
        logger.log(OUTPUT, "Auto-merge: PR is %s, rebasing once", state)
        rebase = rebase_and_push_or_reset(
            project_dir, branch, "Auto-merge: ", warn=False
        )
        if rebase.reason == "conflict":
            return MergeOutcome("pr_merge_conflict", _conflict_fields(rebase))
        if not rebase.ok:
            return _failed(merge.result, state, rebase)
        # Re-poll CI on the new HEAD; the PR object is stale, no head comparison.
        rebased = True
        sha = None


@log_phase("auto_merge")
def run_auto_merge(
    project_dir: Path, branch: str, *, verified_sha: str | None = None
) -> MergeOutcome:
    """Squash-merge the branch's PR once the shared merge check passes.

    Each attempt runs :func:`check_merge` (CI wait when no SHA is verified,
    alert gate, review state, head check) and then the squash merge. A refused
    merge on a ``dirty`` / ``behind`` PR is rebased once and retried on the
    new HEAD.

    An unresolved review thread or a standing changes-requested review ends
    on ``pr_created`` (exit 0, no comment); an unreadable review state ends on
    ``pr_created`` with a failure comment and ``failed=True`` (exit 1).

    A GitHub rate limit (also one in the review read) or a 401/403
    ``GithubException`` is mapped to an outcome; any other exception
    propagates to the caller.

    Args:
        project_dir: Path to the project directory.
        branch: Head branch of the PR.
        verified_sha: Commit the caller already saw really green; skips the
            first CI poll.

    Returns:
        MergeOutcome with label ``merged``, ``pr_created``, ``failing_ci``,
        ``pr_merge_conflict`` or ``merge_failed``.
    """
    try:
        pr = find_single_pr(project_dir, branch)
        if pr is None:
            return MergeOutcome("pr_created", reason="pr_changed")
        if verified_sha is not None and pr["head_sha"] != verified_sha:
            logger.warning(
                "Auto-merge skipped: PR head no longer matches verified %s",
                verified_sha,
            )
            return MergeOutcome("pr_created", reason="pr_changed")
        return _merge_with_rebase(project_dir, branch, pr, verified_sha)
    except Exception as exc:  # pylint: disable=broad-exception-caught
        return _exception_outcome(exc)
