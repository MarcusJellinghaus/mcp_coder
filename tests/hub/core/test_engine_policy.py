"""Tests for hub.core.engine: the interval policy."""

from __future__ import annotations

import time
from datetime import timedelta
from typing import Any

from mcp_coder.hub.core.cycles.base import Cycle
from mcp_coder.hub.core.engine import HubEngine
from mcp_coder.hub.core.model import HubSnapshot
from mcp_coder.hub.core.results import RefreshOutcome
from mcp_coder.hub.core.sources.base import FactSource
from tests.hub.conftest import (
    NOW,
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
