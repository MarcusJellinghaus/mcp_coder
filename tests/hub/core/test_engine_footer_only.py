"""Tests for hub.core.engine: footer-only publishes and the ``tick()`` publish triggers."""

from __future__ import annotations

import logging
import re
from datetime import timedelta
from typing import Any

import pytest

from mcp_coder.hub.core.assess.base import RowDraft
from mcp_coder.hub.core.cycles.base import Cycle
from mcp_coder.hub.core.engine import HubEngine
from mcp_coder.hub.core.footer.base import FooterSegment
from mcp_coder.hub.core.model import (
    AssessContext,
    Fact,
    FooterItem,
    HubSnapshot,
    RowFacts,
)
from mcp_coder.hub.core.publish import FULL_BUILD_FLOOR
from mcp_coder.hub.core.repos import RepoRegistry
from mcp_coder.hub.core.results import RefreshOutcome, SourceResult
from mcp_coder.hub.core.sources.base import FactSource
from mcp_coder.hub.core.sources.cpu import CPU
from mcp_coder.hub.core.sources.cpu import SOURCE_NAME as CPU_SOURCE
from mcp_coder.mcp_workspace_github import GitHubRateLimitError
from tests.hub.builders import NOW, FnContributor, issue_facts, make_registry
from tests.hub.fakes import EngineFactory, FakeClock, FakeSource, SnapshotRecorder

MINUTE = timedelta(minutes=1)
CPU_INTERVAL = timedelta(seconds=3)
DONE = RefreshOutcome.DONE
ERROR = RefreshOutcome.ERROR


class Builds:
    """Contributor counting its calls: one per row of every full build."""

    def __init__(self) -> None:
        self.calls = 0

    def contributor(self) -> FnContributor:
        """Return the counting contributor."""

        def count(_f: RowFacts, _c: AssessContext, _d: RowDraft) -> None:
            self.calls += 1

        return FnContributor("count", 1, count)


def _cpu_segment() -> FooterSegment:
    def render(snapshot: HubSnapshot) -> FooterItem | None:
        fact = snapshot.global_facts.get(CPU)
        return FooterItem(f"cpu {fact.value}") if fact is not None else None

    return FooterSegment("cpu", 1, render)


def _finished(*names: str) -> Any:
    def check(snapshot: HubSnapshot) -> bool:
        states = [snapshot.sources.get(name) for name in names]
        return all(
            state is not None and not state.running and state.last_started is not None
            for state in states
        )

    return check


def _start(
    factory: EngineFactory, *sources: FakeSource, **overrides: Any
) -> tuple[HubEngine, SnapshotRecorder, FakeClock, Builds]:
    """Start an engine and wait until the start-up publishes are done."""
    recorder = SnapshotRecorder()
    clock = FakeClock()
    builds = Builds()
    engine = factory(
        sources=list(sources),
        on_snapshot=recorder,
        clock=clock,
        contributors=[builds.contributor()],
        segments=[_cpu_segment()],
        **overrides,
    )
    engine.start()
    recorder.wait(_finished(*(source.name for source in sources)))
    engine.set_view_mode(engine.snapshot.view_mode.id).result(5)
    return engine, recorder, clock, builds


def _sources() -> tuple[FakeSource, FakeSource]:
    src = FakeSource(result=SourceResult(issues=issue_facts(1, 2)))
    cpu = FakeSource(
        CPU_SOURCE,
        interval=CPU_INTERVAL,
        result=SourceResult(global_facts={CPU: Fact(1.0, NOW)}),
    )
    return src, cpu


def _poll_cpu(
    engine: HubEngine, cpu: FakeSource, clock: FakeClock, value: float
) -> None:
    cpu.result = SourceResult(global_facts={CPU: Fact(value, clock())})
    assert engine.refresh(CPU_SOURCE).result(5) is DONE


def _footer(snapshot: HubSnapshot) -> list[str]:
    return [item.text for item in snapshot.footer]


def _publishes_after(engine: HubEngine, recorder: SnapshotRecorder, act: Any) -> int:
    """Run ``act``, wait for the publish worker, return the publishes ``act`` caused."""
    mode = engine.snapshot.view_mode.id
    engine.set_view_mode(mode).result(5)
    before = len(recorder.snapshots)
    act()
    engine.set_view_mode(mode).result(5)
    return len(recorder.snapshots) - before - 1


def test_cpu_poll_publishes_footer_only(engine_factory: EngineFactory) -> None:
    src, cpu = _sources()
    engine, _, clock, builds = _start(engine_factory, src, cpu)
    before, calls = engine.snapshot, builds.calls
    assert len(before.groups) == 2
    clock.advance(CPU_INTERVAL)
    _poll_cpu(engine, cpu, clock, 50.0)
    after = engine.snapshot
    assert after is not before
    assert after.groups is before.groups
    assert after.taken_at == clock()
    assert _footer(after) == ["cpu 50.0"]
    assert builds.calls == calls


def test_successive_cpu_polls_stay_footer_only(engine_factory: EngineFactory) -> None:
    src, cpu = _sources()
    engine, _, clock, builds = _start(engine_factory, src, cpu)
    calls = builds.calls
    for n in range(5):
        previous = engine.snapshot
        clock.advance(CPU_INTERVAL)
        _poll_cpu(engine, cpu, clock, float(n))
        assert engine.snapshot.groups is previous.groups
        assert _footer(engine.snapshot) == [f"cpu {float(n)}"]
    assert clock() - NOW > 3 * CPU_INTERVAL
    assert builds.calls == calls


def test_failed_cpu_poll_builds_in_full(engine_factory: EngineFactory) -> None:
    src, cpu = _sources()
    engine, _, _, builds = _start(engine_factory, src, cpu)
    calls = builds.calls
    cpu.result = RuntimeError("boom")
    assert engine.refresh(CPU_SOURCE).result(5) is ERROR
    assert builds.calls > calls
    assert engine.snapshot.scope_rows
    assert all(CPU_SOURCE in row.stale for row in engine.snapshot.scope_rows)


def test_cpu_poll_after_the_floor_builds_in_full(engine_factory: EngineFactory) -> None:
    src, cpu = _sources()
    engine, _, clock, builds = _start(engine_factory, src, cpu)
    calls = builds.calls
    clock.advance(FULL_BUILD_FLOOR)
    _poll_cpu(engine, cpu, clock, 7.0)
    assert builds.calls > calls
    assert _footer(engine.snapshot) == ["cpu 7.0"]


PUBLISH_LOGGER = "mcp_coder.hub.core.engine_publish"


def _build_lines(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [
        record.getMessage()
        for record in caplog.records
        if record.name == PUBLISH_LOGGER
        and record.getMessage().startswith("build_snapshot")
    ]


def test_full_build_logs_its_timing(
    engine_factory: EngineFactory, caplog: pytest.LogCaptureFixture
) -> None:
    src, cpu = _sources()
    engine, _, clock, _ = _start(engine_factory, src, cpu)
    clock.advance(FULL_BUILD_FLOOR)
    with caplog.at_level(logging.DEBUG, logger=PUBLISH_LOGGER):
        _poll_cpu(engine, cpu, clock, 7.0)
    lines = _build_lines(caplog)
    assert len(lines) == 1
    assert re.fullmatch(r"build_snapshot \d+ ms wall, \d+ ms CPU, 2 issues", lines[0])


def test_footer_only_publish_logs_no_build_timing(
    engine_factory: EngineFactory, caplog: pytest.LogCaptureFixture
) -> None:
    src, cpu = _sources()
    engine, _, clock, _ = _start(engine_factory, src, cpu)
    before = engine.snapshot
    clock.advance(CPU_INTERVAL)
    with caplog.at_level(logging.DEBUG, logger=PUBLISH_LOGGER):
        _poll_cpu(engine, cpu, clock, 50.0)
    assert engine.snapshot.groups is before.groups
    assert not _build_lines(caplog)


def test_tick_publishes_on_a_changed_registry_only(
    engine_factory: EngineFactory,
) -> None:
    holder: list[RepoRegistry] = [make_registry("repo")]
    src = FakeSource(result=SourceResult(issues=issue_facts(1)))
    engine, recorder, _, _ = _start(
        engine_factory, src, registry=lambda: (holder[0], None)
    )

    def swap(registry: RepoRegistry) -> Any:
        def act() -> None:
            holder[0] = registry
            engine.tick()

        return act

    assert _publishes_after(engine, recorder, swap(make_registry("repo"))) == 0
    assert _publishes_after(engine, recorder, swap(make_registry("repo", "b"))) == 1


class _Policy:
    """Interval policy returning one settable interval (applies to ``github`` items)."""

    def __init__(self) -> None:
        self.interval = MINUTE

    def interval_for(
        self, item: FactSource | Cycle, snapshot: HubSnapshot
    ) -> timedelta | None:
        """Return ``interval``."""
        del item, snapshot
        return self.interval


def test_tick_publishes_on_an_interval_change(engine_factory: EngineFactory) -> None:
    policy = _Policy()
    src = FakeSource(cost="github", result=SourceResult(issues=issue_facts(1)))
    engine, recorder, _, builds = _start(engine_factory, src, interval_policy=policy)
    assert _publishes_after(engine, recorder, engine.tick) == 0

    def change() -> None:
        policy.interval = 2 * MINUTE
        engine.tick()

    calls = builds.calls
    assert _publishes_after(engine, recorder, change) == 1
    assert builds.calls > calls


def test_tick_publishes_when_the_pause_ends(engine_factory: EngineFactory) -> None:
    reset = NOW + 10 * MINUTE
    gh = FakeSource("gh", cost="github")
    src = FakeSource(result=SourceResult(issues=issue_facts(1)))
    engine, recorder, clock, _ = _start(engine_factory, gh, src)
    gh.result = GitHubRateLimitError("limit", reset_at=reset)
    assert engine.refresh("gh").result(5) is ERROR
    assert engine.snapshot.paused_until == reset
    gh.is_enabled = False
    engine.tick()
    assert _publishes_after(engine, recorder, engine.tick) == 0
    polls = src.polls

    def resume() -> None:
        clock.advance(reset - clock())
        src.gate.clear()
        engine.tick()

    try:
        assert _publishes_after(engine, recorder, resume) == 1
        assert recorder.snapshots[-2].paused_until is None
    finally:
        src.gate.set()
    assert src.polls == polls + 1
