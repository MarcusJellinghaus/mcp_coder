"""Issue timeline loading: GitHub events, comments, closing PRs and executor-job builds.

Takes plain values, not the hub's repo registry, so any front-end can call it.
Each part fails on its own (events, comments, PRs, builds); its reason ends up
in the ``IssueTimeline`` and the other parts still show.

Builds are searched back to the issue's first status change, at most the
newest ``BUILDS_CAP_HISTORY``: page 1 holds the newest ``BUILDS_SEARCHED``, a
second request the rest when page 1 does not reach the issue's start.
``jenkins_note`` says which builds were searched and which were not loaded.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime

from mcp_coder.jenkins_operations.client import JenkinsClient, create_jenkins_client
from mcp_coder.jenkins_operations.client_base import JenkinsTimeoutError
from mcp_coder.jenkins_operations.executor import parse_build
from mcp_coder.jenkins_operations.models import BuildInfo
from mcp_coder.mcp_workspace_github import (
    EventData,
    GithubException,
    IssueEventType,
    IssueManager,
    IssuePRs,
    RepoIdentifier,
    get_trusted_commenters,
    is_trusted_author,
    query_issue_prs,
)
from mcp_coder.workflow_utils.rate_limit import as_rate_limit

from .timeline import (
    BuildEntry,
    CommentEntry,
    IssueTimeline,
    PrEvent,
    PrEventKind,
    StateChange,
    StatusChange,
    build_timeline,
    changes_from_events,
    comment_entry,
    parse_event_time,
)

logger = logging.getLogger(__name__)

BUILDS_SEARCHED = 100
BUILDS_CAP_HISTORY = 1000
PR_LOOKUP_FAILED = "PR lookup failed"
NOT_FOUND_STATUSES = (404, 410)
HISTORY_EVENT_TYPES = (
    IssueEventType.LABELED,
    IssueEventType.UNLABELED,
    IssueEventType.CLOSED,
    IssueEventType.REOPENED,
)


def rate_limit_text(until: datetime | None) -> str:
    """Return the reason shown for a rate-limited GitHub part, in local time."""
    if until is None:
        return "rate limited (reset time unknown)"
    return f"rate limited until {until.astimezone():%H:%M}"


def _reason(exc: Exception) -> tuple[str, bool]:
    """Return the reason text of a failed GitHub request and if it was a rate limit."""
    rate_limit = as_rate_limit(exc)
    if rate_limit is not None:
        return rate_limit_text(rate_limit.reset_at), True
    return str(exc), False


@dataclass(frozen=True)
class _GithubPart:
    """The GitHub part of a timeline: events, comments and their failure reasons.

    Attributes:
        events: The issue's label and state events; ``[]`` on failure.
        comments: The issue's comments; ``[]`` on failure.
        events_error: Why the events are missing; ``None`` when they loaded.
        comments_error: Why the comments are missing; ``None`` when they loaded.
        manager: The manager for the PR lookup; ``None`` when the lookup must
            be skipped (paused, no manager, or a rate limit was hit).
        not_found: GitHub reported the issue as missing (404 / 410).
    """

    events: list[EventData] = field(default_factory=list)
    comments: list[CommentEntry] = field(default_factory=list)
    events_error: str | None = None
    comments_error: str | None = None
    manager: IssueManager | None = None
    not_found: bool = False


def _github_part(
    repo_url: str, number: int, paused_until: datetime | None
) -> _GithubPart:
    """Return events, comments, their reasons, and the manager for the PR lookup.

    One ``IssueManager`` serves all requests. Makes no GitHub call while the
    engine is paused by a rate limit; a rate limit on the events request
    skips the comments request. A failed part is ``[]`` with its reason. The
    manager is ``None`` when the PR lookup must be skipped: paused, the
    manager could not be built, or a rate limit was hit. ``not_found`` is set
    when the events request reported the issue as missing (404 / 410).
    """
    if paused_until is not None:
        reason = rate_limit_text(paused_until)
        return _GithubPart(events_error=reason, comments_error=reason)
    try:
        manager = IssueManager(repo_url=repo_url)
    # Each part must fail on its own: no manager drops every GitHub part.
    except Exception as exc:  # pylint: disable=broad-exception-caught
        reason = _reason(exc)[0]
        return _GithubPart(events_error=reason, comments_error=reason)
    events: list[EventData] = []
    events_error: str | None = None
    not_found = False
    try:
        events = manager.get_issue_events(number, event_types=list(HISTORY_EVENT_TYPES))
    # Each part must fail on its own: any error drops only the events part.
    except Exception as exc:  # pylint: disable=broad-exception-caught
        events_error, limited = _reason(exc)
        if limited:
            return _GithubPart(events_error=events_error, comments_error=events_error)
        not_found = (
            isinstance(exc, GithubException) and exc.status in NOT_FOUND_STATUSES
        )
    try:
        trusted = get_trusted_commenters()
        comments = [
            comment_entry(
                data,
                is_trusted_author(data["user"], data["author_association"], trusted),
            )
            for data in manager.get_comments(number)
        ]
    # Each part must fail on its own: any error drops only the comments part.
    except Exception as exc:  # pylint: disable=broad-exception-caught
        comments_error, limited = _reason(exc)
        return _GithubPart(
            events=events,
            events_error=events_error,
            comments_error=comments_error,
            manager=None if limited else manager,
            not_found=not_found,
        )
    return _GithubPart(events, comments, events_error, None, manager, not_found)


def pr_events(issue_prs: IssuePRs, repo_url: str) -> list[PrEvent]:
    """Return the opened / merged / closed rows of the issue's closing PRs.

    ``merged`` needs the state ``merged``, ``closed`` the state ``closed``;
    a missing or unparseable time drops that row. The URL points to the
    ref's repo, else to the repo of ``repo_url``.
    """
    repo = RepoIdentifier.from_repo_url(repo_url)
    events: list[PrEvent] = []
    for pr in issue_prs.prs:
        full_name, _, pr_number = pr.ref.rpartition("#")
        url = f"https://{repo.hostname}/{full_name or repo.full_name}/pull/{pr_number}"
        candidates: tuple[tuple[PrEventKind, str | None, bool], ...] = (
            ("opened", pr.created_at, True),
            ("merged", pr.merged_at, pr.state == "merged"),
            ("closed", pr.closed_at, pr.state == "closed"),
        )
        for kind, raw, wanted in candidates:
            at = parse_event_time(raw) if wanted and raw is not None else None
            if at is not None:
                events.append(PrEvent(at, kind, pr.ref, pr.author, url))
    return events


def _pr_part(
    manager: IssueManager | None, skip_reason: str | None, repo_url: str, number: int
) -> tuple[list[PrEvent], str | None]:
    """Return the events of the issue's closing PRs, or ``[]`` and the reason.

    Without a manager the lookup is skipped and ``skip_reason`` (the GitHub
    part's reason) is returned.
    """
    if manager is None:
        return [], skip_reason
    issue_prs = query_issue_prs(manager, number)
    if issue_prs is None:
        # query_issue_prs logs its failure only at DEBUG.
        logger.warning("Timeline: PRs of issue #%s not loaded", number)
        return [], PR_LOOKUP_FAILED
    return pr_events(issue_prs, repo_url), None


def _issue_start(changes: Sequence[StatusChange | StateChange]) -> datetime | None:
    """Return when the issue's first status change happened; ``None`` if none."""
    return next((c.at for c in changes if isinstance(c, StatusChange)), None)


def _cut_off(page: Sequence[BuildInfo], size: int, start: datetime) -> bool:
    """Return whether ``page`` is full and its oldest build started after ``start``.

    Then older builds of the issue may exist beyond the page.
    """
    return len(page) == size and min(b.timestamp for b in page) > start


def _older_builds(
    client: JenkinsClient, job: str, page1: Sequence[BuildInfo], start: datetime
) -> tuple[list[BuildInfo], str]:
    """Return the builds after page 1 up to ``BUILDS_CAP_HISTORY``, and a note suffix.

    Builds already on page 1 are dropped. The suffix says when the cap cut the
    range before ``start``, or why the request failed; then no builds are
    returned and page 1 stays usable.
    """
    try:
        page2 = client.get_job_builds(job, BUILDS_SEARCHED, BUILDS_CAP_HISTORY)
    # Page 1 already loaded: a failing second request only shortens the range.
    # The call does not log its own failure, so it is logged here.
    except Exception as exc:  # pylint: disable=broad-exception-caught
        logger.warning("Timeline: older Jenkins builds of %s not loaded: %s", job, exc)
        if isinstance(exc, JenkinsTimeoutError):
            return [], "; older builds not loaded (Jenkins timed out); rerun"
        return [], f"; older builds not loaded: {exc}"
    seen = {(b.job_path, b.number) for b in page1}
    older = [b for b in page2 if (b.job_path, b.number) not in seen]
    suffix = ""
    if _cut_off(page2, BUILDS_CAP_HISTORY - BUILDS_SEARCHED, start):
        oldest = min(b.timestamp for b in page2)
        suffix = f"; builds before {oldest.astimezone():%Y-%m-%d %H:%M} not loaded"
    return older, suffix


def _jenkins_part(
    repo_name: str, job: str | None, number: int, start: datetime | None
) -> tuple[list[BuildEntry], str | None, str | None]:
    """Return the issue's executor-job builds, why they are missing, and a note.

    Searches the newest ``BUILDS_SEARCHED`` builds; when the issue's ``start``
    is known and that page is full and newer than it, also the builds after
    it, up to the newest ``BUILDS_CAP_HISTORY``. A build belongs to the issue
    by its ``LABEL``, else its display name (``parse_build``), matched by
    config section name and issue number.

    Returns:
        The matched builds, the error (``None`` when page 1 loaded), and the
        note on which builds were searched and which were not loaded
        (``None`` on error).
    """
    if not job:
        return [], f"no executor_job_path for {repo_name}", None
    try:
        client = create_jenkins_client()
        builds = client.get_builds_overview([job], BUILDS_SEARCHED)
    # Each part must fail on its own: any error drops only the Jenkins part.
    # Neither call logs its own failure, so it is logged here.
    except Exception as exc:  # pylint: disable=broad-exception-caught
        logger.warning("Timeline: Jenkins builds of %s not loaded: %s", job, exc)
        return [], str(exc), None
    suffix = ""
    if start is not None and _cut_off(builds, BUILDS_SEARCHED, start):
        older, suffix = _older_builds(client, job, builds, start)
        builds = [*builds, *older]
    note = f"searched the newest {len(builds)} builds of {job}{suffix}"
    entries = [
        BuildEntry(build, parsed.step)
        for build in builds
        if (parsed := parse_build(build)) is not None
        and parsed.repo == repo_name
        and parsed.issue == number
    ]
    return entries, None, note


def load_timeline(
    repo_name: str,
    repo_url: str,
    executor_job_path: str | None,
    number: int,
    paused_until: datetime | None,
    now: datetime,
) -> IssueTimeline:
    """Load one issue's timeline: its GitHub part and at most two Jenkins requests.

    The GitHub part is an events request plus an issue GET and one comments
    page per 30 comments, then one GraphQL lookup of the closing PRs.
    Comments are skipped while paused or after a rate limit on the events
    request; the PR lookup is skipped while paused or after any rate limit.

    Args:
        repo_name: Config section name of the issue's repo; builds match it.
        repo_url: GitHub URL of the repo.
        executor_job_path: Jenkins executor job; ``None`` skips the Jenkins part.
        number: Issue number.
        paused_until: End of a rate-limit pause; while set, the GitHub part
            is skipped.
        now: Load time; the current period lasts until it.

    Returns:
        The timeline rows plus, per part, the reason it failed.
    """
    github = _github_part(repo_url, number, paused_until)
    prs, pr_error = _pr_part(
        github.manager,
        github.events_error or github.comments_error,
        repo_url,
        number,
    )
    changes = changes_from_events(github.events)
    builds, jenkins_error, note = _jenkins_part(
        repo_name, executor_job_path, number, _issue_start(changes)
    )
    rows = build_timeline(changes, builds, now, comments=github.comments, prs=prs)
    return IssueTimeline(
        rows,
        now,
        github.events_error,
        jenkins_error,
        note,
        comments_error=github.comments_error,
        pr_error=pr_error,
        github_not_found=github.not_found,
    )
