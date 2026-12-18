"""Read-only PR-health assessment of one status-10 issue or one open PR.

Detects merge conflicts, failing CI, code-scanning alerts and review feedback
and returns them as a ``PrHealth`` value. Nothing here writes to GitHub or to
the issue cache; ``checks.py`` turns the verdicts into label changes.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import TypeAlias

from ...mcp_workspace_github import (
    AlertData,
    BranchLookupCache,
    ChangesRequestedData,
    ConversationCommentData,
    EventData,
    IssueData,
    OpenPullRequest,
    PullRequestCache,
    ReviewThreadData,
    is_trusted_author,
)
from ...workflow_utils.issue_helpers import is_marked, lookup_branch_status
from ...workflow_utils.rate_limit import raise_if_rate_limited

logger = logging.getLogger(__name__)

FeedbackItem: TypeAlias = (
    ReviewThreadData | ChangesRequestedData | ConversationCommentData
)


@dataclass(frozen=True)
class PrHealth:
    """Read-only PR-health verdicts of one issue, or of one PR without an issue.

    ``issue_number`` None = a PR assessed by ``assess_open_pr``. ``None`` in a
    verdict field = not checked, skipped by the first hit, or failed (the failed
    check is then named in ``lookup_error``). ``False`` / an empty tuple =
    checked and clean. ``ci_status == "none"`` = checked, no CI runs;
    ``mergeable_state == "unknown"`` = checked, GitHub has no answer yet.

    ``approved`` is filled only in full mode (``first_hit_only=False``) for a
    trusted PR author, and only when mcp-workspace reports ``approvals``; a
    ``feedback`` cache slot written before that stays ``None`` for up to 6 h.

    ``ci_status`` / ``ci_conclusion`` are the aggregate verdict of the CI
    runs on the head (``ci_run_count`` of them; ``None`` = not checked or
    unknown). ``ci_run_url`` is the newest run's ``url`` (with a PR or for
    the branch). ``alerts_skipped`` is ``AlertsResult.skipped`` (HTTP 403/404:
    code scanning off or not accessible). ``trusted_threads``,
    ``trusted_changes_requested``, ``trusted_comments`` and
    ``trusted_comment_reviews`` (trusted "Comment" reviews) count the trusted
    items behind ``trusted_feedback`` (same watermark filter, so
    ``trusted_feedback`` is true iff their sum is > 0); they are set whenever
    ``trusted_feedback`` is, except on the ``first_hit_only`` early exit.
    ``review_watermark`` is the start of the current review round when one
    filtered the changes-requested reviews, comments and "Comment" reviews;
    ``None`` = no filter, every standing item counts. On a PR without an
    issue it is the handled watermark passed to ``assess_open_pr`` (it
    filters conversation comments and "Comment" reviews only) and is set on
    every path, also when no feedback was read.
    """

    issue_number: int | None
    branch: str | None = None
    branch_status: str | None = None
    pr_number: int | None = None
    pr_author: str | None = None
    head_sha: str | None = None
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
    approved: bool | None = None
    ci_run_url: str | None = None
    ci_run_count: int | None = None
    """Number of CI runs the aggregate CI verdict covers; None = unchecked or unknown."""
    alerts_skipped: int | None = None
    trusted_threads: int | None = None
    trusted_changes_requested: int | None = None
    trusted_comments: int | None = None
    trusted_comment_reviews: int | None = None
    review_watermark: str | None = None
    requested_reviewers: tuple[str, ...] | None = None
    """User logins with a pending review request (open-PR list); GitHub drops a
    reviewer once they review. Team requests are not included. None = no PR."""
    lookup_error: tuple[str, ...] = ()

    @property
    def merge_conflict(self) -> bool | None:
        """True iff GitHub reports the PR as ``dirty``; None if not checked."""
        if self.mergeable_state is None:
            return None
        return self.mergeable_state == "dirty"

    @property
    def ci_failed(self) -> bool | None:
        """True iff the head's CI runs completed without success; None if unchecked."""
        if self.ci_status is None:
            return None
        return self.ci_status == "completed" and self.ci_conclusion != "success"

    @property
    def ci_running(self) -> bool | None:
        """True iff a CI run exists and has not completed; None if not checked."""
        if self.ci_status is None:
            return None
        return self.ci_status not in ("none", "completed")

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
    trusted: frozenset[str],
    review_label_name: str,
    created_label_name: str,
    first_hit_only: bool,
    log_level: int = logging.WARNING,
) -> PrHealth:
    """Assess the PR health of one issue without writing anything.

    Checks run in the order of ``escalation_target``. With ``first_hit_only``
    they stop at the first hit and the fields of skipped checks stay None;
    without it every check that applies runs and ``approved`` is filled too.
    Without an open PR only CI is checked, for the branch. Alerts and
    review feedback are checked only on a PR whose author is trusted.

    Never raises, except ``GitHubRateLimitError`` and a branch-lookup error
    outside ``(BranchLookupError, ValueError, GithubException)``, which
    propagate. Any other check failure is logged at ``log_level``, leaves
    that check's fields None and is named in ``lookup_error``.

    Returns:
        The ``PrHealth`` of the issue; ``branch`` is None when no branch
        could be resolved (nothing else was checked).
    """
    health, pr = _resolve_pr_target(
        PrHealth(issue["number"]), issue, branch_cache, pr_cache, log_level
    )
    branch = health.branch
    if branch is None:
        return health
    if pr is None:
        return _check_ci(health, issue, branch, None, pr_cache, log_level)
    return _assess_found_pr(
        _with_pr(health, pr),
        issue,
        pr,
        pr_cache=pr_cache,
        trusted=trusted,
        review_label_name=review_label_name,
        created_label_name=created_label_name,
        first_hit_only=first_hit_only,
        log_level=log_level,
    )


def assess_open_pr(
    pr: OpenPullRequest,
    *,
    pr_cache: PullRequestCache,
    trusted: frozenset[str],
    handled_at: str | None = None,
    log_level: int = logging.WARNING,
) -> PrHealth:
    """Assess the health of one open PR that has no issue, without writing anything.

    Runs the checks of ``assess_pr`` in full mode on ``pr``. Review feedback
    without an issue is unresolved threads, standing changes-requested
    reviews, and trusted conversation comments and "Comment" reviews newer
    than ``handled_at`` (``None`` = every one counts); those by the PR author
    or a ``[bot]`` login never count, untrusted ones are ignored.
    ``handled_at`` is kept as ``review_watermark`` on every path.

    Never raises, except ``GitHubRateLimitError``. Any other check failure is
    logged at ``log_level`` as "... for PR #N: ...", leaves that check's
    fields None and is named in ``lookup_error``.

    Returns:
        The ``PrHealth`` of the PR, with ``issue_number`` None, ``branch`` the
        PR's head branch and ``branch_status`` None.
    """
    health = _with_pr(
        PrHealth(None, branch=pr["head_branch"], review_watermark=handled_at), pr
    )
    return _assess_found_pr(
        health,
        None,
        pr,
        pr_cache=pr_cache,
        trusted=trusted,
        review_label_name="",
        created_label_name="",
        first_hit_only=False,
        log_level=log_level,
    )


def _with_pr(health: PrHealth, pr: OpenPullRequest) -> PrHealth:
    """Return ``health`` with the PR fields taken from ``pr``."""
    return replace(
        health,
        pr_number=pr["number"],
        pr_author=pr["user"],
        head_sha=pr["head_sha"],
        draft=pr["draft"],
        base_branch=pr["base_branch"],
        requested_reviewers=tuple(pr.get("requested_reviewers") or ()),
    )


def _counts_on_pr_row(login: str | None, pr_author: str | None) -> bool:
    """Return whether an item by ``login`` counts on a PR row.

    Items are a conversation comment or a "Comment" review.

    Returns:
        False for the PR author (casefolded) and for logins ending in
        "[bot]"; True otherwise.
    """
    if login is None:
        return True
    if login.endswith("[bot]"):
        return False
    return pr_author is None or login.casefold() != pr_author.casefold()


def _assess_found_pr(
    health: PrHealth,
    issue: IssueData | None,
    pr: OpenPullRequest,
    *,
    pr_cache: PullRequestCache,
    trusted: frozenset[str],
    review_label_name: str,
    created_label_name: str,
    first_hit_only: bool,
    log_level: int,
) -> PrHealth:
    """Run the checks on a found PR in the order of ``escalation_target``.

    Alerts and review feedback are checked only when the PR author is
    trusted. With ``first_hit_only`` the checks stop at the first hit.

    Returns:
        ``health`` with the verdicts of the checks that ran.
    """
    health = _check_merge_conflict(health, issue, pr, pr_cache, log_level)
    if first_hit_only and escalation_target(health):
        return health
    health = _check_ci(health, issue, pr["head_branch"], pr, pr_cache, log_level)
    if first_hit_only and escalation_target(health):
        return health
    author_trusted = is_trusted_author(pr["user"], pr["author_association"], trusted)
    health = replace(health, author_trusted=author_trusted)
    if not author_trusted:
        return health
    health = _check_alerts(health, issue, pr, pr_cache, log_level)
    if first_hit_only and escalation_target(health):
        return health
    return _check_review_comments(
        health,
        issue,
        pr,
        pr_cache,
        review_label_name,
        created_label_name,
        trusted,
        first_hit_only,
        log_level,
    )


def _failed(
    health: PrHealth,
    check: str,
    action: str,
    exc: Exception,
    log_level: int,
) -> PrHealth:
    """Handle a swallowed check error: re-raise a rate limit, else log and record it.

    Logs "Failed to <action> for issue #N: <exc>" at ``log_level``, or
    "... for PR #N: ..." when ``health`` has no issue number.

    Returns:
        ``health`` with ``check`` appended to ``lookup_error``.
    """
    raise_if_rate_limited(exc)
    subject = (
        f"issue #{health.issue_number}"
        if health.issue_number is not None
        else f"PR #{health.pr_number}"
    )
    logger.log(log_level, "Failed to %s for %s: %s", action, subject, exc)
    return replace(health, lookup_error=(*health.lookup_error, check))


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
    health: PrHealth,
    issue: IssueData,
    branch_cache: BranchLookupCache,
    pr_cache: PullRequestCache,
    log_level: int,
) -> tuple[PrHealth, OpenPullRequest | None]:
    """Resolve an issue's branch and open PR once.

    A branch-lookup failure of type ``BranchLookupError``, ``ValueError`` or
    ``GithubException`` records ``"branch"`` in ``lookup_error`` and skips
    the issue; any other branch-lookup error propagates, as does
    ``GitHubRateLimitError``. Any other PR-lookup failure records ``"pr"``
    and degrades to the CI-only check.

    Returns:
        ``(health, pr)``: ``health`` carries ``branch`` / ``branch_status``
        (``branch`` None = skip the issue); ``pr`` is None when no PR was
        found or the PR lookup failed (CI check only).
    """
    lookup = lookup_branch_status(branch_cache, issue, log_level=log_level)
    if lookup is None:
        return replace(health, lookup_error=(*health.lookup_error, "branch")), None
    health = replace(health, branch=lookup.branch, branch_status=lookup.status)
    if lookup.branch is None:
        return health, None
    try:
        return health, pr_cache.find_pr(lookup.branch)
    except Exception as exc:  # pylint: disable=broad-exception-caught  # non-blocking by design
        return _failed(health, "pr", "look up PR", exc, log_level), None


def _check_merge_conflict(
    health: PrHealth,
    issue: IssueData | None,
    pr: OpenPullRequest,
    pr_cache: PullRequestCache,
    log_level: int,
) -> PrHealth:
    """Record the PR's ``mergeable_state``; ``dirty`` is a merge conflict.

    A ``None`` from GitHub (no answer yet) is stored as ``"unknown"``.

    Never raises, except ``GitHubRateLimitError``: any other failure is
    logged and swallowed so one bad issue can't block the rest of the batch
    this poll.

    Returns:
        ``health`` with ``mergeable_state`` set, or with
        ``"merge_conflict"`` in ``lookup_error`` on an error.
    """
    try:
        state = pr_cache.mergeable_state(pr, issue) or "unknown"
        return replace(health, mergeable_state=state)
    except Exception as exc:  # pylint: disable=broad-exception-caught  # non-blocking by design
        return _failed(health, "merge_conflict", "check merge conflict", exc, log_level)


def _check_ci(
    health: PrHealth,
    issue: IssueData | None,
    branch: str,
    pr: OpenPullRequest | None,
    pr_cache: PullRequestCache,
    log_level: int,
) -> PrHealth:
    """Record the aggregate status and conclusion of the CI runs on the head.

    ``ci_run_count`` is the number of runs the verdict covers (``run_ids``),
    ``None`` when the status names none. With an open PR the status comes
    from ``pr_cache.ci_status``; without one (no PR, or the PR lookup failed)
    from ``pr_cache.branch_ci_status`` for ``branch``. No CI runs is stored
    as ``"none"``.

    Never raises, except ``GitHubRateLimitError``: any other failure is
    logged and swallowed so one bad issue can't block the rest of the batch
    this poll.

    Returns:
        ``health`` with ``ci_status`` / ``ci_conclusion`` set, or with
        ``"ci"`` in ``lookup_error`` on an error.
    """
    try:
        status = (
            pr_cache.ci_status(pr, issue)
            if pr is not None
            else pr_cache.branch_ci_status(branch)
        )
        run = status.get("run", {})
        return replace(
            health,
            ci_status=run.get("status") or "none",
            ci_conclusion=run.get("conclusion"),
            ci_run_url=run.get("url") or None,
            ci_run_count=len(run.get("run_ids") or []) or None,
        )
    except Exception as exc:  # pylint: disable=broad-exception-caught  # non-blocking by design
        return _failed(health, "ci", "check CI status", exc, log_level)


def _check_alerts(
    health: PrHealth,
    issue: IssueData | None,
    pr: OpenPullRequest,
    pr_cache: PullRequestCache,
    log_level: int,
) -> PrHealth:
    """Record the PR head's open code-scanning alerts.

    Alerts count only once ``final`` is true, because until every CI run on
    the head completed GitHub still reports the previous commit's alerts.
    Skipped results (403/404) always carry no alerts.

    Never raises, except ``GitHubRateLimitError``: any other failure is
    logged and swallowed so one bad issue can't block the rest of the batch
    this poll.

    Returns:
        ``health`` with ``alerts`` / ``alerts_final`` set, or with
        ``"alerts"`` in ``lookup_error`` on an error.
    """
    try:
        result = pr_cache.alerts(pr, issue)
        return replace(
            health,
            alerts=tuple(result["alerts"]),
            alerts_final=result["final"],
            alerts_skipped=result.get("skipped"),
        )
    except Exception as exc:  # pylint: disable=broad-exception-caught  # non-blocking by design
        return _failed(health, "alerts", "check alerts", exc, log_level)


def _check_review_comments(
    health: PrHealth,
    issue: IssueData | None,
    pr: OpenPullRequest,
    pr_cache: PullRequestCache,
    review_label_name: str,
    created_label_name: str,
    trusted: frozenset[str],
    first_hit_only: bool,
    log_level: int,
) -> PrHealth:
    """Record outstanding review feedback, split by trusted and untrusted author.

    Only items by trusted authors (OWNER/MEMBER/COLLABORATOR or a login in
    ``trusted``) set ``trusted_feedback``. Unresolved threads always count.
    Changes-requested reviews and conversation comments count only if newer
    than the last status-91 → status-10 relabel; comments whose first line
    carries ❌ (automated mcp-coder notes) never count. "Comment" reviews
    (``commented_reviews``) count like conversation comments, but only
    trusted ones by a non-``[bot]`` login: the others are dropped up front and
    never reach ``untrusted_feedback``. A later approval does not cancel a
    "Comment" review. Untrusted items that would otherwise count go to
    ``untrusted_feedback``. With ``first_hit_only`` a trusted thread ends the
    check early, without ``untrusted_feedback``; without it the check runs to
    the end and also fills ``approved``. Without ``issue`` (a PR without an
    issue) no label events are read: the watermark is the handled watermark
    in ``health.review_watermark`` and filters conversation comments and
    "Comment" reviews only, so feedback is the unresolved threads, every
    standing changes-requested review and the trusted conversation comments
    and "Comment" reviews newer than it, except those by the PR author or a
    ``[bot]`` login; untrusted conversation comments are ignored there. A
    non-empty ``unavailable`` section records
    ``"feedback"`` in ``lookup_error``; the check goes on with the partial
    data.

    Never raises, except ``GitHubRateLimitError``: any other failure is
    logged and swallowed so one bad issue can't block the rest of the batch
    this poll.

    Returns:
        ``health`` with ``trusted_feedback`` (and, unless the check ended at
        a trusted thread, ``untrusted_feedback`` and the four trusted
        counts) set, or with
        ``"review_comments"`` in ``lookup_error`` on an error.
    """
    try:

        def trusted_login(login: str | None, association: str | None) -> bool:
            return is_trusted_author(login, association, trusted)

        def ok(item: FeedbackItem) -> bool:
            return trusted_login(item["author"], item["author_association"])

        feedback = pr_cache.feedback(pr, issue)
        if feedback["unavailable"]:
            health = replace(health, lookup_error=(*health.lookup_error, "feedback"))
        threads = feedback["unresolved_threads"]
        trusted_threads = sum(1 for t in threads if ok(t))
        if trusted_threads and first_hit_only:
            return replace(health, trusted_feedback=True)

        reviews: list[tuple[FeedbackItem, str | None]] = [
            (r, r["submitted_at"]) for r in feedback["changes_requested"]
        ]
        comments: list[tuple[FeedbackItem, str | None]] = [
            (c, c["created_at"])
            for c in feedback["conversation_comments"]
            if not is_marked(c["body"])
            and (
                issue is not None
                or (_counts_on_pr_row(c["author"], pr["user"]) and ok(c))
            )
        ]
        comment_reviews: list[tuple[FeedbackItem, str | None]] = [
            (r, r["submitted_at"])
            for r in feedback["commented_reviews"]
            if not (r["author"] or "").endswith("[bot]")
            and not is_marked(r["body"])
            and ok(r)
            and (issue is not None or _counts_on_pr_row(r["author"], pr["user"]))
        ]
        if issue is None:
            watermark = health.review_watermark
        elif reviews or comments or comment_reviews:
            watermark = _review_comments_watermark(
                pr_cache.label_events(pr, issue),
                review_label_name,
                created_label_name,
            )
        else:
            watermark = None

        def newer(dated: list[tuple[FeedbackItem, str | None]]) -> list[FeedbackItem]:
            return [
                item
                for item, ts in dated
                if ts is None or watermark is None or ts > watermark
            ]

        new_reviews = newer(reviews) if issue is not None else [r for r, _ in reviews]
        new_comments = newer(comments)
        trusted_changes_requested = sum(1 for r in new_reviews if ok(r))
        trusted_comments = sum(1 for c in new_comments if ok(c))
        trusted_comment_reviews = len(newer(comment_reviews))
        untrusted: list[FeedbackItem] = [t for t in threads if not ok(t)]
        untrusted.extend(item for item in new_reviews + new_comments if not ok(item))
        return replace(
            health,
            trusted_feedback=(
                trusted_threads
                + trusted_changes_requested
                + trusted_comments
                + trusted_comment_reviews
                > 0
            ),
            trusted_threads=trusted_threads,
            trusted_changes_requested=trusted_changes_requested,
            trusted_comments=trusted_comments,
            trusted_comment_reviews=trusted_comment_reviews,
            review_watermark=watermark,
            untrusted_feedback=tuple(untrusted),
            approved=(
                None
                if first_hit_only
                else _approved(
                    feedback.get("approvals"),
                    feedback["changes_requested"],
                    "threads" in feedback["unavailable"],
                    trusted_login,
                )
            ),
        )
    except Exception as exc:  # pylint: disable=broad-exception-caught  # non-blocking by design
        return _failed(
            health, "review_comments", "check review comments", exc, log_level
        )


def _approved(
    approvals: object,
    changes_requested: list[ChangesRequestedData],
    reviews_unavailable: bool,
    ok: Callable[[str | None, str | None], bool],
) -> bool | None:
    """Decide whether trusted reviewers approved the PR.

    A standing changes-requested review by a trusted author blocks the
    approval regardless of the comment watermark: GitHub keeps it in force
    until it is dismissed or superseded.

    Returns:
        True if a trusted reviewer's latest review is an approval and no
        trusted changes-requested review stands; False otherwise; None when
        the review data could not be fetched or ``approvals`` is missing
        (older mcp-workspace or a cache slot written before it).
    """
    if reviews_unavailable or not isinstance(approvals, list):
        return None
    if any(ok(r["author"], r["author_association"]) for r in changes_requested):
        return False
    return any(ok(a["author"], a["author_association"]) for a in approvals)
