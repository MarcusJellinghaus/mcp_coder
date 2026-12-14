"""Issue timeline loading: the GitHub events and executor-job builds of one issue.

Takes plain values, not the hub's repo registry, so any front-end can call it.
Each part fails on its own; its reason ends up in the ``IssueTimeline`` and
the other part still shows.
"""

from __future__ import annotations

import logging
from datetime import datetime

from mcp_coder.jenkins_operations.client import create_jenkins_client
from mcp_coder.jenkins_operations.executor import parse_build
from mcp_coder.mcp_workspace_github import (
    EventData,
    IssueEventType,
    IssueIdentityMismatchError,
    IssueManager,
)
from mcp_coder.workflow_utils.rate_limit import as_rate_limit

from .timeline import BuildEntry, IssueTimeline, build_timeline, changes_from_events

logger = logging.getLogger(__name__)

BUILDS_SEARCHED = 100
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


def _github_part(
    repo_url: str, number: int, paused_until: datetime | None
) -> tuple[list[EventData], str | None]:
    """Return the issue's label and state events, or ``[]`` and the reason.

    Makes no GitHub call while the engine is paused by a rate limit.
    """
    if paused_until is not None:
        return [], rate_limit_text(paused_until)
    try:
        manager = IssueManager(repo_url=repo_url)
        events = manager.get_issue_events(number, event_types=list(HISTORY_EVENT_TYPES))
    except IssueIdentityMismatchError as exc:
        return [], str(exc)
    # Each part must fail on its own: any error drops only the GitHub part.
    except Exception as exc:  # pylint: disable=broad-exception-caught
        rate_limit = as_rate_limit(exc)
        if rate_limit is not None:
            return [], rate_limit_text(rate_limit.reset_at)
        return [], str(exc)
    return events, None


def _jenkins_part(
    repo_name: str, job: str | None, number: int
) -> tuple[list[BuildEntry], str | None]:
    """Return the issue's executor-job builds, or ``[]`` and the reason.

    Searches the newest ``BUILDS_SEARCHED`` builds; a build belongs to the
    issue by its ``LABEL``, else its display name (``parse_build``), matched by
    config section name and issue number.
    """
    if not job:
        return [], f"no executor_job_path for {repo_name}"
    try:
        builds = create_jenkins_client().get_builds_overview([job], BUILDS_SEARCHED)
    # Each part must fail on its own: any error drops only the Jenkins part.
    # Neither call logs its own failure, so it is logged here.
    except Exception as exc:  # pylint: disable=broad-exception-caught
        logger.warning("Timeline: Jenkins builds of %s not loaded: %s", job, exc)
        return [], str(exc)
    entries = [
        BuildEntry(build, parsed.step)
        for build in builds
        if (parsed := parse_build(build)) is not None
        and parsed.repo == repo_name
        and parsed.issue == number
    ]
    return entries, None


def load_timeline(
    repo_name: str,
    repo_url: str,
    executor_job_path: str | None,
    number: int,
    paused_until: datetime | None,
    now: datetime,
) -> IssueTimeline:
    """Load the timeline of one issue: at most one GitHub and one Jenkins request.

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
    events, github_error = _github_part(repo_url, number, paused_until)
    builds, jenkins_error = _jenkins_part(repo_name, executor_job_path, number)
    note = (
        None
        if jenkins_error
        else f"searched the newest {BUILDS_SEARCHED} builds of {executor_job_path}"
    )
    rows = build_timeline(changes_from_events(events), builds, now)
    return IssueTimeline(rows, now, github_error, jenkins_error, note)
