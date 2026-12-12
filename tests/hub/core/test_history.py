"""Tests for hub.core.history: pairing, ordering and text of history entries."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from mcp_coder.hub.core.history import (
    BuildEntry,
    HistoryEntry,
    StateChange,
    StatusChange,
    build_history,
    console_url,
    entry_text,
    entry_time,
    format_duration,
    parse_event_time,
)
from mcp_coder.jenkins_operations.models import BuildInfo
from mcp_coder.mcp_workspace_github import EventData

T0 = datetime(2026, 1, 1, 10, 0, 0, tzinfo=UTC)


def _iso(at: datetime) -> str:
    return at.isoformat()


def _event(
    event: str, label: str | None, created_at: str, actor: str | None = "alice"
) -> EventData:
    return {"event": event, "label": label, "created_at": created_at, "actor": actor}


def _build(
    number: int,
    ts: datetime,
    status: str = "success",
    duration_ms: int | None = 60000,
    url: str | None = None,
) -> BuildInfo:
    return BuildInfo(
        job_path="Windows-Agents/Executor",
        folder="Windows-Agents",
        job_name="Executor",
        number=number,
        status=status,
        timestamp=ts,
        duration_ms=duration_ms,
        url=url if url is not None else f"https://jenkins/job/Executor/{number}/",
    )


def _entry(number: int, ts: datetime, step: str = "implement") -> BuildEntry:
    return BuildEntry(_build(number, ts), step)


def _local(at: datetime) -> str:
    return at.astimezone().strftime("%Y-%m-%d %H:%M")


# --- parse_event_time -------------------------------------------------------


@pytest.mark.parametrize(
    ("created_at", "expected"),
    [
        ("2026-01-01T10:00:00Z", T0),
        ("2026-01-01T10:00:00+00:00", T0),
        ("2026-01-01T12:00:00+02:00", T0),
        ("2026-01-01T10:00:00", T0),
        ("", None),
        ("not a time", None),
    ],
)
def test_parse_event_time(created_at: str, expected: datetime | None) -> None:
    result = parse_event_time(created_at)
    assert result == expected
    if result is not None:
        assert result.tzinfo == UTC


# --- build_history: status pairing ------------------------------------------


@pytest.mark.parametrize(
    ("events", "expected"),
    [
        pytest.param(
            [
                _event("unlabeled", "status-01:created", _iso(T0), "bob"),
                _event(
                    "labeled",
                    "status-02:planning",
                    _iso(T0 + timedelta(seconds=3)),
                    "alice",
                ),
            ],
            [
                StatusChange(
                    T0 + timedelta(seconds=3),
                    "status-01:created",
                    "status-02:planning",
                    "alice",
                )
            ],
            id="paired-within-window",
        ),
        pytest.param(
            [
                _event("unlabeled", "status-01:created", _iso(T0), "bob"),
                _event(
                    "labeled",
                    "status-02:planning",
                    _iso(T0 + timedelta(seconds=6)),
                    "alice",
                ),
            ],
            [
                StatusChange(T0, "status-01:created", None, "bob"),
                StatusChange(
                    T0 + timedelta(seconds=6), None, "status-02:planning", "alice"
                ),
            ],
            id="outside-window-unpaired",
        ),
        pytest.param(
            [_event("labeled", "status-01:created", _iso(T0))],
            [StatusChange(T0, None, "status-01:created", "alice")],
            id="unpaired-labeled",
        ),
        pytest.param(
            [_event("unlabeled", "status-01:created", _iso(T0))],
            [StatusChange(T0, "status-01:created", None, "alice")],
            id="unpaired-unlabeled",
        ),
        pytest.param(
            [
                _event("labeled", "bug", _iso(T0)),
                _event("unlabeled", "enhancement", _iso(T0)),
                _event("labeled", "status-03f:old-name", _iso(T0)),
            ],
            [StatusChange(T0, None, "status-03f:old-name", "alice")],
            id="non-status-dropped-old-name-kept",
        ),
        pytest.param(
            [
                _event("closed", None, _iso(T0), "bob"),
                _event("reopened", None, _iso(T0 + timedelta(minutes=1)), None),
            ],
            [
                StateChange(T0, "closed", "bob"),
                StateChange(T0 + timedelta(minutes=1), "reopened", None),
            ],
            id="closed-reopened",
        ),
        pytest.param(
            [
                _event("labeled", "status-01:created", ""),
                _event("labeled", "status-02:planning", "garbage"),
                _event("labeled", "status-03:ready", _iso(T0)),
            ],
            [StatusChange(T0, None, "status-03:ready", "alice")],
            id="empty-and-malformed-time-skipped",
        ),
    ],
)
def test_build_history_events(
    events: list[EventData], expected: list[HistoryEntry]
) -> None:
    assert build_history(events, []) == expected


def test_build_history_order_independent_at_equal_time() -> None:
    first = _event("unlabeled", "status-01:created", _iso(T0), "bob")
    second = _event("labeled", "status-02:planning", _iso(T0), "bob")
    third = _event("labeled", "status-03:ready", _iso(T0), "carol")
    forward = build_history([first, second, third], [])
    backward = build_history([third, second, first], [])
    assert forward == backward


def test_build_history_prefers_same_actor_pairs() -> None:
    events = [
        _event("unlabeled", "status-01:a", _iso(T0), "alice"),
        _event("unlabeled", "status-02:b", _iso(T0), "bob"),
        _event("labeled", "status-03:c", _iso(T0), "bob"),
        _event("labeled", "status-04:d", _iso(T0), "alice"),
    ]
    result = build_history(events, [])
    assert set(result) == {
        StatusChange(T0, "status-01:a", "status-04:d", "alice"),
        StatusChange(T0, "status-02:b", "status-03:c", "bob"),
    }


def test_build_history_paired_actor_falls_back_to_unlabel_actor() -> None:
    events = [
        _event("unlabeled", "status-01:a", _iso(T0), "bob"),
        _event("labeled", "status-02:b", _iso(T0 + timedelta(seconds=1)), None),
    ]
    assert build_history(events, []) == [
        StatusChange(T0 + timedelta(seconds=1), "status-01:a", "status-02:b", "bob")
    ]


# --- build_history: builds and ordering -------------------------------------


@pytest.mark.parametrize(
    ("events", "builds", "expected"),
    [
        pytest.param([], [], [], id="both-empty"),
        pytest.param(
            [],
            [_entry(2, T0 + timedelta(minutes=5)), _entry(1, T0)],
            [_entry(1, T0), _entry(2, T0 + timedelta(minutes=5))],
            id="builds-only-sorted",
        ),
        pytest.param(
            [],
            [_entry(3, T0), _entry(2, T0)],
            [_entry(2, T0), _entry(3, T0)],
            id="builds-equal-time-by-number",
        ),
        pytest.param(
            [_event("labeled", "status-01:created", _iso(T0))],
            [],
            [StatusChange(T0, None, "status-01:created", "alice")],
            id="events-only",
        ),
        pytest.param(
            [
                _event("labeled", "status-01:created", _iso(T0)),
                _event("closed", None, _iso(T0 + timedelta(minutes=10))),
            ],
            [
                _entry(2, T0 + timedelta(minutes=20)),
                _entry(1, T0 + timedelta(minutes=5)),
            ],
            [
                StatusChange(T0, None, "status-01:created", "alice"),
                _entry(1, T0 + timedelta(minutes=5)),
                StateChange(T0 + timedelta(minutes=10), "closed", "alice"),
                _entry(2, T0 + timedelta(minutes=20)),
            ],
            id="interleaved-by-time",
        ),
        pytest.param(
            [_event("labeled", "status-01:created", _iso(T0))],
            [_entry(1, T0)],
            [StatusChange(T0, None, "status-01:created", "alice"), _entry(1, T0)],
            id="change-before-build-at-equal-time",
        ),
        pytest.param(
            [_event("labeled", "status-01:created", "2026-01-01T12:00:00+02:00")],
            [_entry(1, T0 - timedelta(minutes=30))],
            [
                _entry(1, T0 - timedelta(minutes=30)),
                StatusChange(T0, None, "status-01:created", "alice"),
            ],
            id="offset-compared-as-utc",
        ),
    ],
)
def test_build_history_ordering(
    events: list[EventData],
    builds: list[BuildEntry],
    expected: list[HistoryEntry],
) -> None:
    result = build_history(events, builds)
    assert result == expected
    for entry in result:
        assert entry_time(entry).tzinfo == UTC


# --- formatting --------------------------------------------------------------


@pytest.mark.parametrize(
    ("ms", "expected"),
    [(0, "0 s"), (59999, "59 s"), (60000, "1 min"), (3_725_000, "62 min")],
)
def test_format_duration(ms: int, expected: str) -> None:
    assert format_duration(ms) == expected


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://jenkins/job/Executor/5/", "https://jenkins/job/Executor/5/console"),
        ("https://jenkins/job/Executor/5", "https://jenkins/job/Executor/5/console"),
    ],
)
def test_console_url(url: str, expected: str) -> None:
    assert console_url(_build(5, T0, url=url)) == expected


@pytest.mark.parametrize(
    ("entry", "suffix"),
    [
        (
            StatusChange(T0, "status-01:created", "status-02:planning", "alice"),
            "  status-01:created → status-02:planning  by alice",
        ),
        (
            StatusChange(T0, None, "status-02:planning", None),
            "  — → status-02:planning",
        ),
        (StatusChange(T0, "status-01:created", None, None), "  status-01:created → —"),
        (StateChange(T0, "closed", "bob"), "  issue closed  by bob"),
        (StateChange(T0, "reopened", None), "  issue reopened"),
        (BuildEntry(_build(7, T0), "implement"), "  implement #7  1 min  success"),
        (
            BuildEntry(_build(7, T0, status="failure", duration_ms=5000), "plan"),
            "  plan #7  5 s  failure",
        ),
        (
            BuildEntry(_build(7, T0, status="running", duration_ms=None), "implement"),
            "  implement #7  running",
        ),
        (
            BuildEntry(_build(7, T0, status="aborted", duration_ms=None), "implement"),
            "  implement #7  aborted",
        ),
    ],
)
def test_entry_text(entry: HistoryEntry, suffix: str) -> None:
    assert entry_text(entry) == _local(T0) + suffix
