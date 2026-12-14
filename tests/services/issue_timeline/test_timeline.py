"""Tests for services.issue_timeline.timeline: parsing, pairing, build_timeline."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from mcp_coder.jenkins_operations.models import BuildInfo
from mcp_coder.mcp_workspace_github import EventData
from mcp_coder.services.issue_timeline.timeline import (
    BUILD_START_TOLERANCE,
    BuildEntry,
    Period,
    StateChange,
    StatusChange,
    build_timeline,
    changes_from_events,
    label_category,
    parse_event_time,
)

T0 = datetime(2026, 1, 1, 10, 0, 0, tzinfo=UTC)

P03 = "status-03:planning"  # bot_busy of create-plan
P04 = "status-04:plan-review"  # human_action
P05 = "status-05:plan-ready"  # bot_pickup
P06 = "status-06:implementing"  # bot_busy of implement
P07 = "status-07:code-review"  # human_action
MERGED = "status-99:merged"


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


# --- build_timeline ---------------------------------------------------------


def _m(minutes: float) -> datetime:
    return T0 + timedelta(minutes=minutes)


def _sc(
    minutes: float, frm: str | None, to: str | None, actor: str | None = "alice"
) -> StatusChange:
    return StatusChange(_m(minutes), frm, to, actor)


def _build(number: int, minutes: float, step: str = "implement") -> BuildEntry:
    return BuildEntry(
        BuildInfo(
            job_path="Windows-Agents/Executor",
            folder="Windows-Agents",
            job_name="Executor",
            number=number,
            status="SUCCESS",
            timestamp=_m(minutes),
            duration_ms=None,
            url=f"https://jenkins/job/Executor/{number}/",
        ),
        step,
    )


def _periods(rows: tuple[object, ...]) -> list[Period]:
    return [row for row in rows if isinstance(row, Period)]


@pytest.mark.parametrize(
    ("label", "expected"),
    [
        (P05, "bot_pickup"),
        (P06, "bot_busy"),
        (P07, "human_action"),
        ("status-xx:unknown", None),
        (None, None),
    ],
)
def test_label_category(label: str | None, expected: str | None) -> None:
    assert label_category(label) == expected


def test_build_timeline_periods_durations_and_roles() -> None:
    changes: list[StatusChange | StateChange] = [
        _sc(0, None, P04),
        _sc(10, P04, P05, "alice"),
        _sc(20, P05, P06, "bot"),
        _sc(50, P06, P07, "bot"),
    ]
    rows = build_timeline(changes, [], _m(60))
    assert rows == (
        Period(_m(0), P04, None, "human", "alice", timedelta(minutes=10)),
        Period(_m(10), P05, P04, "human", "alice", timedelta(minutes=10)),
        Period(_m(20), P06, P05, "coordinator", "bot", timedelta(minutes=30)),
        Period(_m(50), P07, P06, "bot", "bot", timedelta(minutes=10), current=True),
    )


def test_build_timeline_empty() -> None:
    assert build_timeline([], [], _m(60)) == ()


def test_build_timeline_close_stops_the_clock() -> None:
    closed = StateChange(_m(10), "closed", "bob")
    rows = build_timeline([_sc(0, None, P07), closed], [], _m(60))
    assert rows == (
        Period(_m(0), P07, None, "human", "alice", timedelta(minutes=10)),
        closed,
    )
    assert not any(p.current for p in _periods(rows))


def test_build_timeline_change_while_closed_has_no_duration() -> None:
    closed = StateChange(_m(10), "closed", "bob")
    rows = build_timeline(
        [_sc(0, None, P07), closed, _sc(11, P07, MERGED, "bob")], [], _m(60)
    )
    assert rows[-1] == Period(_m(11), MERGED, P07, "human", "bob", None)
    assert not any(p.current for p in _periods(rows))


def test_build_timeline_reopen_restarts_with_last_known_label() -> None:
    changes: list[StatusChange | StateChange] = [
        _sc(0, None, P07),
        StateChange(_m(10), "closed", "bob"),
        _sc(11, P07, P04, "bob"),
        StateChange(_m(20), "reopened", "carol"),
    ]
    rows = build_timeline(changes, [], _m(60))
    assert rows[2] == Period(_m(11), P04, P07, "human", "bob", None)
    assert rows[-1] == Period(
        _m(20),
        P04,
        P04,
        "human",
        "carol",
        timedelta(minutes=40),
        current=True,
        reopened=True,
    )


def test_build_timeline_one_sided_labeled_takes_role_from_running_label() -> None:
    rows = build_timeline(
        [_sc(0, None, P06, "bot"), _sc(10, None, P07, "bot")], [], _m(60)
    )
    assert rows == (
        Period(_m(0), P06, None, "human", "bot", timedelta(minutes=10)),
        Period(_m(10), P07, P06, "bot", "bot", timedelta(minutes=50), current=True),
    )


def test_build_timeline_one_sided_unlabeled_ends_the_running_period() -> None:
    rows = build_timeline([_sc(0, None, P07), _sc(10, P07, None, "bob")], [], _m(60))
    assert rows == (
        Period(_m(0), P07, None, "human", "alice", timedelta(minutes=10)),
        Period(_m(10), None, P07, "human", "bob", None),
    )
    assert not any(p.current for p in _periods(rows))


_BUSY_CHANGES: list[StatusChange | StateChange] = [
    _sc(0, None, P05),
    _sc(10, P05, P06, "bot"),
    _sc(40, P06, P07, "bot"),
]


@pytest.mark.parametrize(
    ("minutes", "attached"),
    [
        pytest.param(15, True, id="inside"),
        pytest.param(10, True, id="at-start"),
        pytest.param(
            10 - BUILD_START_TOLERANCE / timedelta(minutes=1) + 0.5,
            True,
            id="within-tolerance",
        ),
        pytest.param(
            10 - BUILD_START_TOLERANCE / timedelta(minutes=1) - 0.5,
            False,
            id="before-tolerance",
        ),
        pytest.param(40, False, id="at-end-exclusive"),
        pytest.param(45, False, id="after-end"),
    ],
)
def test_build_timeline_attaches_build_to_busy_period(
    minutes: float, attached: bool
) -> None:
    build = _build(7, minutes)
    rows = build_timeline(_BUSY_CHANGES, [build], _m(60))
    busy = next(p for p in _periods(rows) if p.label == P06)
    if attached:
        assert busy.builds == (build,)
        assert build not in rows
    else:
        assert busy.builds == ()
        assert build in rows


@pytest.mark.parametrize(
    ("step", "winner"),
    [
        pytest.param("implement", P06, id="busy-label-of-step-wins-over-earlier"),
        pytest.param("create-plan", P03, id="busy-label-of-step-wins-over-later"),
        pytest.param("fix-ci", P06, id="no-label-match-latest-start-wins"),
    ],
)
def test_build_timeline_overlapping_candidates(step: str, winner: str) -> None:
    changes: list[StatusChange | StateChange] = [
        _sc(0, None, P03, "bot"),
        _sc(10, P03, P04, "bot"),
        _sc(11, P04, P06, "bot"),
        _sc(30, P06, P07, "bot"),
    ]
    build = _build(3, 9.5, step)
    rows = build_timeline(changes, [build], _m(60))
    with_build = [p.label for p in _periods(rows) if p.builds]
    assert with_build == [winner]


def test_build_timeline_bot_build_is_newest_build_of_ended_busy_period() -> None:
    older, newer = _build(1, 12), _build(2, 25)
    rows = build_timeline(_BUSY_CHANGES, [newer, older], _m(60))
    busy = next(p for p in _periods(rows) if p.label == P06)
    after = next(p for p in _periods(rows) if p.label == P07)
    assert busy.builds == (older, newer)
    assert after.role == "bot"
    assert after.bot_build == newer
    assert all(p.bot_build is None for p in _periods(rows) if p is not after)


def test_build_timeline_rows_sorted_period_before_build_at_same_time() -> None:
    early, same = _build(1, -5, "create-plan"), _build(2, 0, "create-plan")
    rows = build_timeline([_sc(0, None, P04)], [same, early], _m(60))
    assert rows == (
        early,
        Period(_m(0), P04, None, "human", "alice", timedelta(minutes=60), current=True),
        same,
    )
