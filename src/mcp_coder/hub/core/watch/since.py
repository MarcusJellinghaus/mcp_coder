"""``--since`` look-back: unresolved failures of the window.

The look-back decides from build statuses only; the watch then downloads the
logs of the newest ``FINDING_LOGS`` findings as it prints them.

Per watched issue the newest build that ran in the window decides: running →
skipped (the watch reports it when it ends); a status in ``PROBLEM_STATUSES``
→ a finding. A build's end is its start plus its duration, so a build that
started before the window and ended inside it counts. Builds that never ran
(``not_built``, ``unknown``) and builds that map to no issue are ignored. A
failure label shows from the GitHub label, not from a log (WX-19).
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, time, timedelta

from mcp_coder.jenkins_operations.builds import PROBLEM_STATUSES, build_end
from mcp_coder.jenkins_operations.executor import is_unnamed
from mcp_coder.jenkins_operations.models import BuildInfo

from ..model import IssueKey
from ..sources.jenkins import RECENT_LIMIT

TRUNCATION_MARGIN = timedelta(hours=3)
"""A build that started this long before the window may still end inside it."""
FINDING_LOGS = 5
"""The newest findings whose log the watch downloads and prints; the rest print bare."""
NEVER_RAN = frozenset({"not_built", "unknown"})
"""Statuses of builds that say nothing about their issue."""
_NOT_FINISHED = frozenset({"running", "unknown"})


@dataclass(frozen=True)
class Finding:
    """An issue whose newest build in the window ended badly."""

    key: IssueKey
    build: BuildInfo


def window_start(since: float | time, now: datetime) -> datetime:
    """Return when the window starts.

    Args:
        since: Minutes back, or a local clock time: its latest past
            occurrence (a time later than now is yesterday's).
        now: The current time, timezone-aware.

    Returns:
        The timezone-aware start of the window.
    """
    if isinstance(since, time):
        local = now.astimezone()
        start = local.replace(
            hour=since.hour, minute=since.minute, second=since.second, microsecond=0
        )
        return start - timedelta(days=1) if start > local else start
    return now - timedelta(minutes=since)


def _in_window(build: BuildInfo, start: datetime) -> bool:
    """Return whether a build still runs or ended at or after ``start``."""
    end = build_end(build)
    return end is None or end >= start


def truncation_lines(builds: Sequence[BuildInfo], start: datetime) -> list[str]:
    """Return one ``look-back: listing hit …`` line per job path that may miss builds.

    A job path whose listing holds ``RECENT_LIMIT`` finished builds misses
    older ones; that matters when its oldest listed build ran in the window
    or started less than ``TRUNCATION_MARGIN`` before it.
    """
    lines: list[str] = []
    for path in dict.fromkeys(build.job_path for build in builds):
        finished = [
            b for b in builds if b.job_path == path and b.status not in _NOT_FINISHED
        ]
        if len(finished) < RECENT_LIMIT:
            continue
        oldest = min(finished, key=lambda b: (b.timestamp, b.number))
        if _in_window(oldest, start) or oldest.timestamp > start - TRUNCATION_MARGIN:
            lines.append(
                f"look-back: listing hit {RECENT_LIMIT} builds, oldest started "
                f"{oldest.timestamp.astimezone():%H:%M}; "
                "earlier builds in the window may be missing"
            )
    return lines


def window_builds(
    builds: Sequence[BuildInfo],
    start: datetime,
    registry_key: Callable[[BuildInfo], IssueKey | None],
    watched: Callable[[IssueKey], bool],
) -> dict[IssueKey, list[BuildInfo]]:
    """Return the builds that ran in the window per watched issue, newest first.

    Returns:
        The issues the look-back checks, each with its kept builds.
    """
    groups: dict[IssueKey, list[BuildInfo]] = {}
    for build in builds:
        if build.status in NEVER_RAN or not _in_window(build, start):
            continue
        key = registry_key(build)
        if key is not None and watched(key):
            groups.setdefault(key, []).append(build)
    for group in groups.values():
        group.sort(key=lambda b: (b.timestamp, b.number), reverse=True)
    return groups


def look_back(
    builds: Sequence[BuildInfo],
    since: float | time,
    now: datetime,
    registry_key: Callable[[BuildInfo], IssueKey | None],
    watched: Callable[[IssueKey], bool],
) -> tuple[list[str], list[Finding]]:
    """Find the watched issues whose newest build in the window ended badly.

    Args:
        builds: The listed builds (``BUILD_LIST.builds``).
        since: Minutes back, or a local clock time.
        now: The current time, timezone-aware.
        registry_key: Maps a build to its issue; ``None`` for no issue.
        watched: Whether an issue is watched.

    Returns:
        The info lines without time stamp (truncation lines, the unnamed-build
        note, and without findings the ``no unresolved failures`` summary) and
        the findings, newest issue first.
    """
    start = window_start(since, now)
    lines = truncation_lines(builds, start)
    groups = window_builds(builds, start, registry_key, watched)
    ordered = sorted(
        groups.items(), key=lambda item: item[1][0].timestamp, reverse=True
    )
    findings = [
        Finding(key, group[0])
        for key, group in ordered
        if group[0].status in PROBLEM_STATUSES
    ]
    unnamed = sum(
        b.status == "running" and is_unnamed(b.display_name, b.number) for b in builds
    )
    if unnamed:
        lines.append(
            f"note: {unnamed} unnamed running build(s), e.g. waiting for an agent; "
            "an old failure they retry may be reported"
        )
    if not findings:
        lines.append(
            f"no unresolved failures since {start.astimezone():%H:%M:%S} "
            f"({len(groups)} issues checked)"
        )
    return lines, findings
