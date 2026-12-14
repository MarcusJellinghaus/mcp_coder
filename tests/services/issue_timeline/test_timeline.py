"""Tests for services.issue_timeline.timeline: event parsing and pairing."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from mcp_coder.mcp_workspace_github import EventData
from mcp_coder.services.issue_timeline.timeline import (
    StateChange,
    StatusChange,
    changes_from_events,
    parse_event_time,
)

T0 = datetime(2026, 1, 1, 10, 0, 0, tzinfo=UTC)


def _iso(at: datetime) -> str:
    return at.isoformat()


def _event(
    event: str, label: str | None, created_at: str, actor: str | None = "alice"
) -> EventData:
    return {"event": event, "label": label, "created_at": created_at, "actor": actor}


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


# --- changes_from_events: status pairing ------------------------------------


@pytest.mark.parametrize(
    ("events", "expected"),
    [
        pytest.param([], [], id="empty"),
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
        pytest.param(
            [
                _event("labeled", "status-01:created", _iso(T0)),
                _event("closed", None, _iso(T0 + timedelta(minutes=10))),
                _event(
                    "labeled", "status-02:planning", _iso(T0 + timedelta(minutes=5))
                ),
            ],
            [
                StatusChange(T0, None, "status-01:created", "alice"),
                StatusChange(
                    T0 + timedelta(minutes=5), None, "status-02:planning", "alice"
                ),
                StateChange(T0 + timedelta(minutes=10), "closed", "alice"),
            ],
            id="sorted-by-time",
        ),
        pytest.param(
            [_event("labeled", "status-01:created", "2026-01-01T12:00:00+02:00")],
            [StatusChange(T0, None, "status-01:created", "alice")],
            id="offset-normalised-to-utc",
        ),
    ],
)
def test_changes_from_events(
    events: list[EventData], expected: list[StatusChange | StateChange]
) -> None:
    result = changes_from_events(events)
    assert result == expected
    for change in result:
        assert change.at.tzinfo == UTC


def test_changes_from_events_order_independent_at_equal_time() -> None:
    first = _event("unlabeled", "status-01:created", _iso(T0), "bob")
    second = _event("labeled", "status-02:planning", _iso(T0), "bob")
    third = _event("labeled", "status-03:ready", _iso(T0), "carol")
    forward = changes_from_events([first, second, third])
    backward = changes_from_events([third, second, first])
    assert forward == backward


def test_changes_from_events_prefers_same_actor_pairs() -> None:
    events = [
        _event("unlabeled", "status-01:a", _iso(T0), "alice"),
        _event("unlabeled", "status-02:b", _iso(T0), "bob"),
        _event("labeled", "status-03:c", _iso(T0), "bob"),
        _event("labeled", "status-04:d", _iso(T0), "alice"),
    ]
    result = changes_from_events(events)
    assert len(result) == 2
    assert set(result) == {
        StatusChange(T0, "status-01:a", "status-04:d", "alice"),
        StatusChange(T0, "status-02:b", "status-03:c", "bob"),
    }


def test_changes_from_events_paired_actor_falls_back_to_unlabel_actor() -> None:
    events = [
        _event("unlabeled", "status-01:a", _iso(T0), "bob"),
        _event("labeled", "status-02:b", _iso(T0 + timedelta(seconds=1)), None),
    ]
    assert changes_from_events(events) == [
        StatusChange(T0 + timedelta(seconds=1), "status-01:a", "status-02:b", "bob")
    ]


def test_changes_from_events_state_change_first_at_equal_time() -> None:
    events = [
        _event("labeled", "status-09:done", _iso(T0), "bob"),
        _event("closed", None, _iso(T0), "bob"),
    ]
    assert changes_from_events(events) == [
        StateChange(T0, "closed", "bob"),
        StatusChange(T0, None, "status-09:done", "bob"),
    ]
