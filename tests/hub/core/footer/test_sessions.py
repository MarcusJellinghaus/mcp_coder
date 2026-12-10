"""Tests for hub.core.footer.sessions: the interactive session count segment."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from mcp_coder.hub.core import footer
from mcp_coder.hub.core.cycles.interactive_launch import (
    CYCLE_NAME,
    LAUNCH_CAPACITY,
    LaunchCapacity,
)
from mcp_coder.hub.core.footer.sessions import SESSIONS_SEGMENT, render_sessions
from mcp_coder.hub.core.model import Attention, CycleState, Fact, FooterItem
from tests.hub.conftest import NOW, make_snapshot

LAST_RUN = NOW - timedelta(minutes=2)
RESUME = NOW + timedelta(minutes=20)


def _hhmm(when: datetime) -> str:
    return f"{when.astimezone():%H:%M}"


def _render(
    capacity: LaunchCapacity | None = None,
    state: CycleState | None = None,
    **overrides: Any,
) -> FooterItem | None:
    global_facts = {} if capacity is None else {LAUNCH_CAPACITY: Fact(capacity, NOW)}
    cycles = {} if state is None else {CYCLE_NAME: state}
    return render_sessions(
        make_snapshot(global_facts=global_facts, cycles=cycles, **overrides)
    )


def test_segment_id_and_order() -> None:
    assert SESSIONS_SEGMENT.id == "sessions"
    assert SESSIONS_SEGMENT.order == 35
    assert SESSIONS_SEGMENT.zone == "centre"
    assert SESSIONS_SEGMENT.render is render_sessions


def test_no_fact_and_no_run_is_hidden() -> None:
    assert _render() is None
    assert _render(state=CycleState()) is None


def test_capacity_and_last_run_ok() -> None:
    item = _render(LaunchCapacity(2, 3), CycleState(last_run=LAST_RUN))
    assert item == FooterItem(
        "sessions 2 / 3", f"Last cycle run: {_hhmm(LAST_RUN)} — ok", Attention.NONE
    )


def test_fact_without_run_says_never() -> None:
    item = _render(LaunchCapacity(0, 3))
    assert item == FooterItem("sessions 0 / 3", "Last cycle run: never", Attention.NONE)


def test_pause_replaces_the_count() -> None:
    item = _render(
        LaunchCapacity(2, 3), CycleState(last_run=LAST_RUN), paused_until=RESUME
    )
    assert item is not None
    assert item.text == f"sessions paused until {_hhmm(RESUME)}"
    assert "2 / 3" not in item.text
    assert item.attention is Attention.YELLOW


def test_last_run_error_in_tooltip() -> None:
    item = _render(
        LaunchCapacity(1, 3), CycleState(last_run=LAST_RUN, last_error="boom")
    )
    assert item is not None
    assert item.tooltip == f"Last cycle run: {_hhmm(LAST_RUN)} — boom"


def test_rate_limited_run_without_error() -> None:
    item = _render(
        LaunchCapacity(1, 3),
        CycleState(last_run=LAST_RUN, rate_limited=True),
        paused_until=RESUME,
    )
    assert item is not None
    assert item.tooltip == f"Last cycle run: {_hhmm(LAST_RUN)} — rate-limited"
    assert "ok" not in item.tooltip


def test_pause_of_another_source_keeps_a_good_run_ok() -> None:
    item = _render(
        LaunchCapacity(1, 3), CycleState(last_run=LAST_RUN), paused_until=RESUME
    )
    assert item is not None
    assert item.tooltip == f"Last cycle run: {_hhmm(LAST_RUN)} — ok"


def test_running_cycle_is_marked() -> None:
    item = _render(LaunchCapacity(1, 3), CycleState(running=True, last_run=LAST_RUN))
    assert item is not None
    assert item.tooltip == f"Last cycle run: {_hhmm(LAST_RUN)} — ok (running)"


def test_run_without_fact_shows_dash() -> None:
    item = _render(state=CycleState(last_run=LAST_RUN, last_error="boom"))
    assert item == FooterItem(
        "sessions –", f"Last cycle run: {_hhmm(LAST_RUN)} — boom", Attention.NONE
    )


def test_fact_without_value_shows_dash() -> None:
    snapshot = make_snapshot(
        global_facts={LAUNCH_CAPACITY: Fact(None, NOW, error="bad")},
        cycles={CYCLE_NAME: CycleState(last_run=LAST_RUN)},
    )
    item = render_sessions(snapshot)
    assert item is not None
    assert item.text == "sessions –"


def test_empty_interactive_set_says_no_repo_enabled() -> None:
    item = _render(
        LaunchCapacity(1, 3),
        CycleState(last_run=LAST_RUN),
        launch_repos={"interactive": ()},
    )
    assert item == FooterItem(
        "sessions · no repo enabled",
        "Launch interactive is on, but no shown repo is enabled for it:"
        " tick repos in Settings → Repos….",
        Attention.YELLOW,
    )


def test_empty_bot_set_keeps_the_session_count() -> None:
    item = _render(
        LaunchCapacity(1, 3), CycleState(last_run=LAST_RUN), launch_repos={"bot": ()}
    )
    assert item is not None
    assert item.text == "sessions 1 / 3"


def test_sessions_segment_order_is_unique_and_registered() -> None:
    assert SESSIONS_SEGMENT in footer.SEGMENTS
    others = [s.order for s in footer.SEGMENTS if s is not SESSIONS_SEGMENT]
    assert SESSIONS_SEGMENT.order not in others
