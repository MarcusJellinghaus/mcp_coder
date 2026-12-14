"""Tests for ``HubEngine.load_build_phases`` (long action pool)."""

from __future__ import annotations

import threading
from datetime import datetime, timedelta

import pytest

from mcp_coder.hub.core import engine_commands
from mcp_coder.hub.core.engine import HubEngine
from mcp_coder.jenkins_operations.models import BuildInfo
from mcp_coder.services.issue_timeline import build_phases
from mcp_coder.services.issue_timeline.build_phases import BuildPhases
from tests.hub.builders import NOW
from tests.hub.fakes import EngineFactory

JOB = "A/Executor"


def _phases() -> BuildPhases:
    build = BuildInfo(
        job_path=JOB,
        folder="A",
        job_name="Executor",
        number=7,
        status="SUCCESS",
        timestamp=NOW,
        duration_ms=60_000,
        url=f"https://jenkins/job/{JOB}/7/",
    )
    return BuildPhases(build, NOW, (), "console", timedelta(0), (), None)


def test_load_runs_on_long_pool_and_resolves(
    engine_factory: EngineFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[tuple[str, tuple[str, int, datetime]]] = []
    value = _phases()

    def stub(job_path: str, number: int, now: datetime) -> BuildPhases:
        calls.append((threading.current_thread().name, (job_path, number, now)))
        return value

    monkeypatch.setattr(build_phases, "load_build_phases", stub)
    engine: HubEngine = engine_factory()

    assert engine.load_build_phases(JOB, 7).result(timeout=5) is value

    assert len(calls) == 1
    thread, (job_path, number, now) = calls[0]
    assert thread.startswith("hub-action-long-")
    assert (job_path, number) == (JOB, 7)
    assert now.tzinfo is not None


def test_load_reads_now_when_the_job_runs(
    engine_factory: EngineFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock_threads: list[str] = []
    seen: list[datetime] = []

    def clock() -> datetime:
        clock_threads.append(threading.current_thread().name)
        return NOW

    def stub(job_path: str, number: int, now: datetime) -> BuildPhases:
        del job_path, number
        seen.append(now)
        return _phases()

    monkeypatch.setattr(engine_commands, "utc_now", clock)
    monkeypatch.setattr(build_phases, "load_build_phases", stub)
    engine: HubEngine = engine_factory()
    clock_threads.clear()

    engine.load_build_phases(JOB, 7).result(timeout=5)

    assert seen == [NOW]
    assert clock_threads
    assert all(name.startswith("hub-action-long-") for name in clock_threads)


def test_load_after_stop_returns_failed_future(
    engine_factory: EngineFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    def stub(job_path: str, number: int, now: datetime) -> BuildPhases:
        raise AssertionError(f"must not run: {job_path} {number} {now}")

    monkeypatch.setattr(build_phases, "load_build_phases", stub)
    engine: HubEngine = engine_factory()
    engine.stop()

    future = engine.load_build_phases(JOB, 7)

    assert future.done()
    assert isinstance(future.exception(), RuntimeError)
