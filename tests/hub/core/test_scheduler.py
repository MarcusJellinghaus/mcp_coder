"""Tests for hub.core.scheduler: ``due`` and ``next_due``."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

import pytest

from mcp_coder.hub.core.model import Cost
from mcp_coder.hub.core.scheduler import (
    DEBOUNCE,
    ItemState,
    current_intervals,
    due,
    next_due,
    wake_time,
)
from tests.hub.builders import NOW, make_snapshot

MINUTE = timedelta(minutes=1)
HOUR = timedelta(hours=1)
SECOND = timedelta(seconds=1)


@pytest.mark.parametrize(
    ("state", "interval", "expected"),
    [
        (ItemState(), MINUTE, True),
        (ItemState(last_started=NOW - timedelta(seconds=30)), MINUTE, False),
        (ItemState(last_started=NOW - MINUTE), MINUTE, True),
        (ItemState(running=True), MINUTE, False),
        (ItemState(running=True, last_started=NOW - 2 * MINUTE), MINUTE, False),
        (ItemState(), None, False),
        (ItemState(last_started=NOW - 2 * MINUTE), None, False),
    ],
    ids=[
        "never-started",
        "interval-not-elapsed",
        "interval-elapsed",
        "running",
        "running-overdue",
        "no-interval",
        "no-interval-overdue",
    ],
)
def test_due_table(
    state: ItemState, interval: timedelta | None, expected: bool
) -> None:
    assert due({"src": state}, {"src": interval}, NOW) == (["src"] if expected else [])


@pytest.mark.parametrize(
    ("state", "interval", "min_gap", "expected"),
    [
        (
            ItemState(last_started=NOW - MINUTE, requested_at=NOW - SECOND),
            HOUR,
            None,
            False,
        ),
        (
            ItemState(last_started=NOW - MINUTE, requested_at=NOW - DEBOUNCE),
            HOUR,
            None,
            True,
        ),
        (
            ItemState(requested_at=NOW - DEBOUNCE, last_timer_run=NOW - MINUTE),
            HOUR,
            None,
            True,
        ),
        (
            ItemState(
                last_started=NOW - SECOND,
                last_timer_run=NOW - MINUTE,
                requested_at=NOW - MINUTE,
            ),
            HOUR,
            None,
            False,
        ),
        (
            ItemState(
                last_started=NOW - DEBOUNCE,
                last_timer_run=NOW - MINUTE,
                requested_at=NOW - MINUTE,
            ),
            HOUR,
            None,
            True,
        ),
        (
            ItemState(
                last_started=NOW - 30 * SECOND,
                last_timer_run=NOW - MINUTE,
                requested_at=NOW - MINUTE,
            ),
            HOUR,
            MINUTE,
            False,
        ),
        (
            ItemState(
                last_started=NOW - MINUTE,
                last_timer_run=NOW - 2 * MINUTE,
                requested_at=NOW - MINUTE,
            ),
            HOUR,
            MINUTE,
            True,
        ),
        (
            ItemState(last_started=NOW - MINUTE, requested_at=NOW - MINUTE),
            None,
            None,
            False,
        ),
        (
            ItemState(
                running=True, last_started=NOW - MINUTE, requested_at=NOW - MINUTE
            ),
            HOUR,
            None,
            False,
        ),
    ],
    ids=[
        "request-younger-than-debounce",
        "request-older-than-debounce",
        "request-without-last-started",
        "request-within-default-gap",
        "request-after-default-gap",
        "request-within-min-gap-override",
        "request-after-min-gap-override",
        "request-with-no-interval",
        "request-while-running",
    ],
)
def test_due_request_table(
    state: ItemState,
    interval: timedelta | None,
    min_gap: timedelta | None,
    expected: bool,
) -> None:
    min_gaps = None if min_gap is None else {"cyc": min_gap}
    names = due({"cyc": state}, {"cyc": interval}, NOW, min_gaps=min_gaps)
    assert names == (["cyc"] if expected else [])


def test_paused_github_item_with_a_request_is_not_due() -> None:
    state = ItemState(last_started=NOW - MINUTE, requested_at=NOW - MINUTE)
    github = frozenset({"cyc"})
    assert not due({"cyc": state}, {"cyc": HOUR}, NOW, paused=True, github=github)
    assert due({"cyc": state}, {"cyc": HOUR}, NOW, paused=False, github=github) == [
        "cyc"
    ]


@pytest.mark.parametrize(
    ("last_started", "wake", "min_gap", "expected"),
    [
        (NOW - MINUTE, NOW, None, True),
        (NOW - MINUTE, NOW - HOUR, None, True),
        (NOW - SECOND, NOW, None, False),
        (NOW - MINUTE, NOW, 2 * MINUTE, False),
        (NOW - 2 * MINUTE, NOW, 2 * MINUTE, True),
        (None, NOW, None, True),
        (NOW - MINUTE, NOW + SECOND, None, False),
        (NOW - MINUTE, None, None, False),
    ],
    ids=[
        "wake-now",
        "wake-past",
        "wake-within-default-gap",
        "wake-within-min-gap-override",
        "wake-after-min-gap-override",
        "wake-without-last-started",
        "wake-future",
        "wake-none",
    ],
)
def test_due_wake_table(
    last_started: Any, wake: Any, min_gap: timedelta | None, expected: bool
) -> None:
    state = ItemState(last_started=last_started, last_timer_run=last_started)
    min_gaps = None if min_gap is None else {"cyc": min_gap}
    names = due(
        {"cyc": state}, {"cyc": HOUR}, NOW, min_gaps=min_gaps, wakes={"cyc": wake}
    )
    assert names == (["cyc"] if expected else [])


def test_wake_is_not_debounced() -> None:
    state = ItemState(last_started=NOW - DEBOUNCE, last_timer_run=NOW - DEBOUNCE)
    assert due({"cyc": state}, {"cyc": HOUR}, NOW, wakes={"cyc": NOW}) == ["cyc"]


def test_wake_held_while_paused_or_running() -> None:
    state = ItemState(last_started=NOW - MINUTE, last_timer_run=NOW - MINUTE)
    github = frozenset({"cyc"})
    wakes = {"cyc": NOW}
    assert not due(
        {"cyc": state}, {"cyc": HOUR}, NOW, paused=True, github=github, wakes=wakes
    )
    running = ItemState(running=True, last_started=NOW - MINUTE)
    assert not due({"cyc": running}, {"cyc": HOUR}, NOW, wakes=wakes)
    assert not due({"cyc": state}, {"cyc": None}, NOW, wakes=wakes)


def test_next_due_counts_from_the_last_timer_run() -> None:
    state = ItemState(last_started=NOW - SECOND, last_timer_run=NOW - HOUR)
    assert next_due(state, 2 * HOUR, NOW) == NOW + HOUR
    assert due({"cyc": state}, {"cyc": HOUR}, NOW) == ["cyc"]


def test_item_without_interval_entry_is_not_due() -> None:
    assert not due({"src": ItemState()}, {}, NOW)


def test_due_keeps_states_order() -> None:
    states = {"b": ItemState(), "a": ItemState()}
    assert due(states, {"a": MINUTE, "b": MINUTE}, NOW) == ["b", "a"]


def test_paused_github_items_are_never_due() -> None:
    states = {"gh": ItemState(), "local": ItemState()}
    intervals = {"gh": MINUTE, "local": MINUTE}
    github = frozenset({"gh"})
    assert due(states, intervals, NOW, paused=True, github=github) == ["local"]
    assert due(states, intervals, NOW, paused=False, github=github) == ["gh", "local"]


class _Item:
    def __init__(self, name: str, cost: Cost) -> None:
        self.name = name
        self.cost: Cost = cost
        self.interval = MINUTE


class _Policy:
    def interval_for(self, item: Any, snapshot: Any) -> timedelta | None:
        del snapshot
        return None if item.name == "gh_off" else 5 * item.interval


def test_current_intervals_apply_the_policy_to_github_items_only() -> None:
    items: list[Any] = [
        _Item("gh", "github"),
        _Item("gh_off", "github"),
        _Item("local", "local"),
    ]
    assert current_intervals(items, _Policy(), make_snapshot()) == {
        "gh": 5 * MINUTE,
        "gh_off": None,
        "local": MINUTE,
    }


def test_next_due() -> None:
    assert next_due(ItemState(), MINUTE, NOW) == NOW
    assert next_due(ItemState(last_started=NOW), MINUTE, NOW) == NOW + MINUTE
    assert next_due(ItemState(last_started=NOW), None, NOW) is None


class _Waking:
    """Item with a scripted ``wake_at()``."""

    def __init__(self, wake: datetime | None) -> None:
        self._wake = wake

    def wake_at(self) -> datetime | None:
        """Return the scripted wake time."""
        return self._wake


def test_wake_time_returns_the_wake_at_value() -> None:
    assert wake_time(_Waking(NOW + MINUTE)) == NOW + MINUTE
    assert wake_time(_Waking(None)) is None


def test_wake_time_is_none_without_wake_at() -> None:
    assert wake_time(object()) is None
