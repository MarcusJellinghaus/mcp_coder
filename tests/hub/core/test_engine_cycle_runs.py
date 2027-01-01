"""Tests for the cycle runs HubEngine schedules, merges and publishes."""

from __future__ import annotations

import logging
import time

import pytest

from mcp_coder.hub.core.model import ConfigProblem, Fact, PartKey
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.repos import RepoRegistry
from mcp_coder.hub.core.results import CycleResult
from tests.hub.builders import (
    NOW,
    PART_CELL,
    issue_facts,
    make_config_problem,
    make_registry,
    part_cell,
)
from tests.hub.core.test_engine_cycles import MINUTE, _engine, _ran
from tests.hub.fakes import EngineFactory, FakeCycle, FakeSource, wait_for

K1 = ("owner/repo", 1)
K2 = ("owner/repo", 2)
G1: PartKey[int] = PartKey("g1")
G2: PartKey[int] = PartKey("g2")


def test_cycle_runs_once_per_interval_with_its_repo_set(
    engine_factory: EngineFactory,
) -> None:
    cycle = FakeCycle()
    engine, recorder, clock = _engine(engine_factory, cycle)
    engine.start()
    recorder.wait(_ran("cyc"))
    ctx = cycle.contexts[0]
    assert ctx.repos == ("repo",)
    assert ctx.registry.by_name("repo") is not None
    assert ctx.options == HubOptions()
    assert ctx.settings.get("launch.interactive") is True
    engine.tick()
    time.sleep(0.1)
    assert len(cycle.contexts) == 1
    clock.advance(MINUTE)
    engine.tick()
    wait_for(lambda: len(cycle.contexts) == 2)


def test_empty_repo_set_skips_the_run(engine_factory: EngineFactory) -> None:
    cycle = FakeCycle()
    engine, _, _ = _engine(engine_factory, cycle, settings={})
    engine.start()
    engine.tick()
    time.sleep(0.1)
    assert not cycle.contexts


def test_start_migrates_settings_before_the_first_cycle(
    engine_factory: EngineFactory,
) -> None:
    cycle = FakeCycle()
    engine, recorder, _ = _engine(
        engine_factory,
        cycle,
        repos=make_registry("repo", "other"),
        marker=False,
    )
    engine.start()
    recorder.wait(_ran("cyc"))
    repos = cycle.contexts[0].settings.data["repos"]
    assert repos["repo"] == {"interactive": True, "bot": False}
    assert repos["other"] == {"bot": False, "interactive": False}
    assert engine.settings.get("settings_version") == 2


class _BrokenThenFixedRegistry:
    """Registry provider: ``config.toml`` broken until ``fixed`` is set."""

    def __init__(self, raises: bool) -> None:
        self.raises = raises
        self.fixed = False

    def __call__(self) -> tuple[RepoRegistry, ConfigProblem | None]:
        if self.fixed:
            return make_registry("repo", "other"), None
        if self.raises:
            raise RuntimeError("registry read failed")
        return RepoRegistry(), make_config_problem()


@pytest.mark.parametrize("raises", [False, True], ids=["config_error", "raises"])
def test_migration_waits_for_a_readable_config_before_any_cycle(
    engine_factory: EngineFactory, raises: bool
) -> None:
    cycle = FakeCycle()
    registry = _BrokenThenFixedRegistry(raises)
    engine, recorder, clock = _engine(
        engine_factory, cycle, registry=registry, marker=False
    )
    engine.start()  # its tick logs a raising provider and goes on
    if not raises:
        engine.tick()
    time.sleep(0.1)
    assert not cycle.contexts
    assert engine.settings.get("settings_version") is None

    registry.fixed = True
    clock.advance(MINUTE)
    engine.tick()
    recorder.wait(_ran("cyc"))
    ctx = cycle.contexts[0]
    assert ctx.repos == ("repo",)
    assert ctx.settings.data["repos"]["other"] == {"bot": False, "interactive": False}
    assert engine.settings.get("settings_version") == 2


def test_second_run_replaces_facts_and_global_facts(
    engine_factory: EngineFactory,
) -> None:
    first = CycleResult(
        issues=issue_facts(1, 2),
        facts={K1: Fact("a", NOW)},
        global_facts={G1: Fact(1, NOW)},
    )
    second = CycleResult(facts={K2: Fact("b", NOW)}, global_facts={G2: Fact(2, NOW)})
    cycle = FakeCycle(results=[first, second])
    engine, recorder, clock = _engine(
        engine_factory, cycle, contributors=[part_cell("cyc")]
    )
    engine.start()
    snapshot = recorder.wait(_ran("cyc"))
    cells = {row.key: row.cells.get(PART_CELL) for row in snapshot.scope_rows}
    assert cells == {K1: ("a", None), K2: None}
    assert G1 in snapshot.global_facts
    later = clock.advance(MINUTE)
    engine.tick()
    snapshot = recorder.wait(_ran("cyc", later))
    cells = {row.key: row.cells.get(PART_CELL) for row in snapshot.scope_rows}
    assert cells == {K1: None, K2: ("b", None)}
    assert G1 not in snapshot.global_facts
    assert snapshot.global_facts[G2] == Fact(2, NOW)


def test_raising_cycle_sets_last_error_and_keeps_its_facts(
    engine_factory: EngineFactory,
) -> None:
    cycle = FakeCycle(
        results=[CycleResult(global_facts={G1: Fact(1, NOW)}), RuntimeError("broke")]
    )
    engine, recorder, clock = _engine(engine_factory, cycle)
    engine.start()
    recorder.wait(_ran("cyc"))
    later = clock.advance(MINUTE)
    engine.tick()
    snapshot = recorder.wait(_ran("cyc", later))
    assert snapshot.cycles["cyc"].last_error == "broke"
    assert snapshot.global_facts[G1] == Fact(1, NOW)


def test_raising_cycle_logs_the_failure_on_its_own_logger(
    engine_factory: EngineFactory, caplog: pytest.LogCaptureFixture
) -> None:
    cycle = FakeCycle(results=[RuntimeError("broke")])
    cycle.log_name = "mcp_coder.hub.bot"  # type: ignore[attr-defined]
    engine, recorder, _ = _engine(engine_factory, cycle)
    with caplog.at_level(logging.WARNING, logger="mcp_coder.hub.bot"):
        engine.start()
        recorder.wait(_ran("cyc"))
    failures = [r for r in caplog.records if "Hub cycle cyc failed" in r.getMessage()]
    assert [r.name for r in failures] == ["mcp_coder.hub.bot"]
    assert failures[0].getMessage() == "Hub cycle cyc failed: broke"


def test_raising_cycle_without_log_name_logs_on_the_engine_logger(
    engine_factory: EngineFactory, caplog: pytest.LogCaptureFixture
) -> None:
    cycle = FakeCycle(results=[RuntimeError("broke")])
    engine, recorder, _ = _engine(engine_factory, cycle)
    with caplog.at_level(logging.WARNING, logger="mcp_coder.hub.core.engine"):
        engine.start()
        recorder.wait(_ran("cyc"))
    failures = [r for r in caplog.records if "Hub cycle cyc failed" in r.getMessage()]
    assert [r.name for r in failures] == ["mcp_coder.hub.core.engine"]


def test_cycle_refresh_request_polls_the_source(engine_factory: EngineFactory) -> None:
    src = FakeSource()
    cycle = FakeCycle(results=[CycleResult(refresh=("src",))])
    engine, recorder, _ = _engine(engine_factory, cycle, sources=[src])
    engine.start()
    recorder.wait(_ran("cyc"))
    wait_for(lambda: src.polls == 2)


def test_launch_toggle_off_stops_the_run_and_on_starts_fresh(
    engine_factory: EngineFactory,
) -> None:
    cycle = FakeCycle()
    cycle.gate.clear()
    try:
        engine, recorder, clock = _engine(engine_factory, cycle)
        engine.start()
        wait_for(lambda: len(cycle.contexts) == 1)
        first = cycle.contexts[0]
        assert not first.stop.is_set()
        engine.settings.update("launch.interactive", lambda _old: False)
        wait_for(first.stop.is_set)
        recorder.wait(_ran("cyc"))
        engine.settings.update("launch.interactive", lambda _old: True)
        later = clock.advance(MINUTE)
        engine.tick()
        wait_for(lambda: len(cycle.contexts) == 2)
        second = cycle.contexts[1]
        assert second.stop is not first.stop
        cycle.gate.set()
        recorder.wait(_ran("cyc", later))
        assert cycle.stopped == [True, False]
    finally:
        cycle.gate.set()
