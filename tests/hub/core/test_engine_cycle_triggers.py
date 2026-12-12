"""Tests for run requests of triggered cycles on a signature change."""

from __future__ import annotations

import time
from datetime import timedelta
from typing import Any

import pytest

from mcp_coder.hub.core.cycles.base import TriggeredCycle
from mcp_coder.hub.core.engine import HubEngine
from mcp_coder.hub.core.filters import Filters
from mcp_coder.hub.core.model import Fact, HubSnapshot, RepoName
from mcp_coder.hub.core.repos import RepoRegistry
from mcp_coder.hub.core.results import SourceResult
from mcp_coder.hub.core.scheduler import DEBOUNCE, ItemState
from mcp_coder.hub.core.sources.cpu import CPU
from mcp_coder.hub.core.sources.cpu import SOURCE_NAME as CPU_SOURCE
from tests.hub.builders import NOW, make_registry
from tests.hub.conftest import (
    EngineFactory,
    FakeClock,
    FakeCycle,
    FakeSource,
    SnapshotRecorder,
    wait_for,
)
from tests.hub.core.test_engine_cycles import HOUR, SECOND, _engine, _ran

OTHER_OFF: dict[str, Any] = {
    "launch": {"interactive": True},
    "repos": {"repo": {"interactive": True}, "other": {"interactive": False}},
}


class FakeTriggeredCycle(FakeCycle):
    """``FakeCycle`` with a ``signature``: returns ``sig`` (raising it when it is an exception).

    ``signature_repos`` records the ``repos`` of every ``signature`` call.
    """

    def __init__(self, name: str = "cyc", **kwargs: Any) -> None:
        super().__init__(name, **kwargs)
        self.sig: object = "initial"
        self.signature_repos: list[tuple[RepoName, ...]] = []

    def signature(
        self,
        snapshot: HubSnapshot,
        repos: tuple[RepoName, ...],
        registry: RepoRegistry,
    ) -> object:
        """Record ``repos``; return or raise ``sig``."""
        del snapshot, registry
        with self._lock:
            self.signature_repos.append(repos)
            sig = self.sig
        if isinstance(sig, Exception):
            raise sig
        return sig

    @property
    def signature_calls(self) -> int:
        """Number of ``signature`` calls."""
        with self._lock:
            return len(self.signature_repos)


def _flush(engine: HubEngine) -> None:
    """Run one full publish and wait until the publish worker did everything before it."""
    engine.set_view_mode(engine.snapshot.view_mode.id).result(5)


def _cycle_state(engine: HubEngine, name: str = "cyc") -> ItemState:
    # pylint: disable-next=protected-access
    return engine._cycle_runner.states()[name]


def _start_triggered(
    factory: EngineFactory, cycle: FakeTriggeredCycle, **overrides: Any
) -> tuple[HubEngine, SnapshotRecorder, FakeClock]:
    """Start an engine with ``cycle``; wait for its first (timer) run and the publishes."""
    engine, recorder, clock = _engine(factory, cycle, **overrides)
    engine.start()
    recorder.wait(_ran("cyc"))
    _flush(engine)
    return engine, recorder, clock


def test_fake_triggered_cycle_is_a_triggered_cycle() -> None:
    assert isinstance(FakeTriggeredCycle(), TriggeredCycle)
    assert not isinstance(FakeCycle(), TriggeredCycle)


def test_signature_gets_the_cycle_repos(engine_factory: EngineFactory) -> None:
    cycle = FakeTriggeredCycle(interval=HOUR)
    _start_triggered(
        engine_factory,
        cycle,
        repos=make_registry("repo", "other"),
        settings=OTHER_OFF,
    )
    assert cycle.signature_repos
    assert set(cycle.signature_repos) == {(RepoName("repo"),)}


def test_first_and_unchanged_signatures_request_nothing(
    engine_factory: EngineFactory,
) -> None:
    cycle = FakeTriggeredCycle(interval=HOUR)
    engine, _, clock = _start_triggered(engine_factory, cycle)
    assert cycle.signature_calls >= 1
    for _ in range(3):
        clock.advance(SECOND)
        _flush(engine)
    assert cycle.signature_calls >= 4
    assert _cycle_state(engine).requested_at is None
    assert len(cycle.contexts) == 1


def test_changed_signature_requests_a_run(engine_factory: EngineFactory) -> None:
    cycle = FakeTriggeredCycle(interval=HOUR)
    engine, recorder, clock = _start_triggered(engine_factory, cycle)
    changed_at = clock.advance(SECOND)
    cycle.sig = "changed"
    _flush(engine)
    assert _cycle_state(engine).requested_at == changed_at

    engine.tick()
    time.sleep(0.05)
    assert len(cycle.contexts) == 1
    later = clock.advance(DEBOUNCE)
    engine.tick()
    recorder.wait(_ran("cyc", later))
    assert len(cycle.contexts) == 2
    assert cycle.contexts[-1].requested is True
    assert _cycle_state(engine).requested_at is None


def test_footer_only_publish_does_not_compute_signatures(
    engine_factory: EngineFactory,
) -> None:
    cpu = FakeSource(
        CPU_SOURCE,
        interval=timedelta(seconds=3),
        result=SourceResult(global_facts={CPU: Fact(1.0, NOW)}),
    )
    cycle = FakeTriggeredCycle(interval=HOUR)
    engine, _, clock = _start_triggered(engine_factory, cycle, sources=[cpu])
    wait_for(lambda: cpu.polls >= 1)
    _flush(engine)
    calls = cycle.signature_calls
    clock.advance(timedelta(seconds=3))
    cpu.result = SourceResult(global_facts={CPU: Fact(2.0, clock())})
    engine.refresh(CPU_SOURCE).result(5)
    assert engine.snapshot.taken_at == clock()
    assert engine.snapshot.global_facts[CPU].value == 2.0
    assert cycle.signature_calls == calls


def test_settings_change_of_the_cycle_repos_requests_a_run(
    engine_factory: EngineFactory,
) -> None:
    cycle = FakeTriggeredCycle(interval=HOUR)
    engine, _, clock = _start_triggered(
        engine_factory,
        cycle,
        repos=make_registry("repo", "other"),
        settings=OTHER_OFF,
    )
    changed_at = clock.advance(SECOND)
    engine.settings.update("repos.other.interactive", lambda _old: True)
    _flush(engine)
    assert cycle.signature_repos[-1] == (RepoName("repo"), RepoName("other"))
    assert _cycle_state(engine).requested_at == changed_at


def test_filter_change_requests_nothing(engine_factory: EngineFactory) -> None:
    cycle = FakeTriggeredCycle(interval=HOUR)
    engine, _, clock = _start_triggered(engine_factory, cycle)
    calls = cycle.signature_calls
    clock.advance(SECOND)
    engine.set_filters(Filters(show_bot=False)).result(5)
    assert cycle.signature_calls > calls
    assert _cycle_state(engine).requested_at is None


def test_raising_signature_is_logged_and_the_snapshot_published(
    engine_factory: EngineFactory, caplog: pytest.LogCaptureFixture
) -> None:
    cycle = FakeTriggeredCycle(interval=HOUR)
    engine, recorder, clock = _start_triggered(engine_factory, cycle)
    cycle.sig = RuntimeError("sig broke")
    before = len(recorder.snapshots)
    later = clock.advance(SECOND)
    _flush(engine)
    assert len(recorder.snapshots) == before + 1
    assert engine.snapshot.taken_at == later
    assert recorder.last is engine.snapshot
    assert "Hub cycle signature check failed" in caplog.text
    assert _cycle_state(engine).requested_at is None
