"""Auto-merge workflow step.

Squash-merges a branch's PR once CI has really passed on its HEAD commit,
with one mechanical rebase + retry when GitHub reports the PR ``dirty`` or
``behind``. An alert gate before each merge call waits for CodeQL and refuses
a PR with an open code-scanning alert. LLM-free; shared by create-pr, fix-ci
and fix-conflict.
"""

import logging
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Literal

from mcp_coder.mcp_workspace_git import (
    extract_issue_number_from_branch,
    get_latest_commit_sha,
)
from mcp_coder.mcp_workspace_github import (
    CIResultsManager,
    CIStatusData,
    GithubException,
    IssueBranchManager,
    MergeResult,
    PullRequestManager,
)
from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflow_steps.ci import _poll_for_ci_completion
from mcp_coder.workflow_steps.constants import (
    CI_EXPECTED_SHA_MAX_POLL_ATTEMPTS,
    CI_LOOKUP_FAILED_MAX_POLL_ATTEMPTS,
    CI_POLL_INTERVAL_SECONDS,
    CODE_SCANNING_MAX_POLL_ATTEMPTS,
)
from mcp_coder.workflow_steps.rebase import (
    BRANCH_MOVED_NEXT_STEP,
    RebaseOutcome,
    _attempt_rebase_and_push,
    _poll_mergeable_state,
    _reset_hard,
)
from mcp_coder.workflow_utils.branch_linkage import is_branch_linked_to_issue
from mcp_coder.workflow_utils.failure_handling import (
    CommentField,
    build_failure_comment,
    exception_summary,
    post_issue_comment,
)
from mcp_coder.workflow_utils.github_target import Target
from mcp_coder.workflow_utils.label_transitions import apply_final_label
from mcp_coder.workflow_utils.rate_limit import as_rate_limit, log_rate_limit_stop

logger = logging.getLogger(__name__)

__all__ = [
    "MergeOutcome",
    "MergeReason",
    "finish_auto_merge",
    "finish_merge_outcome",
    "is_real_green",
    "resolve_merge_issue_number",
    "run_auto_merge",
]

MergeReason = Literal[
    "pr_changed",
    "alerts_open",
    "alert_check_failed",
    "rate_limited",
    "dirty",
    "behind",
    "merge_failed",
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


def _pr_head_sha(project_dir: Path, branch: str) -> str | None:
    """Re-read the branch's PR and return its head SHA.

    Args:
        project_dir: Path to the project directory.
        branch: Head branch of the PR.

    Returns:
        The single open PR's ``head_sha``, or None when not exactly one PR.
    """
    prs = PullRequestManager(project_dir).find_pull_request_by_head(branch)
    return prs[0]["head_sha"] if len(prs) == 1 else None


def _failed(
    result: MergeResult,
    state: str | None = None,
    rebase: RebaseOutcome | None = None,
    *,
    reason: MergeReason = "merge_failed",
) -> MergeOutcome:
    """Build a ``merge_failed`` outcome from the merge (and rebase) results.

    Args:
        result: The last merge attempt.
        state: The PR's mergeable_state, when it was polled.
        rebase: The failed rebase, if one was attempted.
        reason: The outcome's reason.

    Returns:
        MergeOutcome with label ``merge_failed`` and its comment fields.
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
        fields += [("Reason", rebase.reason), ("Base", rebase.base_branch)]
        if rebase.reason == "branch_moved":
            fields.append(("Next step", BRANCH_MOVED_NEXT_STEP))
    logger.warning(
        "Auto-merge failed: %s (outcome=%s, status=%s, mergeable_state=%s)",
        result["message"],
        result["outcome"],
        status,
        state,
    )
    return MergeOutcome("merge_failed", tuple(fields), reason=reason)


def _conflict_fields(rebase: RebaseOutcome) -> tuple[CommentField, ...]:
    """Build the ``pr_merge_conflict`` comment fields for a conflicting rebase.

    Args:
        rebase: The rebase outcome with reason ``conflict``.

    Returns:
        Comment fields naming the base and the likely conflicting files.
    """
    return (
        ("Stage", "Auto-merge rebase"),
        ("Reason", "conflict"),
        ("Base", rebase.base_branch),
        ("Likely conflicting files", ", ".join(rebase.files) or None),
    )


def _wait_for_code_scanning(project_dir: Path, pr_number: int, sha: str) -> str | None:
    """Wait for the CodeQL run on the PR's head ref to finish.

    The auto-merge CI poll filters by branch, which never returns the CodeQL
    run, so it is looked up by ``refs/pull/N/head``. Only a run on ``sha``
    counts. A repo without CodeQL looks the same as a run not started yet.

    Args:
        project_dir: Path to the project directory.
        pr_number: Number of the PR.
        sha: Commit about to be merged.

    Returns:
        Why the alert check failed, or None to go on and read alerts.
    """
    manager = CIResultsManager(project_dir)
    no_run = lookup_failed = 0
    for attempt in range(CODE_SCANNING_MAX_POLL_ATTEMPTS):
        if attempt:
            time.sleep(CI_POLL_INTERVAL_SECONDS)
        ci_status = manager.get_latest_ci_status(f"refs/pull/{pr_number}/head")
        # Checked first: a failed lookup also has an empty run.
        if ci_status.get("lookup_failed"):
            lookup_failed += 1
            if lookup_failed >= CI_LOOKUP_FAILED_MAX_POLL_ATTEMPTS:
                error = ci_status.get("lookup_error", "unknown error")
                return f"code-scanning run lookup failed: {error}"
            continue
        lookup_failed = 0
        run = ci_status["run"]
        if run.get("commit_sha") != sha:
            no_run += 1
            if no_run >= CI_EXPECTED_SHA_MAX_POLL_ATTEMPTS:
                logger.warning(
                    "Auto-merge: no code-scanning run found for %s; "
                    "reading alerts anyway",
                    sha,
                )
                return None
        elif run.get("status") == "completed":
            conclusion = run.get("conclusion")
            if conclusion == "success":
                return None
            return f"code-scanning run concluded {conclusion}"
    return "code-scanning run did not complete successfully in time"


def _alert_check_failed(reason: str) -> MergeOutcome:
    """Build the ``merge_failed`` outcome for a failed alert check.

    Args:
        reason: Why the alert check failed.

    Returns:
        MergeOutcome with label ``merge_failed`` and its comment fields.
    """
    logger.warning("Auto-merge alert check failed: %s", reason)
    return MergeOutcome(
        "merge_failed",
        (("Stage", "Auto-merge alert check"), ("Error", reason)),
        reason="alert_check_failed",
    )


def _check_alert_gate(
    project_dir: Path, pr_number: int, sha: str
) -> MergeOutcome | None:
    """Refuse the merge on an open code-scanning alert or a failed alert check.

    A rate limit or a 401/403 ``GithubException`` raised here propagates to the
    handler in :func:`run_auto_merge`.

    Args:
        project_dir: Path to the project directory.
        pr_number: Number of the PR.
        sha: Commit about to be merged.

    Returns:
        The outcome that blocks the merge, or None to merge.
    """
    try:
        reason = _wait_for_code_scanning(project_dir, pr_number, sha)
        if reason is not None:
            return _alert_check_failed(reason)
        # No include_alerts keyword: an unknown one on an old mcp-workspace would
        # be swallowed by its error handler into clean-looking feedback.
        feedback = PullRequestManager(project_dir).get_pr_feedback(pr_number)
    except Exception as exc:  # pylint: disable=broad-exception-caught
        status_code = exc.status if isinstance(exc, GithubException) else None
        if as_rate_limit(exc) is not None or status_code in (401, 403):
            raise
        return _alert_check_failed(exception_summary(exc))

    unavailable = feedback["unavailable"].get("alerts")
    if unavailable is not None:
        rate_limit = as_rate_limit(unavailable)
        if rate_limit is None:
            return _alert_check_failed(exception_summary(unavailable))
        log_rate_limit_stop(rate_limit)
        return MergeOutcome(
            "pr_created", reason="rate_limited", rate_limit_reset=rate_limit.reset_at
        )
    if feedback["alerts"]:
        logger.log(
            OUTPUT,
            "Auto-merge: %d open code-scanning alert(s) on PR #%d — not merging",
            len(feedback["alerts"]),
            pr_number,
        )
        return MergeOutcome("pr_created", reason="alerts_open")
    skipped = feedback["skipped"].get("alerts")
    if skipped is not None:
        logger.warning(
            "alerts not checked (status %s); the token may lack "
            "`Code scanning alerts: Read`, or code scanning is not enabled",
            getattr(skipped, "status", None),
        )
    return None


def run_auto_merge(  # pylint: disable=too-many-return-statements
    project_dir: Path, branch: str, *, verified_sha: str | None = None
) -> MergeOutcome:
    """Squash-merge the branch's PR once CI really passed on its HEAD.

    Every merge attempt first passes the alert gate: an open code-scanning
    alert ends at ``pr_created``, a failed alert check at ``merge_failed``.

    A GitHub rate limit or a 401/403 ``GithubException`` is mapped to an
    outcome; any other exception propagates to the caller.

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
        prs = PullRequestManager(project_dir).find_pull_request_by_head(branch)
        if len(prs) != 1 or not prs[0]["head_sha"]:
            logger.warning(
                "Auto-merge skipped: expected one open PR with a head SHA for %s, "
                "found %d",
                branch,
                len(prs),
            )
            return MergeOutcome("pr_created", reason="pr_changed")
        pr = prs[0]
        sha = verified_sha
        for attempt in (1, 2):
            if sha is None:
                sha = get_latest_commit_sha(project_dir)
                status, ok = _poll_for_ci_completion(
                    CIResultsManager(project_dir), branch, expected_sha=sha
                )
                if status is not None and not ok:
                    logger.log(OUTPUT, "Auto-merge: CI failed on %s", sha)
                    return MergeOutcome("failing_ci")
                if not is_real_green(status, ok, sha):
                    logger.warning(
                        "Auto-merge skipped: no passed CI run for %s (soft pass)", sha
                    )
                    return MergeOutcome("pr_created")
            if sha is None or _pr_head_sha(project_dir, branch) != sha:
                logger.warning(
                    "Auto-merge skipped: PR head no longer matches verified %s", sha
                )
                return MergeOutcome("pr_created", reason="pr_changed")

            blocked = _check_alert_gate(project_dir, pr["number"], sha)
            if blocked is not None:
                return blocked

            logger.log(
                OUTPUT, "Auto-merge: squash-merging PR #%d at %s", pr["number"], sha
            )
            result = PullRequestManager(project_dir).merge_pull_request(
                pr["number"],
                "squash",
                sha=sha,
                commit_title=f"{pr['title']} (#{pr['number']})",
            )
            if result["outcome"] == "merged":
                logger.log(OUTPUT, "Auto-merge: PR #%d merged", pr["number"])
                return MergeOutcome("merged")
            if result["outcome"] == "error" and result["status"] == 429:
                logger.warning("Auto-merge stopped: GitHub returned 429")
                return MergeOutcome("pr_created", reason="rate_limited")
            if result["outcome"] == "error" or result["status"] == 409 or attempt == 2:
                return _failed(
                    result,
                    reason="pr_changed" if result["status"] == 409 else "merge_failed",
                )

            state = _poll_mergeable_state(project_dir, branch)
            if state not in ("dirty", "behind"):
                return _failed(result, state)

            logger.log(OUTPUT, "Auto-merge: PR is %s, rebasing once", state)
            before = get_latest_commit_sha(project_dir)
            rebase = _attempt_rebase_and_push(project_dir)
            if rebase.reason == "conflict":
                logger.log(OUTPUT, "Auto-merge: rebase hit a conflict")
                return MergeOutcome("pr_merge_conflict", _conflict_fields(rebase))
            if not rebase.ok:
                if rebase.reason == "push_failed" and before:
                    _reset_hard(project_dir, before)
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
                "merge_failed",
                (("Stage", "Auto-merge"), ("Error", exception_summary(exc))),
                reason="merge_failed",
            )
        raise
    # Unreachable: attempt 2 always returns; kept for type checkers.
    return MergeOutcome("pr_created")  # pragma: no cover


_EXIT_1_LABELS = frozenset({"pr_merge_conflict", "merge_failed"})


def finish_merge_outcome(
    target: Target,
    outcome: MergeOutcome,
    *,
    from_label_id: str,
    issue_number: int | None,
    update_issue_labels: bool,
    post_issue_comments: bool,
) -> tuple[int, bool]:
    """Write the outcome's label and failure comment; return (rc, label_written).

    The label is written before the comment; the comment is best-effort.

    Args:
        target: Project directory or GitHub repo URL.
        outcome: Result of :func:`run_auto_merge`.
        from_label_id: Internal id of the workflow's busy label.
        issue_number: Issue whose label is written; None skips the label
            write and the comment.
        update_issue_labels: Whether to write the final label.
        post_issue_comments: Whether to post the failure comment.

    Returns:
        ``rc``: 1 when the label write failed or the outcome is
        ``pr_merge_conflict`` / ``merge_failed``, otherwise 0;
        ``label_written``: True only when the label write succeeded.
    """
    rc = 0
    label_written = False
    if update_issue_labels:
        if issue_number is None:
            logger.warning("Skipping label update: branch not linked to an issue")
        else:
            rc = apply_final_label(
                target, from_label_id, outcome.label_id, issue_number
            )
            label_written = rc == 0
    if outcome.comment_fields and post_issue_comments and issue_number is not None:
        body = build_failure_comment(
            target,
            title="Auto-merge",
            kind="Failed",
            fields=outcome.comment_fields,
        )
        post_issue_comment(target, issue_number, body)
    logger.log(OUTPUT, "Auto-merge outcome: %s", outcome.label_id)
    return rc or (1 if outcome.label_id in _EXIT_1_LABELS else 0), label_written


def finish_auto_merge(
    project_dir: Path,
    outcome: MergeOutcome,
    *,
    from_label_id: str,
    issue_number: int | None,
    update_issue_labels: bool,
    post_issue_comments: bool,
) -> int:
    """Apply the outcome's label, post its failure comment, map the exit code.

    The label is written before the comment; the comment is best-effort.

    Args:
        project_dir: Path to the project directory.
        outcome: Result of :func:`run_auto_merge`.
        from_label_id: Internal id of the workflow's busy label.
        issue_number: Issue whose label is written; None skips the label
            write and the comment.
        update_issue_labels: Whether to write the final label.
        post_issue_comments: Whether to post the failure comment.

    Returns:
        1 when the label write failed or the outcome is ``pr_merge_conflict``
        / ``merge_failed``; otherwise 0.
    """
    return finish_merge_outcome(
        project_dir,
        outcome,
        from_label_id=from_label_id,
        issue_number=issue_number,
        update_issue_labels=update_issue_labels,
        post_issue_comments=post_issue_comments,
    )[0]
