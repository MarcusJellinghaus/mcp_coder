"""Read-only PR-health assessment of one status-10 issue.

Detects merge conflicts, failing CI, code-scanning alerts and review feedback
and returns them as a ``PrHealth`` value. Nothing here writes to GitHub or to
the issue cache; ``checks.py`` turns the verdicts into label changes.
"""

import logging
from dataclasses import dataclass, replace
from typing import TypeAlias

from ...mcp_workspace_github import (
    AlertData,
    BranchLookupCache,
    ChangesRequestedData,
    CIResultsManager,
    ConversationCommentData,
    EventData,
    IssueData,
    OpenPullRequest,
    PullRequestCache,
    ReviewThreadData,
    is_trusted_author,
)
from ...workflow_utils.issue_helpers import is_marked, lookup_branch
from ...workflow_utils.rate_limit import raise_if_rate_limited

logger = logging.getLogger(__name__)

FeedbackItem: TypeAlias = (
    ReviewThreadData | ChangesRequestedData | ConversationCommentData
)


@dataclass(frozen=True)
class PrHealth:
    """Read-only PR-health verdicts of one issue (None = not checked)."""

    issue_number: int
    branch: str | None = None
    pr_number: int | None = None
    pr_author: str | None = None
    draft: bool | None = None
    base_branch: str | None = None
    mergeable_state: str | None = None
    ci_status: str | None = None
    ci_conclusion: str | None = None
    author_trusted: bool | None = None
    alerts: tuple[AlertData, ...] | None = None
    alerts_final: bool | None = None
    trusted_feedback: bool | None = None
    untrusted_feedback: tuple[FeedbackItem, ...] | None = None

    @property
    def merge_conflict(self) -> bool | None:
        """True iff GitHub reports the PR as ``dirty``; None if not checked."""
        if self.mergeable_state is None:
            return None
        return self.mergeable_state == "dirty"

    @property
    def ci_failed(self) -> bool | None:
        """True iff the latest CI run completed without success; None if not checked."""
        if self.ci_status is None:
            return None
        return self.ci_status == "completed" and self.ci_conclusion != "success"

    @property
    def untrusted_logins(self) -> tuple[str, ...] | None:
        """Authors of the untrusted feedback items, first-seen order, no repeats."""
        if self.untrusted_feedback is None:
            return None
        return tuple(dict.fromkeys(item["author"] for item in self.untrusted_feedback))


def escalation_target(health: PrHealth) -> str | None:
    """Return the internal label id the issue escalates to, or None.

    The order is fixed: merge conflict, failing CI, alerts, review feedback.
    Alerts count only once ``alerts_final`` is true.
    """
    if health.merge_conflict:
        return "merge_conflict"
    if health.ci_failed:
        return "failing_ci"
    if health.alerts_final and health.alerts:
        return "pr_review_comments"
    if health.trusted_feedback:
        return "pr_review_comments"
    return None


def assess_pr(
    issue: IssueData,
    *,
    branch_cache: BranchLookupCache,
    pr_cache: PullRequestCache,
    ci_manager: CIResultsManager,
    trusted: frozenset[str],
    review_label_name: str,
    created_label_name: str,
) -> PrHealth:
    """Assess the PR health of one issue without writing anything.

    Checks run in the order of ``escalation_target`` and stop at the first
    hit; the fields of skipped checks stay None. Without an open PR only CI
    is checked (live, for the branch). Alerts and review feedback are checked
    only on a PR whose author is trusted.

    Never raises, except ``GitHubRateLimitError`` and a branch-lookup error
    outside ``(BranchLookupError, ValueError, GithubException)``, which
    propagate. Any other check failure is logged and leaves that check's
    fields None.

    Returns:
        The ``PrHealth`` of the issue; ``branch`` is None when no branch
        could be resolved (nothing else was checked).
    """
    branch, pr = _resolve_pr_target(issue, branch_cache, pr_cache)
    health = PrHealth(issue["number"], branch=branch)
    if branch is None:
        return health
    if pr is not None:
        health = replace(
            health,
            pr_number=pr["number"],
            pr_author=pr["user"],
            draft=pr["draft"],
            base_branch=pr["base_branch"],
        )
        health = _check_merge_conflict(health, issue, pr, pr_cache)
        if escalation_target(health):
            return health
    health = _check_ci(health, issue, branch, pr, pr_cache, ci_manager)
    if escalation_target(health) or pr is None:
        return health
    author_trusted = is_trusted_author(pr["user"], pr["author_association"], trusted)
    health = replace(health, author_trusted=author_trusted)
    if not author_trusted:
        return health
    health = _check_alerts(health, issue, pr, pr_cache)
    if escalation_target(health):
        return health
    return _check_review_comments(
        health, issue, pr, pr_cache, review_label_name, created_label_name, trusted
    )


def _review_comments_watermark(
    events: list[EventData],
    review_label_name: str,
    created_label_name: str,
) -> str | None:
    """Derive the comment-watermark timestamp from an issue's label history.

    Returns:
        The ``created_at`` of the ``status-10`` relabel that followed the
        last ``status-91`` event, or ``None`` if there is no such event pair
        (first-ever arrival, or no relabel followed it) — meaning "no
        filter, every existing comment counts."
    """
    last_review_idx: int | None = None
    for idx, event in enumerate(events):
        if event["label"] == review_label_name:
            last_review_idx = idx

    if last_review_idx is None:
        return None

    for event in events[last_review_idx + 1 :]:
        if event["label"] == created_label_name:
            return event["created_at"]

    return None


def _resolve_pr_target(
    issue: IssueData,
    branch_cache: BranchLookupCache,
    pr_cache: PullRequestCache,
) -> tuple[str | None, OpenPullRequest | None]:
    """Resolve an issue's branch and open PR once.

    A branch-lookup failure of type ``BranchLookupError``, ``ValueError`` or
    ``GithubException`` skips the issue; any other branch-lookup error
    propagates, as does ``GitHubRateLimitError``. Any other PR-lookup failure
    degrades to the CI-only check.

    Returns:
        ``(None, None)`` when no branch could be resolved (skip the issue),
        ``(branch, None)`` when no PR was found (CI check only), otherwise
        ``(branch, pr)``.
    """
    branch = lookup_branch(branch_cache, issue)
    if branch is None:
        return None, None
    try:
        pr = pr_cache.find_pr(branch)
    except Exception as exc:  # pylint: disable=broad-exception-caught  # non-blocking by design
        raise_if_rate_limited(exc)
        logger.warning("Failed to look up PR for issue #%d: %s", issue["number"], exc)
        return branch, None
    return branch, pr


def _check_merge_conflict(
    health: PrHealth,
    issue: IssueData,
    pr: OpenPullRequest,
    pr_cache: PullRequestCache,
) -> PrHealth:
    """Record the PR's ``mergeable_state``; ``dirty`` is a merge conflict.

    Never raises, except ``GitHubRateLimitError``: any other failure is
    logged and swallowed so one bad issue can't block the rest of the batch
    this poll.

    Returns:
        ``health`` with ``mergeable_state`` set, or unchanged on an error.
    """
    try:
        state = pr_cache.mergeable_state(pr, issue)
        return replace(health, mergeable_state=state)
    except Exception as exc:  # pylint: disable=broad-exception-caught  # non-blocking by design
        raise_if_rate_limited(exc)
        logger.warning(
            "Failed to check merge conflict for issue #%d: %s",
            issue["number"],
            exc,
        )
        return health


def _check_ci(
    health: PrHealth,
    issue: IssueData,
    branch: str,
    pr: OpenPullRequest | None,
    pr_cache: PullRequestCache,
    ci_manager: CIResultsManager,
) -> PrHealth:
    """Record the status and conclusion of the latest CI run.

    With an open PR the status comes from ``pr_cache``; without one it is
    fetched live for ``branch``.

    Never raises, except ``GitHubRateLimitError``: any other failure is
    logged and swallowed so one bad issue can't block the rest of the batch
    this poll.

    Returns:
        ``health`` with ``ci_status`` / ``ci_conclusion`` set, or unchanged
        on an error.
    """
    try:
        status = (
            pr_cache.ci_status(pr, issue)
            if pr is not None
            else ci_manager.get_latest_ci_status(branch)
        )
        run = status.get("run", {})
        return replace(
            health,
            ci_status=run.get("status"),
            ci_conclusion=run.get("conclusion"),
        )
    except Exception as exc:  # pylint: disable=broad-exception-caught  # non-blocking by design
        raise_if_rate_limited(exc)
        logger.warning(
            "Failed to check CI status for issue #%d: %s",
            issue["number"],
            exc,
        )
        return health


def _check_alerts(
    health: PrHealth,
    issue: IssueData,
    pr: OpenPullRequest,
    pr_cache: PullRequestCache,
) -> PrHealth:
    """Record the PR head's open code-scanning alerts.

    Alerts count only once ``final`` is true, because until every CI run on
    the head completed GitHub still reports the previous commit's alerts.
    Skipped results (403/404) always carry no alerts.

    Never raises, except ``GitHubRateLimitError``: any other failure is
    logged and swallowed so one bad issue can't block the rest of the batch
    this poll.

    Returns:
        ``health`` with ``alerts`` / ``alerts_final`` set, or unchanged on an
        error.
    """
    try:
        result = pr_cache.alerts(pr, issue)
        return replace(
            health, alerts=tuple(result["alerts"]), alerts_final=result["final"]
        )
    except Exception as exc:  # pylint: disable=broad-exception-caught  # non-blocking by design
        raise_if_rate_limited(exc)
        logger.warning(
            "Failed to check alerts for issue #%d: %s",
            issue["number"],
            exc,
        )
        return health


def _check_review_comments(
    health: PrHealth,
    issue: IssueData,
    pr: OpenPullRequest,
    pr_cache: PullRequestCache,
    review_label_name: str,
    created_label_name: str,
    trusted: frozenset[str],
) -> PrHealth:
    """Record outstanding review feedback, split by trusted and untrusted author.

    Only items by trusted authors (OWNER/MEMBER/COLLABORATOR or a login in
    ``trusted``) set ``trusted_feedback``. Unresolved threads always count.
    Changes-requested reviews and conversation comments count only if newer
    than the last status-91 → status-10 relabel; comments whose first line
    carries ❌ (automated mcp-coder notes) never count. Untrusted items that
    would otherwise count go to ``untrusted_feedback``. A trusted thread
    ends the check early, without ``untrusted_feedback``.

    Never raises, except ``GitHubRateLimitError``: any other failure is
    logged and swallowed so one bad issue can't block the rest of the batch
    this poll.

    Returns:
        ``health`` with ``trusted_feedback`` (and, unless a trusted thread
        was found, ``untrusted_feedback``) set, or unchanged on an error.
    """
    try:

        def ok(item: FeedbackItem) -> bool:
            return is_trusted_author(
                item["author"], item["author_association"], trusted
            )

        feedback = pr_cache.feedback(pr, issue)
        threads = feedback["unresolved_threads"]
        if any(ok(t) for t in threads):
            return replace(health, trusted_feedback=True)

        dated: list[tuple[FeedbackItem, str | None]] = []
        dated.extend((r, r["submitted_at"]) for r in feedback["changes_requested"])
        dated.extend(
            (c, c["created_at"])
            for c in feedback["conversation_comments"]
            if not is_marked(c["body"])
        )
        watermark = (
            _review_comments_watermark(
                pr_cache.label_events(pr, issue),
                review_label_name,
                created_label_name,
            )
            if dated
            else None
        )
        new = [
            item
            for item, ts in dated
            if ts is None or watermark is None or ts > watermark
        ]
        untrusted: list[FeedbackItem] = [t for t in threads if not ok(t)]
        untrusted.extend(item for item in new if not ok(item))
        return replace(
            health,
            trusted_feedback=any(ok(item) for item in new),
            untrusted_feedback=tuple(untrusted),
        )
    except Exception as exc:  # pylint: disable=broad-exception-caught  # non-blocking by design
        raise_if_rate_limited(exc)
        logger.warning(
            "Failed to check review comments for issue #%d: %s",
            issue["number"],
            exc,
        )
        return health
