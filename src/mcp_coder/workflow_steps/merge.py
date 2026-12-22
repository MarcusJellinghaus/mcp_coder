"""Auto-merge workflow step.

Squash-merges a branch's PR once CI has really passed on its HEAD commit,
with one mechanical rebase + retry when GitHub reports the PR ``dirty`` or
``behind``. An alert gate before each merge call waits for CodeQL and refuses
a PR with an open code-scanning alert. LLM-free; shared by create-pr, fix-ci
and fix-conflict.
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
)
from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflow_steps.merge_alerts import run_alert_gate
from mcp_coder.workflow_steps.merge_check import (
    MergeReason,
    check_ci_on_sha,
    find_single_pr,
    pr_head_sha,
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
from mcp_coder.workflow_utils.github_target import Target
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


@dataclass(frozen=True)
class MergeOutcome:
    """Final label of an auto-merge attempt plus comment fields for 74 / 99f.

    Attributes:
        label_id: Internal id of the label the issue should end on.
        comment_fields: Fields for the failure comment; non-empty only for
            ``merge_failed`` and ``pr_merge_conflict``.
        reason: Why the PR was not merged; None for ``merged`` and for the
            outcomes only the bot path produces (``failing_ci``, soft-pass
            ``pr_created``, ``pr_merge_conflict``). Excluded from equality.
        rate_limit_reset: When the GitHub rate limit resets, if known, for
            ``reason == "rate_limited"``. Excluded from equality.
    """

    label_id: str
    comment_fields: tuple[CommentField, ...] = ()
    reason: MergeReason | None = field(default=None, compare=False)
    rate_limit_reset: datetime | None = field(default=None, compare=False)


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
    *,
    reason: MergeReason = "merge_failed",
    extra: tuple[CommentField, ...] = (),
) -> MergeOutcome:
    """Build a ``merge_failed`` outcome from the merge (and rebase) results.

    Args:
        result: The last merge attempt.
        state: The PR's mergeable_state, when it was polled.
        rebase: The failed rebase, if one was attempted.
        reason: The outcome's reason.
        extra: Comment fields appended at the end (repo-URL mode: branch, PR).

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
        merge_failed_fields(result, state, rebase) + extra,
        reason=reason,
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


def _alert_check_failed(reason: str, *, url_mode: bool = False) -> MergeOutcome:
    """Build the outcome for a failed alert check.

    Args:
        reason: Why the alert check failed.
        url_mode: Repo-URL mode: the issue keeps ``pr_created``, no comment.

    Returns:
        MergeOutcome with label ``merge_failed`` and its comment fields, or
        ``pr_created`` without fields in repo-URL mode.
    """
    logger.warning("Auto-merge alert check failed: %s", reason)
    if url_mode:
        return MergeOutcome("pr_created", reason="alert_check_failed")
    return MergeOutcome(
        "merge_failed",
        (("Stage", "Auto-merge alert check"), ("Error", reason)),
        reason="alert_check_failed",
    )


def _check_alert_gate(target: Target, pr_number: int, sha: str) -> MergeOutcome | None:
    """Refuse the merge on an open code-scanning alert or a failed alert check.

    A rate limit or a 401/403 ``GithubException`` raised here propagates to the
    handler in :func:`run_auto_merge`. A failed alert check is ``merge_failed``
    for a project directory and ``pr_created`` for a repo URL.

    Args:
        target: Project directory or GitHub repo URL.
        pr_number: Number of the PR.
        sha: Commit about to be merged.

    Returns:
        The outcome that blocks the merge, or None to merge.
    """
    gate = run_alert_gate(target, pr_number, sha)
    if gate.verdict == "check_failed":
        return _alert_check_failed(
            gate.detail or "unknown", url_mode=isinstance(target, str)
        )
    if gate.verdict == "alerts":
        return MergeOutcome("pr_created", reason="alerts_open")
    if gate.verdict == "rate_limited":
        return MergeOutcome(
            "pr_created", reason="rate_limited", rate_limit_reset=gate.rate_limit_reset
        )
    return None


@log_phase("auto_merge")
def run_auto_merge(  # pylint: disable=too-many-return-statements  # noqa: C901  # complexity baseline, #1891
    target: Target, branch: str, *, verified_sha: str | None = None
) -> MergeOutcome:
    """Squash-merge the branch's PR once CI really passed on its HEAD.

    Every merge attempt first passes the alert gate: an open code-scanning
    alert ends at ``pr_created``, a failed alert check at ``merge_failed``.

    A repo-URL ``target`` never touches a checkout: it requires
    ``verified_sha``, and a failed alert check, a 409 on the merge call or a
    ``dirty`` / ``behind`` PR end at ``pr_created`` without a rebase. Its
    ``merge_failed`` comment fields name the branch and the PR.

    A GitHub rate limit or a 401/403 ``GithubException`` is mapped to an
    outcome; any other exception propagates to the caller.

    Args:
        target: Project directory or GitHub repo URL.
        branch: Head branch of the PR.
        verified_sha: Commit the caller already saw really green; skips the
            first CI poll. Required for a repo URL.

    Returns:
        MergeOutcome with label ``merged``, ``pr_created``, ``failing_ci``,
        ``pr_merge_conflict`` or ``merge_failed``.

    Raises:
        ValueError: If ``target`` is a repo URL and ``verified_sha`` is None.
    """
    url_mode = isinstance(target, str)
    extra: tuple[CommentField, ...] = ()
    if url_mode:
        if verified_sha is None:
            raise ValueError("repo-URL mode needs verified_sha")
        extra = (("Branch", f"{branch} @ {verified_sha[:7]}"),)
    try:
        pr = find_single_pr(target, branch)
        if pr is None:
            return MergeOutcome("pr_created", reason="pr_changed")
        if url_mode:
            extra += (("PR", f"#{pr['number']}"),)
        sha = verified_sha
        for attempt in (1, 2):
            # A repo URL always has a sha here: it is required and attempt 2
            # is never reached.
            if sha is None and isinstance(target, Path):
                sha = get_latest_commit_sha(target)
                verdict = check_ci_on_sha(target, branch, sha)
                if verdict == "failed":
                    logger.log(OUTPUT, "Auto-merge: CI failed on %s", sha)
                    return MergeOutcome("failing_ci")
                if verdict == "soft":
                    logger.warning(
                        "Auto-merge skipped: no passed CI run for %s (soft pass)", sha
                    )
                    return MergeOutcome("pr_created")
            if sha is None or pr_head_sha(target, branch) != sha:
                logger.warning(
                    "Auto-merge skipped: PR head no longer matches verified %s", sha
                )
                return MergeOutcome("pr_created", reason="pr_changed")

            blocked = _check_alert_gate(target, pr["number"], sha)
            if blocked is not None:
                return blocked

            result = squash_merge(target, pr, sha).result
            if result["outcome"] == "merged":
                return MergeOutcome("merged")
            if result["outcome"] == "error" and result["status"] == 429:
                logger.warning("Auto-merge stopped: GitHub returned 429")
                return MergeOutcome("pr_created", reason="rate_limited")
            if url_mode and result["status"] == 409:
                logger.warning("Auto-merge skipped: PR changed (409)")
                return MergeOutcome("pr_created", reason="pr_changed")
            if result["outcome"] == "error" or result["status"] == 409 or attempt == 2:
                return _failed(
                    result,
                    reason="pr_changed" if result["status"] == 409 else "merge_failed",
                    extra=extra,
                )

            state = poll_mergeable_state(target, branch)
            if state not in ("dirty", "behind"):
                return _failed(result, state, extra=extra)
            if not isinstance(target, Path):
                logger.warning("Auto-merge skipped: PR is %s", state)
                return MergeOutcome(
                    "pr_created", reason="dirty" if state == "dirty" else "behind"
                )

            logger.log(OUTPUT, "Auto-merge: PR is %s, rebasing once", state)
            rebase = rebase_and_push_or_reset(
                target, branch, "Auto-merge: ", warn=False
            )
            if rebase.reason == "conflict":
                return MergeOutcome("pr_merge_conflict", _conflict_fields(rebase))
            if not rebase.ok:
                return _failed(result, state, rebase)
            sha = None  # re-poll CI on the new HEAD
    except Exception as exc:
        rate_limit = as_rate_limit(exc)
        if rate_limit is not None:
            log_rate_limit_stop(rate_limit)
            return MergeOutcome(
                "pr_created",
                reason="rate_limited",
                rate_limit_reset=rate_limit.reset_at,
            )
        status_code = exc.status if isinstance(exc, GithubException) else None
        if status_code in (401, 403):
            logger.warning("Auto-merge failed: %s", exception_summary(exc))
            return MergeOutcome(
                "merge_failed", auth_failed_fields(exc) + extra, reason="merge_failed"
            )
        raise
    # Unreachable: attempt 2 always returns; kept for type checkers.
    return MergeOutcome("pr_created")  # pragma: no cover
