"""Tests for hub.core.scheduler: ``due`` and ``next_due``."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest

from mcp_coder.hub.core.model import Cost
from mcp_coder.hub.core.scheduler import ItemState, current_intervals, due, next_due
from tests.hub.conftest import NOW, make_snapshot

MINUTE = timedelta(minutes=1)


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
