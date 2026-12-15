"""Unit tests of the ``--since`` look-back (``hub/core/watch/since.py``)."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, time, timedelta

from mcp_coder.hub.core.model import IssueKey
from mcp_coder.hub.core.sources.jenkins import build_issue
from mcp_coder.hub.core.watch.since import (
    look_back,
    truncation_lines,
    window_start,
)
from mcp_coder.jenkins_operations.models import BuildInfo
from tests.hub.core.watch.harness import KEY, REGISTRY, START, make_build

LOCAL_NOW = datetime(2026, 1, 1, 15, 0).astimezone()
"""15:00 local time."""


def issue_of(build: BuildInfo) -> IssueKey | None:
    """Return the build's issue in the harness registry."""
    mapped = build_issue(build, REGISTRY)
    return mapped[0] if mapped is not None else None


def test_window_start_minutes_back() -> None:
    assert window_start(120.0, START) == START - timedelta(minutes=120)


def test_window_start_earlier_clock_time_is_today() -> None:
    assert window_start(time(14, 32), LOCAL_NOW) == LOCAL_NOW.replace(
        hour=14, minute=32
    )


def test_window_start_later_clock_time_is_yesterday() -> None:
    expected = LOCAL_NOW.replace(hour=15, minute=30) - timedelta(days=1)
    assert window_start(time(15, 30), LOCAL_NOW) == expected


def listing(count: int, oldest_minutes_ago: float) -> list[BuildInfo]:
    """Return ``count`` finished builds of ``JOB``, the oldest started that long ago."""
    return [
        make_build(n, issue=100 + n, minutes_ago=oldest_minutes_ago - n + 1, minutes=1)
        for n in range(1, count + 1)
    ]


WINDOW = START - timedelta(minutes=120)


def test_truncation_full_listing_with_oldest_in_the_window() -> None:
    (text,) = truncation_lines(listing(50, 110), WINDOW)
    oldest = START - timedelta(minutes=110)
    assert text == (
        f"look-back: listing hit 50 builds, oldest started "
        f"{oldest.astimezone():%H:%M}; earlier builds in the window may be missing"
    )


def test_truncation_oldest_less_than_three_hours_before_the_window() -> None:
    assert len(truncation_lines(listing(50, 120 + 170), WINDOW)) == 1


def test_no_truncation_when_the_oldest_started_earlier() -> None:
    assert not truncation_lines(listing(50, 120 + 190), WINDOW)


def test_no_truncation_below_the_limit() -> None:
    assert not truncation_lines(listing(49, 110), WINDOW)


def test_running_builds_do_not_count_towards_the_limit() -> None:
    builds = listing(49, 110) + [make_build(99, status="running", issue=99)]
    assert not truncation_lines(builds, WINDOW)


def test_look_back_ignores_unwatched_issues() -> None:
    builds = [
        make_build(10, status="failure", minutes_ago=40),
        make_build(11, status="failure", issue=44, minutes_ago=30),
    ]

    lines, findings = look_back(builds, 120.0, START, issue_of, KEY.__eq__)

    assert [(f.key, f.build.number) for f in findings] == [(KEY, 10)]
    assert not lines


def test_look_back_counts_unnamed_running_builds() -> None:
    waiting = replace(make_build(12, status="running"), display_name="#12", label=None)

    lines, findings = look_back([waiting], 120.0, START, issue_of, bool)

    assert not findings
    assert lines[0].startswith("note: 1 unnamed running build(s)")
    assert lines[1].endswith("(0 issues checked)")
