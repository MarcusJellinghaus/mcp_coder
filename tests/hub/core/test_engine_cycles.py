"""Tests for hub.core.engine_cycles and the cycles the engine runs."""

from __future__ import annotations

import threading
from datetime import datetime, timedelta
from typing import Any

from mcp_coder.hub.core.cycles.base import (
    Cycle,
    CycleContext,
)
from mcp_coder.hub.core.engine import HubEngine
from mcp_coder.hub.core.engine_cycles import CycleRunner, MakeContext
from mcp_coder.hub.core.model import HubSnapshot, RepoName
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.results import CycleResult
from mcp_coder.hub.core.scheduler import DEBOUNCE
from mcp_coder.hub.core.settings import Settings
from tests.hub.builders import NOW, make_registry, make_snapshot
from tests.hub.conftest import (
    EngineFactory,
    FakeClock,
    FakeCycle,
    SnapshotRecorder,
    wait_for,
)

MINUTE = timedelta(minutes=1)
HOUR = timedelta(hours=1)
SECOND = timedelta(seconds=1)
LAUNCH_ON: dict[str, Any] = {
    "launch": {"interactive": True},
    "repos": {"repo": {"interactive": True}},
}


def _ran(name: str, at: Any = None) -> Any:
    def check(snapshot: HubSnapshot) -> bool:
        state = snapshot.cycles.get(name)
        if state is None or state.running or state.last_run is None:
            return False
        return at is None or state.last_run == at

    return check


def _engine(
    factory: EngineFactory, cycle: FakeCycle, **overrides: Any
) -> tuple[HubEngine, SnapshotRecorder, FakeClock]:
    recorder = SnapshotRecorder()
    clock = FakeClock()
    values: dict[str, Any] = {"settings": LAUNCH_ON}
    values.update(overrides)
    engine = factory(cycles=[cycle], on_snapshot=recorder, clock=clock, **values)
    return engine, recorder, clock


def _runner_ctx(_cycle: Cycle, stop: threading.Event) -> CycleContext:
    return CycleContext(
        repos=(RepoName("repo"),),
        registry=make_registry("repo"),
        options=HubOptions(),
        settings=Settings({}),
        snapshot=make_snapshot(),
        stop=stop,
    )


def test_runner_skips_when_make_ctx_returns_none() -> None:
    cycle = FakeCycle()
    runner = CycleRunner([cycle], lambda *_: None)
    try:
        runner.start_due(NOW, {"cyc": MINUTE}, lambda _c, _s: None)
        state = runner.states()["cyc"]
        assert state.running is False
        assert state.last_started is None
        assert not cycle.contexts
    finally:
        runner.stop_all()


def test_runner_never_runs_a_cycle_twice_at_once() -> None:
    cycle = FakeCycle()
    cycle.gate.clear()
    finished = threading.Event()

    def on_done(done: Cycle, _r: CycleResult | None, _e: BaseException | None) -> None:
        runner.mark_done(done.name)
        finished.set()

    runner = CycleRunner([cycle], on_done)
    try:
        runner.start_due(NOW, {"cyc": MINUTE}, _runner_ctx)
        wait_for(lambda: len(cycle.contexts) == 1)
        runner.start_due(NOW + 5 * MINUTE, {"cyc": MINUTE}, _runner_ctx)
        cycle.gate.set()
        assert finished.wait(5)
        assert len(cycle.contexts) == 1
        assert cycle.max_running == 1
        runner.start_due(NOW + 10 * MINUTE, {"cyc": MINUTE}, _runner_ctx)
        wait_for(lambda: len(cycle.contexts) == 2)
    finally:
        cycle.gate.set()
        runner.stop_all()


class _GapCycle(FakeCycle):
    """Fake cycle with a ``min_gap`` attribute."""

    def __init__(self, min_gap: timedelta) -> None:
        super().__init__(interval=HOUR)
        self.min_gap = min_gap


def _make_runner(cycle: FakeCycle) -> CycleRunner:
    def on_done(done: Cycle, _r: CycleResult | None, _e: BaseException | None) -> None:
        runner.mark_done(done.name)

    runner = CycleRunner([cycle], on_done)
    return runner


def _start(
    runner: CycleRunner,
    now: datetime,
    interval: timedelta = MINUTE,
    make_ctx: MakeContext = _runner_ctx,
) -> bool:
    """Call ``start_due``; return whether a run started, after it finished."""
    runner.start_due(now, {"cyc": interval}, make_ctx)
    if runner.states()["cyc"].last_started != now:
        return False
    wait_for(lambda: not runner.states()["cyc"].running)
    return True


def test_request_keeps_the_earliest_time() -> None:
    runner = _make_runner(FakeCycle())
    try:
        runner.request("cyc", NOW)
        runner.request("cyc", NOW + MINUTE)
        runner.request("unknown", NOW)
        assert runner.states()["cyc"].requested_at == NOW
    finally:
        runner.stop_all()


def test_requested_run_and_timer_run_are_told_apart() -> None:
    cycle = FakeCycle()
    runner = _make_runner(cycle)
    try:
        assert _start(runner, NOW)
        assert cycle.contexts[-1].requested is False
        assert runner.states()["cyc"].last_timer_run == NOW
        runner.request("cyc", NOW + SECOND)
        assert not _start(runner, NOW + 10 * SECOND)
        later = NOW + SECOND + DEBOUNCE
        assert _start(runner, later)
        assert cycle.contexts[-1].requested is True
        state = runner.states()["cyc"]
        assert state.last_started == later
        assert state.last_timer_run == NOW
        assert state.requested_at is None
    finally:
        runner.stop_all()


def test_timer_run_wins_when_request_and_timer_are_both_due() -> None:
    cycle = FakeCycle()
    runner = _make_runner(cycle)
    try:
        assert _start(runner, NOW)
        runner.request("cyc", NOW + 40 * SECOND)
        later = NOW + 70 * SECOND
        assert _start(runner, later)
        assert cycle.contexts[-1].requested is False
        state = runner.states()["cyc"]
        assert state.requested_at is None
        assert state.last_timer_run == later
    finally:
        runner.stop_all()


def test_request_without_context_stays_pending() -> None:
    cycle = FakeCycle()
    runner = _make_runner(cycle)
    try:
        assert _start(runner, NOW)
        runner.request("cyc", NOW + SECOND)
        assert not _start(runner, NOW + 30 * SECOND, make_ctx=lambda _c, _s: None)
        assert runner.states()["cyc"].requested_at == NOW + SECOND
        assert _start(runner, NOW + 40 * SECOND)
        assert cycle.contexts[-1].requested is True
        assert runner.states()["cyc"].requested_at is None
    finally:
        runner.stop_all()


def test_request_while_running_yields_one_follow_up_run() -> None:
    cycle = FakeCycle()
    cycle.gate.clear()
    runner = _make_runner(cycle)
    try:
        runner.start_due(NOW, {"cyc": MINUTE}, _runner_ctx)
        wait_for(lambda: len(cycle.contexts) == 1)
        runner.request("cyc", NOW + SECOND)
        runner.request("cyc", NOW + 2 * SECOND)
        runner.start_due(NOW + 20 * SECOND, {"cyc": MINUTE}, _runner_ctx)
        cycle.gate.set()
        wait_for(lambda: not runner.states()["cyc"].running)
        assert len(cycle.contexts) == 1
        assert _start(runner, NOW + 21 * SECOND)
        assert cycle.contexts[-1].requested is True
        assert not _start(runner, NOW + 50 * SECOND)
        assert len(cycle.contexts) == 2
    finally:
        cycle.gate.set()
        runner.stop_all()


def test_cycle_min_gap_is_honoured() -> None:
    cycle = _GapCycle(2 * MINUTE)
    runner = _make_runner(cycle)
    try:
        assert _start(runner, NOW, interval=HOUR)
        runner.request("cyc", NOW + SECOND)
        assert not _start(runner, NOW + MINUTE, interval=HOUR)
        assert _start(runner, NOW + 2 * MINUTE, interval=HOUR)
        assert cycle.contexts[-1].requested is True
    finally:
        runner.stop_all()


class _WakeCycle(FakeCycle):
    """Fake cycle whose ``wake_at()`` returns ``wake``."""

    def __init__(self) -> None:
        super().__init__(interval=HOUR)
        self.wake: datetime | None = None

    def wake_at(self) -> datetime | None:
        """Return ``wake``."""
        return self.wake


def test_expired_wake_starts_a_requested_run() -> None:
    cycle = _WakeCycle()
    runner = _make_runner(cycle)
    try:
        assert _start(runner, NOW, interval=HOUR)
        cycle.wake = NOW + 2 * MINUTE
        assert not _start(runner, NOW + MINUTE, interval=HOUR)
        assert len(cycle.contexts) == 1
        assert _start(runner, NOW + 2 * MINUTE, interval=HOUR)
        assert cycle.contexts[-1].requested is True
        assert runner.states()["cyc"].last_timer_run == NOW
    finally:
        runner.stop_all()


def test_no_wake_starts_nothing() -> None:
    cycle = _WakeCycle()
    runner = _make_runner(cycle)
    try:
        assert _start(runner, NOW, interval=HOUR)
        assert not _start(runner, NOW + 30 * MINUTE, interval=HOUR)
        assert len(cycle.contexts) == 1
    finally:
        runner.stop_all()


def test_requests_do_not_starve_the_timer_run() -> None:
    cycle = FakeCycle()
    runner = _make_runner(cycle)
    interval = 3 * MINUTE
    try:
        assert _start(runner, NOW, interval=interval)
        starts: list[tuple[datetime, bool]] = []
        now = NOW
        while now < NOW + interval:
            runner.request("cyc", now)
            now += DEBOUNCE
            assert _start(runner, now, interval=interval)
            starts.append((now, cycle.contexts[-1].requested))
        assert starts[-1] == (NOW + interval, False)
        assert all(requested for _, requested in starts[:-1])
        assert runner.states()["cyc"].last_timer_run == NOW + interval
    finally:
        runner.stop_all()


def test_runner_stop_all_sets_the_stop_event_and_joins() -> None:
    cycle = FakeCycle()
    cycle.gate.clear()
    runner = CycleRunner([cycle], lambda *_: None)
    runner.start_due(NOW, {"cyc": MINUTE}, _runner_ctx)
    wait_for(lambda: len(cycle.contexts) == 1)
    runner.stop_all()
    assert cycle.stopped == [True]
