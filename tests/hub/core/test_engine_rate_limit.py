"""Tests for hub.core.engine: the rate-limit pause."""

from __future__ import annotations

import logging
import time
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from mcp_coder.hub.core.actions.base import Action, ActionContext
from mcp_coder.hub.core.engine import HubEngine
from mcp_coder.hub.core.model import Fact, HubSnapshot, PartKey, RepoName, RowView
from mcp_coder.hub.core.results import (
    ActionResult,
    CycleResult,
    RefreshOutcome,
    SourceResult,
)
from mcp_coder.mcp_workspace_github import GitHubRateLimitError
from tests.hub.builders import NOW, PART_CELL, issue_facts, part_cell
from tests.hub.conftest import (
    EngineFactory,
    FakeClock,
    FakeCycle,
    FakeSource,
    SnapshotRecorder,
    wait_for,
)

MINUTE = timedelta(minutes=1)
RESET = NOW + 10 * MINUTE
K1 = ("owner/repo", 1)
G1: PartKey[int] = PartKey("g1")
LAUNCH_ON: dict[str, Any] = {
    "launch": {"interactive": True},
    "repos": {"repo": {"interactive": True}},
}
DONE = RefreshOutcome.DONE
PAUSED = RefreshOutcome.PAUSED
ERROR = RefreshOutcome.ERROR
STOP_LINE = "GitHub rate limit hit"


def _limit(reset_at: datetime | None = RESET) -> GitHubRateLimitError:
    return GitHubRateLimitError("limit", reset_at=reset_at)


def _idle(*names: str) -> Any:
    def check(snapshot: HubSnapshot) -> bool:
        states = [snapshot.sources.get(name) for name in names]
        return all(
            state is not None and not state.running and state.last_started is not None
            for state in states
        )

    return check


def _cycle_ran(snapshot: HubSnapshot) -> bool:
    state = snapshot.cycles.get("cyc")
    return state is not None and not state.running and state.last_run is not None


def _start(
    factory: EngineFactory, *sources: FakeSource, **overrides: Any
) -> tuple[HubEngine, SnapshotRecorder, FakeClock]:
    recorder = SnapshotRecorder()
    clock = FakeClock()
    engine = factory(
        sources=list(sources), on_snapshot=recorder, clock=clock, **overrides
    )
    engine.start()
    recorder.wait(_idle(*(source.name for source in sources)))
    engine.set_view_mode(engine.snapshot.view_mode.id).result(5)
    return engine, recorder, clock


def _stop_lines(caplog: pytest.LogCaptureFixture) -> int:
    return sum(STOP_LINE in record.getMessage() for record in caplog.records)


def test_github_source_rate_limit_pauses_github_sources_and_cycles(
    engine_factory: EngineFactory, caplog: pytest.LogCaptureFixture
) -> None:
    gh = FakeSource("gh", cost="github")
    local = FakeSource("local")
    cycle = FakeCycle()
    with caplog.at_level(logging.DEBUG):
        engine, recorder, clock = _start(
            engine_factory, gh, local, cycles=[cycle], settings=LAUNCH_ON
        )
        recorder.wait(_cycle_ran)
        assert not engine.snapshot.cycles["cyc"].rate_limited
        gh.result = _limit()
        assert engine.refresh("gh").result(5) is ERROR
        snapshot = engine.snapshot
        assert snapshot.paused_until == RESET
        assert snapshot.cycles["cyc"].paused_until == RESET
        assert all(repo.paused for repo in snapshot.repos.values())
        local.result = _limit()
        assert engine.refresh("local").result(5) is ERROR
        local.result = SourceResult()
        gh.result = SourceResult()
        gh_polls, local_polls, runs = gh.polls, local.polls, len(cycle.contexts)
        clock.advance(2 * MINUTE)
        engine.tick()
        wait_for(lambda: local.polls == local_polls + 1)
        time.sleep(0.1)
        assert gh.polls == gh_polls
        assert len(cycle.contexts) == runs
    assert _stop_lines(caplog) == 1
    clock.advance(RESET - clock())
    engine.tick()
    wait_for(lambda: gh.polls == gh_polls + 1)
    wait_for(lambda: len(cycle.contexts) == runs + 1)
    recorder.wait(lambda s: s.paused_until is None)


def test_unknown_reset_pauses_five_minutes(engine_factory: EngineFactory) -> None:
    gh = FakeSource("gh", cost="github")
    engine, _, clock = _start(engine_factory, gh)
    gh.result = _limit(None)
    assert engine.refresh("gh").result(5) is ERROR
    assert engine.snapshot.paused_until == clock() + timedelta(minutes=5)


def test_local_sessions_source_rate_limit_pauses_and_keeps_its_facts(
    engine_factory: EngineFactory,
) -> None:
    sessions = FakeSource(
        "sessions",
        result=SourceResult(issues=issue_facts(1), facts={K1: Fact((), NOW)}),
    )
    engine, _, _ = _start(
        engine_factory, sessions, contributors=[part_cell("sessions")]
    )
    sessions.result = _limit()
    assert engine.refresh("sessions").result(5) is ERROR
    snapshot = engine.snapshot
    assert snapshot.paused_until == RESET
    assert {row.key: row.cells.get(PART_CELL) for row in snapshot.rows} == {
        K1: ((), "limit")
    }


def test_refresh_during_the_pause(engine_factory: EngineFactory) -> None:
    gh = FakeSource("gh", cost="github")
    sessions = FakeSource("sessions")
    engine, _, _ = _start(engine_factory, gh, sessions)
    gh.result = _limit()
    assert engine.refresh("gh").result(5) is ERROR
    gh.result = SourceResult()
    gh_polls, session_polls = gh.polls, sessions.polls
    assert engine.refresh("gh").result(1) is PAUSED
    assert engine.refresh("gh", full=True).result(1) is PAUSED
    assert gh.polls == gh_polls
    assert engine.refresh("sessions").result(5) is DONE
    assert sessions.polls == session_polls + 1
    assert engine.refresh().result(5) is PAUSED
    assert sessions.polls == session_polls + 2
    assert gh.polls == gh_polls


def test_force_marks_survive_the_pause(engine_factory: EngineFactory) -> None:
    gh = FakeSource("gh", cost="github")
    engine, _, clock = _start(engine_factory, gh)
    engine._source_runner.add_forced({"gh": frozenset({K1})})
    gh.result = _limit()
    assert engine.refresh("gh").result(5) is ERROR
    assert engine.snapshot.paused_until == RESET
    assert gh.contexts[-1].forced == {K1}
    gh.result = SourceResult()
    polls = gh.polls
    assert engine.refresh("gh").result(1) is PAUSED
    assert gh.polls == polls
    clock.advance(RESET - clock())
    engine.tick()
    wait_for(lambda: gh.polls == polls + 1)
    assert gh.contexts[-1].forced == {K1}


def test_cycle_partial_facts_are_merged_then_the_engine_pauses(
    engine_factory: EngineFactory,
) -> None:
    cycle = FakeCycle(
        results=[CycleResult(global_facts={G1: Fact(1, NOW)}, rate_limit=_limit())]
    )
    recorder = SnapshotRecorder()
    clock = FakeClock()
    engine = engine_factory(
        cycles=[cycle], settings=LAUNCH_ON, on_snapshot=recorder, clock=clock
    )
    engine.start()
    snapshot = recorder.wait(lambda s: s.paused_until == RESET and _cycle_ran(s))
    assert snapshot.global_facts[G1] == Fact(1, NOW)
    assert snapshot.cycles["cyc"].paused_until == RESET
    assert snapshot.cycles["cyc"].rate_limited
    clock.advance(2 * MINUTE)
    engine.tick()
    time.sleep(0.1)
    assert len(cycle.contexts) == 1


def test_cycle_raising_a_rate_limit_pauses(engine_factory: EngineFactory) -> None:
    cycle = FakeCycle(results=[_limit()])
    recorder = SnapshotRecorder()
    engine = engine_factory(cycles=[cycle], settings=LAUNCH_ON, on_snapshot=recorder)
    engine.start()
    snapshot = recorder.wait(lambda s: _cycle_ran(s) and s.paused_until is not None)
    assert snapshot.paused_until == RESET
    assert snapshot.cycles["cyc"].last_error == "limit"


def test_action_rate_limit_names_the_reset_and_never_pauses(
    engine_factory: EngineFactory,
) -> None:
    def run(_c: ActionContext, _r: RowView | None) -> ActionResult:
        raise _limit(datetime(2026, 1, 1, 12, 34, tzinfo=UTC))

    action = Action(
        id="rl", label="rl", order=1, scope="global", applies=lambda *_: True, run=run
    )
    gh = FakeSource("gh", cost="github")
    cycle = FakeCycle()
    engine, recorder, clock = _start(
        engine_factory, gh, actions=[action], cycles=[cycle], settings=LAUNCH_ON
    )
    recorder.wait(_cycle_ran)
    result = engine.run_action("rl").result(5)
    assert result.ok is False
    assert "12:34 UTC" in result.message
    assert engine.snapshot.paused_until is None
    polls, runs = gh.polls, len(cycle.contexts)
    clock.advance(MINUTE)
    engine.tick()
    wait_for(lambda: gh.polls == polls + 1)
    wait_for(lambda: len(cycle.contexts) == runs + 1)


def test_action_rate_limit_without_reset_time(engine_factory: EngineFactory) -> None:
    def run(_c: ActionContext, _r: RowView | None) -> ActionResult:
        raise _limit(None)

    action = Action(
        id="rl", label="rl", order=1, scope="global", applies=lambda *_: True, run=run
    )
    engine, _, _ = _start(engine_factory, actions=[action])
    result = engine.run_action("rl").result(5)
    assert result.message == "GitHub rate limit, reset time unknown"


def test_nothing_is_stale_during_the_pause(engine_factory: EngineFactory) -> None:
    src = FakeSource(
        "issue_cache",
        cost="github",
        result=SourceResult(
            issues=issue_facts(1), repo_fetched={RepoName("repo"): NOW}
        ),
    )
    engine, recorder, clock = _start(engine_factory, src)
    assert engine.snapshot.rows[0].stale == frozenset()
    src.result = _limit()
    assert engine.refresh("issue_cache").result(5) is ERROR
    snapshot = engine.snapshot
    assert snapshot.rows[0].stale == frozenset()
    assert snapshot.repos[RepoName("repo")].stale is False
    assert snapshot.repos[RepoName("repo")].paused is True
    polls = src.polls
    src.gate.clear()
    try:
        clock.advance(RESET - clock())
        engine.tick()
        wait_for(lambda: src.polls == polls + 1)
        snapshot = recorder.wait(lambda s: s.paused_until is None)
        assert snapshot.rows[0].stale == {"issue"}
        assert snapshot.repos[RepoName("repo")].stale is True
        assert snapshot.repos[RepoName("repo")].paused is False
    finally:
        src.gate.set()
