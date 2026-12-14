"""Issue timeline loading: GitHub events, comments and executor-job builds of an issue.

Takes plain values, not the hub's repo registry, so any front-end can call it.
Each part fails on its own (events, comments, builds); its reason ends up in
the ``IssueTimeline`` and the other parts still show.

Builds are searched back to the issue's first status change, at most the
newest ``BUILDS_CAP_HISTORY``: page 1 holds the newest ``BUILDS_SEARCHED``, a
second request the rest when page 1 does not reach the issue's start.
``jenkins_note`` says which builds were searched and which were not loaded.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from datetime import datetime

from mcp_coder.jenkins_operations.client import JenkinsClient, create_jenkins_client
from mcp_coder.jenkins_operations.client_base import JenkinsTimeoutError
from mcp_coder.jenkins_operations.executor import parse_build
from mcp_coder.jenkins_operations.models import BuildInfo
from mcp_coder.mcp_workspace_github import (
    EventData,
    IssueEventType,
    IssueManager,
    get_trusted_commenters,
    is_trusted_author,
)
from mcp_coder.workflow_utils.rate_limit import as_rate_limit

from .timeline import (
    BuildEntry,
    CommentEntry,
    IssueTimeline,
    StateChange,
    StatusChange,
    build_timeline,
    changes_from_events,
    comment_entry,
)

logger = logging.getLogger(__name__)

BUILDS_SEARCHED = 100
BUILDS_CAP_HISTORY = 1000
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


def _github_part(
    repo_url: str, number: int, paused_until: datetime | None
) -> tuple[list[EventData], list[CommentEntry], str | None, str | None]:
    """Return events, comments, the events reason and the comments reason.

    One ``IssueManager`` serves both requests. Makes no GitHub call while the
    engine is paused by a rate limit; a rate limit on the events request
    skips the comments request. A failed part is ``[]`` with its reason.
    """
    if paused_until is not None:
        reason = rate_limit_text(paused_until)
        return [], [], reason, reason
    try:
        manager = IssueManager(repo_url=repo_url)
    # Each part must fail on its own: no manager drops both GitHub parts.
    except Exception as exc:  # pylint: disable=broad-exception-caught
        reason = _reason(exc)[0]
        return [], [], reason, reason
    events: list[EventData] = []
    events_error: str | None = None
    try:
        events = manager.get_issue_events(number, event_types=list(HISTORY_EVENT_TYPES))
    # Each part must fail on its own: any error drops only the events part.
    except Exception as exc:  # pylint: disable=broad-exception-caught
        events_error, limited = _reason(exc)
        if limited:
            return [], [], events_error, events_error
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
        return events, [], events_error, _reason(exc)[0]
    return events, comments, events_error, None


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
    page per 30 comments. Comments are skipped while paused or after a rate
    limit on the events request.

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
    events, comments, github_error, comments_error = _github_part(
        repo_url, number, paused_until
    )
    changes = changes_from_events(events)
    builds, jenkins_error, note = _jenkins_part(
        repo_name, executor_job_path, number, _issue_start(changes)
    )
    rows = build_timeline(changes, builds, now, comments=comments)
    return IssueTimeline(rows, now, github_error, jenkins_error, note, comments_error)
