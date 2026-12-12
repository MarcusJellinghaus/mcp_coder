"""Tests for hub.core.engine: the interval policy."""

from __future__ import annotations

import time
from datetime import datetime, timedelta
from typing import Any

from mcp_coder.hub.core.cycles.base import Cycle
from mcp_coder.hub.core.engine import HubEngine
from mcp_coder.hub.core.model import Fact, HubSnapshot
from mcp_coder.hub.core.rate_budget import RATE_LIMIT, BudgetIntervalPolicy
from mcp_coder.hub.core.results import RefreshOutcome, SourceResult
from mcp_coder.hub.core.sources.base import FactSource
from mcp_coder.mcp_workspace_github import RateLimitStatus
from tests.hub.builders import NOW
from tests.hub.conftest import (
    EngineFactory,
    FakeClock,
    FakeSource,
    SnapshotRecorder,
    wait_for,
)

MINUTE = timedelta(minutes=1)


class FakePolicy:
    """Interval policy returning ``intervals[name]``, else the item's interval."""

    def __init__(self, **intervals: timedelta | None) -> None:
        self.intervals: dict[str, timedelta | None] = dict(intervals)

    def interval_for(
        self, item: FactSource | Cycle, snapshot: HubSnapshot
    ) -> timedelta | None:
        """Return the scripted interval."""
        del snapshot
        return self.intervals.get(item.name, item.interval)


def _start(
    factory: EngineFactory, policy: FakePolicy, *sources: FakeSource, **overrides: Any
) -> tuple[HubEngine, SnapshotRecorder, FakeClock]:
    recorder = SnapshotRecorder()
    clock = FakeClock()
    engine = factory(
        sources=list(sources),
        on_snapshot=recorder,
        clock=clock,
        interval_policy=policy,
        **overrides,
    )
    engine.start()
    return engine, recorder, clock


def _republish(engine: HubEngine) -> HubSnapshot:
    engine.set_view_mode(engine.snapshot.view_mode.id).result(5)
    return engine.snapshot


def test_changed_interval_applies_at_the_next_tick(
    engine_factory: EngineFactory,
) -> None:
    gh = FakeSource("gh", cost="github")
    policy = FakePolicy(gh=10 * MINUTE)
    engine, _, clock = _start(engine_factory, policy, gh)
    wait_for(lambda: gh.polls == 1)
    clock.advance(2 * MINUTE)
    engine.tick()
    time.sleep(0.1)
    assert gh.polls == 1
    assert _republish(engine).sources["gh"].next_due == NOW + 10 * MINUTE
    policy.intervals["gh"] = MINUTE
    engine.tick()
    wait_for(lambda: gh.polls == 2)


def test_local_source_ignores_the_policy(engine_factory: EngineFactory) -> None:
    local = FakeSource("local")
    policy = FakePolicy(local=None)
    _start(engine_factory, policy, local)
    wait_for(lambda: local.polls == 1)


def test_paused_by_policy_has_no_next_due_and_resumes_at_the_next_tick(
    engine_factory: EngineFactory,
) -> None:
    gh = FakeSource("gh", cost="github")
    policy = FakePolicy(gh=None)
    engine, _, clock = _start(engine_factory, policy, gh)
    clock.advance(timedelta(hours=1))
    engine.tick()
    time.sleep(0.1)
    assert gh.polls == 0
    assert _republish(engine).sources["gh"].next_due is None
    policy.intervals["gh"] = MINUTE
    engine.tick()
    wait_for(lambda: gh.polls == 1)


def test_follower_paused_by_policy_is_not_started_by_after(
    engine_factory: EngineFactory,
) -> None:
    lead = FakeSource("lead")
    follow = FakeSource("follow", cost="github", after=("lead",))
    policy = FakePolicy(follow=None)
    engine, _, _ = _start(engine_factory, policy, lead, follow)
    wait_for(lambda: lead.polls == 1)
    assert engine.refresh("lead").result(5) is RefreshOutcome.DONE
    time.sleep(0.1)
    assert follow.polls == 0


def test_refresh_runs_a_source_paused_by_policy(engine_factory: EngineFactory) -> None:
    gh = FakeSource("gh", cost="github")
    policy = FakePolicy(gh=None)
    engine, _, _ = _start(engine_factory, policy, gh)
    assert engine.refresh("gh").result(5) is RefreshOutcome.DONE
    assert gh.polls == 1
    gh.result = RuntimeError("boom")
    assert engine.refresh("gh").result(5) is RefreshOutcome.ERROR
    assert gh.polls == 2


def _budget_source(remaining: int, reset_at: datetime) -> FakeSource:
    """Local source reporting the same ``RATE_LIMIT`` record on every poll."""
    status = RateLimitStatus(5000, remaining, 5000 - remaining, reset_at, NOW)
    return FakeSource(
        "budget",
        result=SourceResult(global_facts={RATE_LIMIT: Fact({"core": status}, NOW)}),
    )


def test_budget_pause_skips_followers_allows_refresh_and_ends_after_reset(
    engine_factory: EngineFactory,
) -> None:
    budget = _budget_source(100, NOW + 10 * MINUTE)
    gh = FakeSource("gh", cost="github")
    lead = FakeSource("lead")
    follow = FakeSource("follow", cost="github", after=("lead",))
    clock = FakeClock()
    engine = engine_factory(
        sources=[budget, gh, lead, follow],
        clock=clock,
        interval_policy=BudgetIntervalPolicy(clock=clock),
    )
    engine.start()
    wait_for(lambda: RATE_LIMIT in engine.snapshot.global_facts and gh.polls == 1)
    clock.advance(2 * MINUTE)
    engine.tick()
    time.sleep(0.1)
    assert gh.polls == 1
    assert _republish(engine).sources["gh"].next_due is None
    base = follow.polls
    assert engine.refresh("lead").result(5) is RefreshOutcome.DONE
    time.sleep(0.1)
    assert follow.polls == base
    assert engine.refresh("gh").result(5) is RefreshOutcome.DONE
    assert gh.polls == 2
    clock.advance(9 * MINUTE)
    engine.tick()
    wait_for(lambda: gh.polls == 3)


def test_budget_stretches_github_and_keeps_local(
    engine_factory: EngineFactory,
) -> None:
    budget = _budget_source(1500, NOW + 10 * MINUTE)
    gh = FakeSource("gh", cost="github")
    clock = FakeClock()
    engine = engine_factory(
        sources=[budget, gh],
        clock=clock,
        interval_policy=BudgetIntervalPolicy(clock=clock),
    )
    engine.start()
    wait_for(lambda: RATE_LIMIT in engine.snapshot.global_facts and gh.polls == 1)
    engine.tick()
    snap = _republish(engine)
    assert snap.sources["gh"].next_due == NOW + 2 * MINUTE
    assert snap.sources["budget"].next_due == NOW + MINUTE
