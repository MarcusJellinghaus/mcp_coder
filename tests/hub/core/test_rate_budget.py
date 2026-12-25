"""Tests for hub.core.rate_budget: the ``RATE_LIMIT`` fact and the interval policy."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timedelta

import pytest

from mcp_coder.hub.core.model import Fact, HubSnapshot
from mcp_coder.hub.core.rate_budget import (
    RATE_LIMIT,
    BudgetIntervalPolicy,
    snapshot_status,
)
from mcp_coder.hub.core.scheduler import current_intervals
from mcp_coder.mcp_workspace_github import RateLimitStatus
from tests.hub.builders import NOW, make_snapshot
from tests.hub.fakes import FakeClock, FakeCycle, FakeSource

RESET = NOW + timedelta(minutes=10)


def _status(
    remaining: int,
    limit: int = 5000,
    reset_at: datetime = RESET,
    observed_at: datetime = NOW,
) -> RateLimitStatus:
    return RateLimitStatus(limit, remaining, limit - remaining, reset_at, observed_at)


def _snapshot(status: Mapping[str, RateLimitStatus] | None) -> HubSnapshot:
    if status is None:
        return make_snapshot()
    return make_snapshot(global_facts={RATE_LIMIT: Fact(status, NOW)})


def test_snapshot_status_reads_fact() -> None:
    status = {"core": _status(1500)}

    assert snapshot_status(_snapshot(status)) == status
    assert snapshot_status(_snapshot(None)) is None


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        ({"core": _status(1500)}, timedelta(minutes=6)),
        ({"core": _status(500)}, timedelta(minutes=12)),
        ({"core": _status(100)}, None),
        (None, timedelta(minutes=3)),
    ],
    ids=["30pct", "10pct", "2pct", "no-fact"],
)
def test_policy_stretches_source(
    status: Mapping[str, RateLimitStatus] | None, expected: timedelta | None
) -> None:
    policy = BudgetIntervalPolicy(clock=FakeClock())
    source = FakeSource(cost="github", interval=timedelta(minutes=3))

    assert policy.interval_for(source, _snapshot(status)) == expected


def test_policy_stretches_cycle() -> None:
    policy = BudgetIntervalPolicy(clock=FakeClock())
    cycle = FakeCycle()
    cycle.cost = "github"

    interval = policy.interval_for(cycle, _snapshot({"core": _status(1500)}))

    assert interval == 2 * cycle.interval


def test_policy_pause_ends_after_reset() -> None:
    clock = FakeClock()
    policy = BudgetIntervalPolicy(clock=clock)
    source = FakeSource(cost="github", interval=timedelta(minutes=3))
    snapshot = _snapshot({"core": _status(100)})

    assert policy.interval_for(source, snapshot) is None
    clock.advance(timedelta(minutes=11))
    assert policy.interval_for(source, snapshot) == timedelta(minutes=3)


def test_current_intervals_pauses_only_github_items() -> None:
    local = FakeSource("local", interval=timedelta(seconds=15))
    github = FakeSource("gh", cost="github", interval=timedelta(minutes=3))
    policy = BudgetIntervalPolicy(clock=FakeClock())

    intervals = current_intervals(
        [local, github], policy, _snapshot({"core": _status(100)})
    )

    assert intervals == {"local": timedelta(seconds=15), "gh": None}
