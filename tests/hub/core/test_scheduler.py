"""Tests for hub.core.scheduler: ``due`` and ``next_due``."""

from __future__ import annotations

from datetime import timedelta

import pytest

from mcp_coder.hub.core.scheduler import ItemState, due, next_due
from tests.hub.conftest import NOW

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


def test_next_due() -> None:
    assert next_due(ItemState(), MINUTE, NOW) == NOW
    assert next_due(ItemState(last_started=NOW), MINUTE, NOW) == NOW + MINUTE
    assert next_due(ItemState(last_started=NOW), None, NOW) is None
