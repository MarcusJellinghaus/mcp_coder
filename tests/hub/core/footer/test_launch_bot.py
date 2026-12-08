"""Tests for hub.core.footer.launch_bot: the last bot cycle segment."""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from mcp_coder.hub.core.cycles.launch_bot import BOT_SUMMARY, CYCLE_NAME
from mcp_coder.hub.core.footer.launch_bot import (
    LAUNCH_BOT_SEGMENT,
    render_launch_bot,
)
from mcp_coder.hub.core.model import (
    Attention,
    CycleState,
    Fact,
    FooterItem,
    HubSnapshot,
)
from tests.hub.conftest import NOW, make_snapshot

LAST_RUN = NOW - timedelta(minutes=2)


def _hhmm(when: datetime) -> str:
    return f"{when.astimezone():%H:%M}"


def _snapshot(state: CycleState | None, summary: str | None = None) -> HubSnapshot:
    cycles = {} if state is None else {CYCLE_NAME: state}
    facts = {} if summary is None else {BOT_SUMMARY: Fact(summary, None)}
    return make_snapshot(cycles=cycles, global_facts=facts)


def test_segment_id_and_order() -> None:
    assert LAUNCH_BOT_SEGMENT.id == "launch_bot"
    assert LAUNCH_BOT_SEGMENT.order == 40
    assert LAUNCH_BOT_SEGMENT.zone == "centre"
    assert LAUNCH_BOT_SEGMENT.render is render_launch_bot


def test_no_cycle_state_is_hidden() -> None:
    assert render_launch_bot(_snapshot(None, "2 started")) is None


def test_never_ran_is_hidden() -> None:
    assert render_launch_bot(_snapshot(CycleState(), "2 started")) is None


@pytest.mark.parametrize(
    "summary",
    ["2 started", "lock held by coordinator", "lock held by unknown holder"],
)
def test_summary_shown_as_is(summary: str) -> None:
    item = render_launch_bot(_snapshot(CycleState(last_run=LAST_RUN), summary))
    assert item == FooterItem(f"Bot {_hhmm(LAST_RUN)} · {summary}")


@pytest.mark.parametrize("summary", [None, ""], ids=["no-fact", "empty"])
def test_missing_summary_says_ran(summary: str | None) -> None:
    item = render_launch_bot(_snapshot(CycleState(last_run=LAST_RUN), summary))
    assert item == FooterItem(f"Bot {_hhmm(LAST_RUN)} · ran")


def test_last_error_wins_over_summary() -> None:
    state = CycleState(last_run=LAST_RUN, last_error="RuntimeError: boom")
    item = render_launch_bot(_snapshot(state, "2 started"))
    assert item == FooterItem(
        f"Bot {_hhmm(LAST_RUN)} · error", "RuntimeError: boom", Attention.YELLOW
    )
