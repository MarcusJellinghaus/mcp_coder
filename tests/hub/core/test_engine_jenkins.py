"""Tests for hub.core.engine with the real Jenkins source and a fake client."""

from __future__ import annotations

import dataclasses
import threading
import time
from collections.abc import Iterable
from datetime import timedelta
from typing import Any, cast

from mcp_coder.hub.core.engine import HubEngine
from mcp_coder.hub.core.model import Fact, HubSnapshot, PartKey, RepoName
from mcp_coder.hub.core.repos import RepoRegistry
from mcp_coder.hub.core.results import RefreshOutcome, SourceResult
from mcp_coder.hub.core.sources.jenkins import (
    EXECUTORS,
    FINISHED_BUILDS,
    JenkinsExecutors,
    JenkinsPart,
    JenkinsSource,
)
from mcp_coder.jenkins_operations.client import JenkinsClient
from mcp_coder.jenkins_operations.client_base import JenkinsError
from mcp_coder.jenkins_operations.models import BuildInfo, ExecutorSummary
from mcp_coder.mcp_workspace_github import GitHubRateLimitError
from tests.hub.builders import NOW, PART_CELL, issue_facts, make_repo_ref, part_cell
from tests.hub.fakes import (
    EngineFactory,
    FakeClock,
    FakeSource,
    SnapshotRecorder,
    wait_for,
)

JOB = "A/Executor"
KEY = ("owner/repo", 5)
MINUTE = timedelta(minutes=1)
RESET = NOW + 10 * MINUTE
G: PartKey[int] = PartKey("g")
REPOS = RepoRegistry(
    refs=(dataclasses.replace(make_repo_ref("repo"), executor_job_path=JOB),)
)
ERROR = RefreshOutcome.ERROR
DONE = RefreshOutcome.DONE


def _running_build() -> BuildInfo:
    return BuildInfo(
        job_path=JOB,
        folder="A",
        job_name="Executor",
        number=7,
        status="running",
        timestamp=NOW - MINUTE,
        duration_ms=None,
        url=f"https://jenkins/job/{JOB}/7/",
        display_name="#7",
        label="repo - #5 - implement",
    )


class FakeClient:
    """Jenkins client stand-in; ``gate`` blocks each executor read until set."""

    def __init__(self, builds: Iterable[BuildInfo] = ()) -> None:
        self.builds = list(builds)
        self.summary = ExecutorSummary(1, 4, 0)
        self.error: Exception | None = None
        self.gate = threading.Event()
        self.gate.set()
        self._lock = threading.Lock()
        self._polls = 0

    @property
    def polls(self) -> int:
        """Number of ``get_executor_summary`` calls started."""
        with self._lock:
            return self._polls

    def get_executor_summary(self) -> ExecutorSummary:
        """Count the call, wait for the gate, raise ``error`` or return the summary."""
        with self._lock:
            self._polls += 1
        self.gate.wait(5)
        if self.error is not None:
            raise self.error
        return self.summary

    def get_builds_overview(
        self, paths: Iterable[str], recent_limit: int
    ) -> list[BuildInfo]:
        """Return the scripted builds."""
        del paths, recent_limit
        return list(self.builds)

    def get_console_output(self, job_path: str, build_number: int) -> str:
        """Return an empty log."""
        del job_path, build_number
        return ""

    def get_console_progress(
        self, job_path: str, number: int, start: int
    ) -> tuple[str, int, bool]:
        """Return an empty log."""
        del job_path, number, start
        return "", 0, True


def _jenkins(client: FakeClient, clock: FakeClock) -> JenkinsSource:
    return JenkinsSource(
        client_factory=lambda: cast(JenkinsClient, client),
        config_mtime=lambda: 1.0,
        clock=clock,
        capacity_reader=lambda: None,
    )


def _idle(*names: str) -> Any:
    def check(snapshot: HubSnapshot) -> bool:
        states = [snapshot.sources.get(name) for name in names]
        return all(
            state is not None and not state.running and state.last_started is not None
            for state in states
        )

    return check


def _engine(
    factory: EngineFactory, *sources: Any, **overrides: Any
) -> tuple[HubEngine, SnapshotRecorder, FakeClock]:
    recorder = SnapshotRecorder()
    clock: FakeClock = overrides.pop("clock", FakeClock())
    engine = factory(
        sources=list(sources),
        on_snapshot=recorder,
        clock=clock,
        repos=REPOS,
        **overrides,
    )
    return engine, recorder, clock


def test_blocked_jenkins_poll_does_not_delay_other_publishes(
    engine_factory: EngineFactory,
) -> None:
    clock = FakeClock()
    client = FakeClient()
    client.gate.clear()
    other = FakeSource("other")
    engine, recorder, _ = _engine(
        engine_factory, _jenkins(client, clock), other, clock=clock
    )
    try:
        engine.start()
        wait_for(lambda: client.polls == 1)
        recorder.wait(_idle("other"))
        other.result = SourceResult(global_facts={G: Fact(1, NOW)})
        assert engine.refresh("other").result(5) is DONE
        snapshot = recorder.wait(lambda s: G in s.global_facts)
        assert snapshot.global_facts[G] == Fact(1, NOW)
        assert snapshot.sources["jenkins"].running is True
        assert client.polls == 1
    finally:
        client.gate.set()
    recorder.wait(_idle("jenkins"))


def test_github_rate_limit_does_not_pause_the_jenkins_source(
    engine_factory: EngineFactory,
) -> None:
    clock = FakeClock()
    client = FakeClient()
    gh = FakeSource("gh", cost="github")
    engine, recorder, _ = _engine(
        engine_factory, _jenkins(client, clock), gh, clock=clock
    )
    engine.start()
    recorder.wait(_idle("gh", "jenkins"))
    gh.result = GitHubRateLimitError("limit", reset_at=RESET)
    assert engine.refresh("gh").result(5) is ERROR
    assert engine.snapshot.paused_until == RESET
    gh.result = SourceResult()
    polls, gh_polls = client.polls, gh.polls

    clock.advance(2 * MINUTE)
    engine.tick()

    wait_for(lambda: client.polls == polls + 1)
    snapshot = recorder.wait(
        lambda s: _idle("jenkins")(s) and s.sources["jenkins"].last_ok == clock()
    )
    assert snapshot.paused_until == RESET
    assert snapshot.sources["jenkins"].last_error is None
    time.sleep(0.1)
    assert gh.polls == gh_polls


def test_failed_jenkins_poll_marks_facts_with_error(
    engine_factory: EngineFactory,
) -> None:
    clock = FakeClock()
    build = _running_build()
    client = FakeClient([build])
    issues = FakeSource("issue_cache", result=SourceResult(issues=issue_facts(5)))
    engine, recorder, _ = _engine(
        engine_factory,
        issues,
        _jenkins(client, clock),
        clock=clock,
        contributors=[part_cell("jenkins")],
    )
    engine.start()
    recorder.wait(lambda s: _idle("issue_cache", "jenkins")(s) and bool(s.rows))
    assert engine.refresh("jenkins").result(5) is DONE
    last_ok = engine.snapshot.sources["jenkins"].last_ok
    assert last_ok is not None
    message = "Failed to read Jenkins executors: 500"
    client.error = JenkinsError(message)
    clock.advance(MINUTE)

    assert engine.refresh("jenkins").result(5) is ERROR

    snapshot = engine.snapshot
    state = snapshot.sources["jenkins"]
    assert state.last_error == message
    assert state.last_ok == last_ok
    executors = snapshot.global_facts[EXECUTORS]
    assert executors.error == message
    assert executors.value == JenkinsExecutors(
        client.summary, build, repo_nodes=((RepoName("repo"), None),)
    )
    finished = snapshot.global_facts[FINISHED_BUILDS]
    assert finished.error == message
    assert finished.value == ()
    part = JenkinsPart(
        newest=build, finished_by_step={}, queued=frozenset(), running=build
    )
    assert {row.key: row.cells.get(PART_CELL) for row in snapshot.rows} == {
        KEY: (part, message)
    }
