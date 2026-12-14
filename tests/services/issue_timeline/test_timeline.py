"""Tests for services.issue_timeline.timeline: parsing, pairing, build_timeline."""

from __future__ import annotations

import dataclasses
import os
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from mcp_coder.jenkins_operations.models import BuildInfo
from mcp_coder.mcp_workspace_github import CommentData, EventData
from mcp_coder.services.issue_timeline.timeline import (
    BUILD_START_TOLERANCE,
    BuildEntry,
    CommentEntry,
    IssueTimeline,
    Period,
    PrEvent,
    PrEventKind,
    Role,
    StateChange,
    StatusChange,
    TimelineRow,
    build_timeline,
    changes_from_events,
    comment_entry,
    label_category,
    parse_event_time,
    row_sort_key,
)
from mcp_coder.workflow_utils.failure_handling import (
    FailureComment,
    build_failure_comment,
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


# --- comments ---------------------------------------------------------------

_FAILURE_MODULE = "mcp_coder.workflow_utils.failure_handling"
OTHER_HOST_BUILD_5 = "http://other:8080/job/Windows-Agents/job/Executor/5/"


def _failure_body(build_url: str) -> str:
    """Return a workflow failure comment naming ``build_url``."""
    with (
        patch(f"{_FAILURE_MODULE}._branch_head", return_value=("feat", "abc1234")),
        patch.dict(os.environ, {"BUILD_URL": build_url}, clear=True),
    ):
        return build_failure_comment(
            Path("/fake/project"),
            title="Implementation",
            kind="Failed",
            fields=[("Error", "boom")],
        )


def _comment_data(
    created_at: str | None, body: str = "text", author: str = "alice"
) -> CommentData:
    return {
        "id": 1,
        "body": body,
        "user": author,
        "created_at": created_at,
        "updated_at": created_at,
        "url": "https://github.com/o/r/issues/1#issuecomment-1",
        "author_association": "OWNER",
    }


def _comment(
    minutes: float | None,
    body: str = "text",
    trusted: bool = True,
    author: str = "alice",
) -> CommentEntry:
    created_at = None if minutes is None else _iso(_m(minutes))
    return comment_entry(_comment_data(created_at, body, author), trusted)


def test_comment_entry_trusted_workflow_body_is_parsed() -> None:
    entry = _comment(5, _failure_body(OTHER_HOST_BUILD_5))
    assert entry.failure == FailureComment(
        title="Implementation",
        kind="Failed",
        error="boom",
        reason=None,
        build_url=OTHER_HOST_BUILD_5,
    )
    assert entry.author == "alice"
    assert entry.trusted


def test_comment_entry_untrusted_look_alike_is_not_parsed() -> None:
    entry = _comment(5, _failure_body(OTHER_HOST_BUILD_5), trusted=False)
    assert entry.failure is None
    assert not entry.trusted


def test_comment_entry_without_created_at_has_no_time() -> None:
    assert comment_entry(_comment_data(None), True).at is None


def test_comment_entry_z_time_is_aware_utc() -> None:
    entry = comment_entry(_comment_data("2026-01-01T10:00:00Z"), True)
    assert entry.at == T0
    assert entry.at is not None and entry.at.tzinfo == UTC


@pytest.mark.parametrize(
    "build_minutes",
    [pytest.param(15, id="period-child"), pytest.param(45, id="top-level")],
)
def test_build_timeline_failure_comment_under_build_other_host(
    build_minutes: float,
) -> None:
    comment = _comment(46, _failure_body(OTHER_HOST_BUILD_5))
    build = _build(5, build_minutes)
    rows = build_timeline(_BUSY_CHANGES, [build], _m(60), comments=[comment])
    placed = [
        entry
        for row in rows
        for entry in (row.builds if isinstance(row, Period) else (row,))
        if isinstance(entry, BuildEntry)
    ]
    assert placed == [BuildEntry(build.build, build.step, (comment,))]
    assert comment not in rows
    assert all(p.comments == () for p in _periods(rows))


def test_build_timeline_build_match_wins_over_time() -> None:
    comment = _comment(45, _failure_body(OTHER_HOST_BUILD_5))
    rows = build_timeline(_BUSY_CHANGES, [_build(5, 15)], _m(60), comments=[comment])
    busy = next(p for p in _periods(rows) if p.label == P06)
    after = next(p for p in _periods(rows) if p.label == P07)
    assert busy.builds[0].comments == (comment,)
    assert after.comments == ()


@pytest.mark.parametrize(
    ("body", "trusted"),
    [
        pytest.param(_failure_body(OTHER_HOST_BUILD_5), False, id="untrusted"),
        pytest.param(
            _failure_body("https://jenkins/job/Windows-Agents/job/Executor/lastBuild/"),
            True,
            id="no-build-number",
        ),
        pytest.param(
            _failure_body("https://jenkins/job/Windows-Agents/job/Executor/99/"),
            True,
            id="build-not-loaded",
        ),
        pytest.param(
            _failure_body("https://jenkins/job/Windows-Agents/job/Other/5/"),
            True,
            id="same-number-other-job",
        ),
        pytest.param(
            _failure_body("https://jenkins/job/Windows-Agents/job/Executor/"),
            True,
            id="job-url",
        ),
    ],
)
def test_build_timeline_unmatched_failure_comment_placed_by_time(
    body: str, trusted: bool
) -> None:
    comment = _comment(45, body, trusted=trusted)
    rows = build_timeline(_BUSY_CHANGES, [_build(5, 15)], _m(60), comments=[comment])
    busy = next(p for p in _periods(rows) if p.label == P06)
    after = next(p for p in _periods(rows) if p.label == P07)
    assert busy.builds[0].comments == ()
    assert after.comments == (comment,)


def test_build_timeline_comment_inside_finished_period() -> None:
    comment = _comment(5)
    rows = build_timeline(_BUSY_CHANGES, [], _m(60), comments=[comment])
    pickup = next(p for p in _periods(rows) if p.label == P05)
    assert pickup.comments == (comment,)
    assert comment not in rows


def test_build_timeline_comment_at_period_end_goes_to_next_period() -> None:
    comment = _comment(10)
    rows = build_timeline(_BUSY_CHANGES, [], _m(60), comments=[comment])
    busy = next(p for p in _periods(rows) if p.label == P06)
    assert busy.comments == (comment,)


def test_build_timeline_comment_after_now_is_top_level() -> None:
    comment = _comment(70)
    rows = build_timeline(_BUSY_CHANGES, [], _m(60), comments=[comment])
    assert rows[-1] == comment
    assert all(p.comments == () for p in _periods(rows))


def test_build_timeline_period_comments_keep_input_order() -> None:
    later, earlier = _comment(8, "later"), _comment(2, "earlier")
    rows = build_timeline(_BUSY_CHANGES, [], _m(60), comments=[later, earlier])
    pickup = next(p for p in _periods(rows) if p.label == P05)
    assert pickup.comments == (later, earlier)


def test_build_timeline_comment_before_first_change_is_top_level() -> None:
    comment = _comment(-5)
    rows = build_timeline(_BUSY_CHANGES, [], _m(60), comments=[comment])
    assert rows[0] == comment


def test_build_timeline_comment_while_closed_is_top_level() -> None:
    closed = StateChange(_m(10), "closed", "bob")
    inside, after = _comment(5), _comment(20)
    rows = build_timeline(
        [_sc(0, None, P07), closed], [], _m(60), comments=[inside, after]
    )
    assert rows == (
        Period(
            _m(0),
            P07,
            None,
            "human",
            "alice",
            timedelta(minutes=10),
            comments=(inside,),
        ),
        closed,
        after,
    )


def test_build_timeline_comment_during_one_sided_removal_is_top_level() -> None:
    comment = _comment(20)
    rows = build_timeline(
        [_sc(0, None, P07), _sc(10, P07, None, "bob")], [], _m(60), comments=[comment]
    )
    assert rows[-1] == comment
    assert all(p.comments == () for p in _periods(rows))


def test_build_timeline_comment_without_time_is_last() -> None:
    untimed, timed = _comment(None, "untimed"), _comment(-5, "timed")
    rows = build_timeline(_BUSY_CHANGES, [], _m(60), comments=[untimed, timed])
    assert rows[0] == timed
    assert rows[-1] == untimed


def test_row_sort_key_period_then_build_then_comment_at_equal_time() -> None:
    period = Period(_m(0), P04, None, "human", "alice", timedelta(minutes=5))
    build = _build(1, 0)
    comment = _comment(0)
    untimed = _comment(None)
    rows: list[TimelineRow] = [untimed, comment, build, period]
    assert sorted(rows, key=row_sort_key) == [period, build, comment, untimed]


def test_row_sort_key_pr_between_period_and_build() -> None:
    period = Period(_m(0), P04, None, "human", "alice", timedelta(minutes=5))
    pr = _pr(0)
    build = _build(1, 0)
    comment = _comment(0)
    rows: list[TimelineRow] = [comment, build, pr, period]
    assert sorted(rows, key=row_sort_key) == [period, pr, build, comment]


# --- build_timeline: PR rows ------------------------------------------------


def _pr(minutes: float, kind: PrEventKind = "opened") -> PrEvent:
    return PrEvent(_m(minutes), kind, "#12", "alice", "https://github.com/o/r/pull/12")


_PR_CHANGES: list[StatusChange | StateChange] = [
    _sc(0, None, P04),
    _sc(10, P04, P05),
    _sc(20, P05, P06),
    _sc(50, P06, P07),
]


@pytest.mark.parametrize(
    ("minutes", "role"),
    [
        pytest.param(30, "bot", id="inside-bot-busy"),
        pytest.param(50, "bot", id="end-of-bot-busy-shared-boundary"),
        pytest.param(55, "human", id="human-period"),
        pytest.param(5, "human", id="before-bot-busy"),
    ],
)
def test_build_timeline_pr_role(minutes: float, role: Role) -> None:
    rows = build_timeline(_PR_CHANGES, [], _m(60), prs=[_pr(minutes)])
    pr_rows = [row for row in rows if isinstance(row, PrEvent)]
    assert pr_rows == [replace(_pr(minutes), role=role)]


def test_build_timeline_pr_in_running_bot_busy_period_is_bot() -> None:
    rows = build_timeline([_sc(0, None, P06)], [], _m(60), prs=[_pr(30)])
    assert [row.role for row in rows if isinstance(row, PrEvent)] == ["bot"]


def test_build_timeline_pr_sorts_after_period_and_close_before_build() -> None:
    closed = StateChange(_m(10), "closed", "bob")
    build = _build(5, 10, "create-plan")
    pr = _pr(10, "merged")
    rows = build_timeline(
        [_sc(0, None, P07), _sc(10, P07, P04), closed], [build], _m(60), prs=[pr]
    )
    assert [type(row) for row in rows[1:]] == [
        Period,
        StateChange,
        PrEvent,
        BuildEntry,
    ]
    assert rows[-2] == pr
    assert rows[-1] == build


def test_build_timeline_pr_rows_stay_top_level_and_role_is_recomputed() -> None:
    pr = replace(_pr(5), role="bot")
    build = _build(7, 30)
    rows = build_timeline(_PR_CHANGES, [build], _m(60), prs=[pr])
    assert replace(pr, role="human") in rows
    assert all(
        not isinstance(entry, PrEvent) for p in _periods(rows) for entry in p.builds
    )
    busy = next(p for p in _periods(rows) if p.label == P06)
    assert busy.builds == (build,)


def test_build_timeline_without_prs_is_unchanged() -> None:
    assert build_timeline(_PR_CHANGES, [], _m(60)) == build_timeline(
        _PR_CHANGES, [], _m(60), prs=()
    )


# --- IssueTimeline ----------------------------------------------------------


def test_issue_timeline_github_not_found_defaults_to_false() -> None:
    timeline = IssueTimeline((), T0, None, None, None)

    assert timeline.github_not_found is False


@pytest.mark.parametrize(
    ("github_error", "jenkins_error", "comments_error"),
    [
        pytest.param(None, None, None, id="none-failed"),
        pytest.param("github down", None, None, id="github-failed"),
        pytest.param(None, "jenkins down", None, id="jenkins-failed"),
        pytest.param(None, None, "comments down", id="comments-failed"),
        pytest.param(
            "github down", "jenkins down", "comments down", id="all-failed"
        ),
    ],
)
def test_issue_timeline_part_errors(
    github_error: str | None, jenkins_error: str | None, comments_error: str | None
) -> None:
    timeline = IssueTimeline(
        (), T0, github_error, jenkins_error, None, comments_error
    )

    assert timeline.part_errors() == {
        "github": github_error,
        "jenkins": jenkins_error,
        "comments": comments_error,
        "pr": None,
    }


def test_issue_timeline_part_errors_covers_every_error_field() -> None:
    error_fields = [
        field.name
        for field in dataclasses.fields(IssueTimeline)
        if field.name.endswith("_error")
    ]
    values: dict[str, Any] = {name: f"{name} failed" for name in error_fields}
    timeline = dataclasses.replace(IssueTimeline((), T0, None, None, None), **values)

    errors = timeline.part_errors()

    assert sorted(errors) == sorted(
        name.removesuffix("_error") for name in error_fields
    )
    assert {f"{key}_error": value for key, value in errors.items()} == values
