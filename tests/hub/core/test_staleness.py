"""Tests for hub.core.staleness."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest

from mcp_coder.hub.core.model import Fact, PartKey
from mcp_coder.hub.core.sources.issue_cache import LAUNCH_PREVIEW, ME
from mcp_coder.hub.core.sources.sessions import SESSIONS_SUMMARY
from mcp_coder.hub.core.staleness import global_stale, is_stale, row_stale
from tests.hub.conftest import NOW, make_issue

MINUTE = timedelta(minutes=1)
SECOND = timedelta(seconds=1)
OTHER: PartKey[int] = PartKey("other")

GlobalFacts = dict[str, dict[PartKey[Any], Fact[Any]]]


def _at(age: timedelta, error: str | None = None) -> Fact[Any]:
    return Fact("v", NOW - age, error)


@pytest.mark.parametrize(
    ("fact", "interval", "expected"),
    [
        (_at(timedelta(0), "boom"), MINUTE, True),
        (_at(3 * MINUTE - SECOND), MINUTE, False),
        (_at(3 * MINUTE), MINUTE, False),
        (_at(3 * MINUTE + SECOND), MINUTE, True),
        (_at(timedelta(hours=5)), None, False),
        (_at(timedelta(hours=5), "boom"), None, True),
        (Fact("v", None), MINUTE, False),
    ],
    ids=[
        "error",
        "just-below",
        "exactly-3x",
        "just-above",
        "no-interval",
        "no-interval-error",
        "no-read-time",
    ],
)
def test_is_stale_table(
    fact: Fact[Any], interval: timedelta | None, expected: bool
) -> None:
    assert is_stale(fact, interval, NOW) is expected


def test_stretched_interval_does_not_grey() -> None:
    fact = _at(10 * MINUTE)
    assert is_stale(fact, MINUTE, NOW) is True
    assert is_stale(fact, 5 * MINUTE, NOW) is False


def test_launch_preview_and_me_go_stale_by_issue_cache_interval() -> None:
    old = _at(10 * MINUTE)
    facts: GlobalFacts = {"issue_cache": {LAUNCH_PREVIEW: old, ME: old}}
    stretched = global_stale(facts, {"issue_cache": 5 * MINUTE}, NOW)
    assert not stretched
    names = global_stale(facts, {"issue_cache": MINUTE}, NOW)
    assert names == {"launch_preview", "me", "status_rows"}


@pytest.mark.parametrize(
    ("stale_part", "expected"),
    [
        (None, set()),
        ("sessions_summary", {"sessions_summary", "status_rows"}),
        ("launch_preview", {"launch_preview", "status_rows"}),
        ("other", {"other"}),
    ],
)
def test_status_rows_stale_exactly_with_its_inputs(
    stale_part: str | None, expected: set[str]
) -> None:
    def fact(name: str) -> Fact[Any]:
        return _at(timedelta(0), "boom" if name == stale_part else None)

    facts: GlobalFacts = {
        "sessions": {SESSIONS_SUMMARY: fact("sessions_summary")},
        "issue_cache": {LAUNCH_PREVIEW: fact("launch_preview")},
        "cyc": {OTHER: fact("other")},
    }
    intervals = {"sessions": MINUTE, "issue_cache": MINUTE, "cyc": MINUTE}
    assert global_stale(facts, intervals, NOW) == expected


def test_row_stale_lists_only_stale_parts() -> None:
    issue = Fact(make_issue(1), NOW - 10 * MINUTE)
    parts = {"sessions": _at(timedelta(0), "boom"), "prs": _at(timedelta(0))}
    intervals = {"issue_cache": MINUTE, "sessions": MINUTE, "prs": MINUTE}
    names = row_stale(issue, parts, frozenset({"me"}), intervals, NOW)
    assert names == {"issue", "sessions", "me"}


def test_row_stale_fresh_row_has_only_the_global_names() -> None:
    issue = Fact(make_issue(1), NOW)
    names = row_stale(issue, {"prs": _at(SECOND)}, frozenset(), {"prs": MINUTE}, NOW)
    assert names == frozenset()
