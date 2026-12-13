"""Tests for hub.core.engine: a source's optional ``wake_at()``."""

from __future__ import annotations

import time
from datetime import datetime, timedelta

from mcp_coder.hub.core.cycles.base import Cycle
from mcp_coder.hub.core.engine import HubEngine
from mcp_coder.hub.core.model import HubSnapshot
from mcp_coder.hub.core.scheduler import DEBOUNCE
from mcp_coder.hub.core.sources.base import FactSource
from tests.hub.fakes import EngineFactory, FakeClock, FakeSource, wait_for

MINUTE = timedelta(minutes=1)
SECOND = timedelta(seconds=1)


class WakingSource(FakeSource):
    """Fake ``github`` source whose ``wake_at()`` returns ``wake``."""

    def __init__(self) -> None:
        super().__init__("gh", cost="github", interval=MINUTE)
        self.wake: datetime | None = None

    def wake_at(self) -> datetime | None:
        """Return the scripted wake time."""
        return self.wake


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
    factory: EngineFactory, policy: FakePolicy, source: FakeSource
) -> tuple[HubEngine, FakeClock]:
    clock = FakeClock()
    engine = factory(sources=[source], clock=clock, interval_policy=policy)
    engine.start()
    wait_for(lambda: _first_run_done(engine, source.name))
    return engine, clock


def _first_run_done(engine: HubEngine, name: str) -> bool:
    """Return whether the source's first run ended and was published."""
    state = engine.snapshot.sources.get(name)
    return state is not None and state.last_ok is not None and not state.running


def _tick_and_settle(engine: HubEngine) -> None:
    engine.tick()
    time.sleep(0.1)


def test_reached_wake_after_the_debounce_runs_before_the_interval(
    engine_factory: EngineFactory,
) -> None:
    gh = WakingSource()
    engine, clock = _start(engine_factory, FakePolicy(), gh)
    gh.wake = clock.advance(DEBOUNCE + 5 * SECOND)
    engine.tick()
    wait_for(lambda: gh.polls == 2)


def test_future_wake_is_not_due(engine_factory: EngineFactory) -> None:
    gh = WakingSource()
    engine, clock = _start(engine_factory, FakePolicy(), gh)
    gh.wake = clock.advance(DEBOUNCE + 5 * SECOND) + 10 * SECOND
    _tick_and_settle(engine)
    assert gh.polls == 1


def test_wake_within_the_debounce_waits_for_it(
    engine_factory: EngineFactory,
) -> None:
    gh = WakingSource()
    engine, clock = _start(engine_factory, FakePolicy(), gh)
    gh.wake = clock.advance(DEBOUNCE - 5 * SECOND)
    _tick_and_settle(engine)
    assert gh.polls == 1
    clock.advance(5 * SECOND)
    engine.tick()
    wait_for(lambda: gh.polls == 2)


def test_stretched_interval_ignores_the_wake(engine_factory: EngineFactory) -> None:
    gh = WakingSource()
    engine, clock = _start(engine_factory, FakePolicy(gh=2 * MINUTE), gh)
    gh.wake = clock.advance(DEBOUNCE + 5 * SECOND)
    _tick_and_settle(engine)
    assert gh.polls == 1


def test_paused_by_policy_ignores_the_wake(engine_factory: EngineFactory) -> None:
    gh = WakingSource()
    policy = FakePolicy()
    engine, clock = _start(engine_factory, policy, gh)
    policy.intervals["gh"] = None
    gh.wake = clock.advance(DEBOUNCE + 5 * SECOND)
    _tick_and_settle(engine)
    assert gh.polls == 1


def test_source_without_wake_at_waits_for_its_interval(
    engine_factory: EngineFactory,
) -> None:
    gh = FakeSource("gh", cost="github", interval=MINUTE)
    engine, clock = _start(engine_factory, FakePolicy(), gh)
    clock.advance(DEBOUNCE + 5 * SECOND)
    _tick_and_settle(engine)
    assert gh.polls == 1
    clock.advance(MINUTE)
    engine.tick()
    wait_for(lambda: gh.polls == 2)
