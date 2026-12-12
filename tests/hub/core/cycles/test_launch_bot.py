"""Tests for the ``launch_bot`` cycle: dispatch call, repo filter, errors, summary, engine and registration."""

from __future__ import annotations

import logging
import threading
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.hub.core.cycles import CYCLES, launch_bot
from mcp_coder.hub.core.cycles.base import CycleContext
from mcp_coder.hub.core.cycles.bot_summary import BOT_SUMMARY, BotSummary
from mcp_coder.hub.core.cycles.launch_bot import (
    CYCLE_NAME,
    LaunchBotCycle,
)
from mcp_coder.hub.core.model import RepoName
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.settings import Settings
from mcp_coder.jenkins_operations.client import create_jenkins_client
from mcp_coder.jenkins_operations.client_base import JenkinsError
from mcp_coder.mcp_workspace_github import GitHubRateLimitError
from mcp_coder.workflows.coordinator.cycle import (
    DispatchCycleResult,
    run_dispatch_cycle,
)
from mcp_coder.workflows.coordinator.dispatch_lock import DispatchLockError, LockHolder
from tests.hub.builders import make_registry, make_snapshot
from tests.hub.conftest import EngineFactory, wait_for
from tests.hub.core.cycles.conftest import (
    CLIENT,
    START,
    FakeClientFactory,
    FakeDispatch,
    _failed,
    _summary,
    bot_messages,
)

BOT_ON: dict[str, Any] = {"launch": {"bot": True}, "repos": {"a": {"bot": True}}}


def _ctx(
    *repos: str, stop: threading.Event | None = None, requested: bool = True
) -> CycleContext:
    """Context of a run over ``repos``; a requested run unless told otherwise."""
    return CycleContext(
        repos=tuple(RepoName(r) for r in repos),
        registry=make_registry(*repos),
        options=HubOptions(),
        settings=Settings({}),
        snapshot=make_snapshot(),
        stop=stop if stop is not None else threading.Event(),
        requested=requested,
    )


def _dispatched_summary(
    n: int, *, failed: bool = False, stopped: bool = False
) -> BotSummary:
    return BotSummary("dispatched", started=n, failed=failed, stopped=stopped)


def _lock_held(owner: str, pid: int | None = None) -> BotSummary:
    return BotSummary("lock_held", detail=owner, pid=pid, since=START)


_messages = bot_messages


def _started(n: int, **kwargs: Any) -> DispatchCycleResult:
    return DispatchCycleResult(started=n, failed=False, **kwargs)


def _skipped(holder: LockHolder | None) -> DispatchCycleResult:
    return DispatchCycleResult(
        started=0, failed=False, lock_skipped=True, holder=holder
    )


# --- dispatch call ---------------------------------------------------------


@pytest.mark.usefixtures("config_errors")
def test_dispatch_gets_the_repos_in_order_and_the_hub_arguments() -> None:
    dispatch = FakeDispatch(_started(2))
    cycle = LaunchBotCycle(dispatch, FakeClientFactory())
    ctx = _ctx("b", "a", "c")
    result = cycle.run(ctx)
    assert len(dispatch.calls) == 1
    args, kwargs = dispatch.calls[0]
    assert args[0] == ["b", "a", "c"]
    assert args[1] is CLIENT
    assert kwargs["force_refresh"] is False
    assert kwargs["log_level"] == "INFO"
    assert kwargs["delay"] == 7
    assert kwargs["stop"] is ctx.stop
    assert kwargs["owner"] == "hub"
    assert kwargs["records"] == []
    assert isinstance(kwargs["records"], list)
    assert _summary(result) == _dispatched_summary(2)
    assert result.global_facts[BOT_SUMMARY].fetched_at is None
    assert result.rate_limit is None
    assert result.log_lines == ()


# --- repo filter -----------------------------------------------------------


def test_repo_with_config_error_is_skipped_and_warned_once(
    config_errors: dict[str, str], bot_log: pytest.LogCaptureFixture
) -> None:
    config_errors["b"] = "no executor"
    dispatch = FakeDispatch()
    cycle = LaunchBotCycle(dispatch, FakeClientFactory())
    cycle.run(_ctx("a", "b", "c"))
    cycle.run(_ctx("a", "b", "c"))
    assert [call[0][0] for call in dispatch.calls] == [["a", "c"], ["a", "c"]]
    warnings = [m for lvl, m in _messages(bot_log) if lvl == logging.WARNING]
    assert warnings == ["bot skips b: no executor"]


def test_no_usable_repo_calls_neither_dispatch_nor_client_factory(
    config_errors: dict[str, str],
) -> None:
    config_errors.update({"a": "x", "b": "y"})
    dispatch = FakeDispatch()
    factory = FakeClientFactory()
    result = LaunchBotCycle(dispatch, factory).run(_ctx("a", "b"))
    assert not dispatch.calls
    assert factory.calls == 0
    assert _summary(result) == BotSummary("no_repos", skipped=(("a", "x"), ("b", "y")))
    assert result.log_lines == ()


# --- summary on every handled path ----------------------------------------


@pytest.mark.usefixtures("config_errors", "clock")
@pytest.mark.parametrize(
    ("outcome", "summary"),
    [
        (_started(3), _dispatched_summary(3)),
        (_started(0), _dispatched_summary(0)),
        (
            DispatchCycleResult(started=1, failed=True),
            _dispatched_summary(1, failed=True),
        ),
        (_started(0, stopped=True), _dispatched_summary(0, stopped=True)),
        (
            DispatchCycleResult(started=2, failed=True, stopped=True),
            _dispatched_summary(2, failed=True, stopped=True),
        ),
        (
            _skipped(LockHolder("coordinator", 12, "2026-01-01T12:00:00+01:00")),
            _lock_held("coordinator", 12),
        ),
        (_skipped(None), _lock_held("unknown holder")),
    ],
)
def test_summary_of_a_returned_dispatch(
    outcome: DispatchCycleResult, summary: BotSummary
) -> None:
    result = LaunchBotCycle(FakeDispatch(outcome), FakeClientFactory()).run(_ctx("a"))
    assert _summary(result) == summary
    assert result.rate_limit is None
    assert result.log_lines == ()


@pytest.mark.usefixtures("config_errors")
def test_failed_dispatch_logs_one_warning(bot_log: pytest.LogCaptureFixture) -> None:
    outcome = DispatchCycleResult(started=0, failed=True)
    LaunchBotCycle(FakeDispatch(outcome), FakeClientFactory()).run(_ctx("a"))
    assert _messages(bot_log) == [
        (logging.WARNING, "bot cycle failed: dispatch stopped after an error"),
        (logging.INFO, "0 started, failed"),
    ]


@pytest.mark.usefixtures("config_errors")
@pytest.mark.parametrize(
    "error",
    [JenkinsError("jenkins down"), DispatchLockError("lock file broken")],
)
def test_handled_dispatch_error_ends_in_failed_summary(error: Exception) -> None:
    result = LaunchBotCycle(FakeDispatch(error), FakeClientFactory()).run(_ctx("a"))
    assert _summary(result) == _failed(str(error))
    assert result.rate_limit is None
    assert result.log_lines == ()


@pytest.mark.usefixtures("config_errors")
def test_value_error_from_client_factory_takes_no_dispatch() -> None:
    dispatch = FakeDispatch()
    factory = FakeClientFactory(ValueError("Jenkins not configured"))
    result = LaunchBotCycle(dispatch, factory).run(_ctx("a"))
    assert not dispatch.calls
    assert _summary(result) == _failed("Jenkins not configured")


@pytest.mark.usefixtures("config_errors")
def test_rate_limit_sets_cycle_result_rate_limit(
    bot_log: pytest.LogCaptureFixture,
) -> None:
    error = GitHubRateLimitError("limit", reset_at=None)
    result = LaunchBotCycle(FakeDispatch(error), FakeClientFactory()).run(_ctx("a"))
    assert result.rate_limit is error
    assert _summary(result) == BotSummary("rate_limited")
    assert result.log_lines == ()
    assert _messages(bot_log) == [(logging.INFO, "rate limited")]


@pytest.mark.usefixtures("config_errors")
def test_unhandled_error_propagates() -> None:
    cycle = LaunchBotCycle(FakeDispatch(RuntimeError("boom")), FakeClientFactory())
    with pytest.raises(RuntimeError, match="boom"):
        cycle.run(_ctx("a"))


# --- engine ----------------------------------------------------------------


@pytest.fixture(name="work_pending")
def fixture_work_pending(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every timer run finds bot work pending."""
    monkeypatch.setattr(launch_bot, "bot_work_pending", lambda *_args: True)


def _bot_engine(
    factory: EngineFactory, dispatch: Any, **overrides: Any
) -> tuple[Any, LaunchBotCycle]:
    cycle = LaunchBotCycle(dispatch, FakeClientFactory())
    values: dict[str, Any] = {"settings": BOT_ON, "repos": make_registry("a")}
    values.update(overrides)
    return factory(cycles=[cycle], **values), cycle


@pytest.mark.usefixtures("config_errors", "work_pending")
def test_engine_runs_the_cycle_with_the_bot_toggles_on(
    engine_factory: EngineFactory,
) -> None:
    dispatch = FakeDispatch()
    engine, _ = _bot_engine(engine_factory, dispatch)
    engine.start()
    wait_for(lambda: len(dispatch.calls) == 1)
    assert dispatch.calls[0][0][0] == ["a"]


@pytest.mark.usefixtures("config_errors", "work_pending")
def test_no_launch_never_dispatches_and_keeps_hub_json(
    engine_factory: EngineFactory, tmp_path: Path
) -> None:
    dispatch = FakeDispatch()
    engine, _ = _bot_engine(
        engine_factory, dispatch, options=HubOptions(no_launch=True)
    )
    path = tmp_path / "hub0.json"
    before = path.read_text(encoding="utf-8")
    engine.start()
    engine.tick()
    engine.stop()
    assert not dispatch.calls
    assert path.read_text(encoding="utf-8") == before


@pytest.mark.usefixtures("config_errors", "work_pending")
def test_launch_bot_off_sets_the_stop_event_the_dispatch_sees(
    engine_factory: EngineFactory,
) -> None:
    entered = threading.Event()
    seen: list[bool] = []

    def dispatch(*_args: Any, **kwargs: Any) -> DispatchCycleResult:
        stop: threading.Event = kwargs["stop"]
        entered.set()
        seen.append(stop.wait(5))
        return _started(0, stopped=True)

    engine, _ = _bot_engine(engine_factory, dispatch)
    engine.start()
    assert entered.wait(5)
    engine.settings.update("launch.bot", lambda _old: False)
    wait_for(lambda: bool(seen))
    assert seen == [True]


@pytest.mark.usefixtures("config_errors", "work_pending")
def test_engine_stop_waits_for_the_running_dispatch(
    engine_factory: EngineFactory,
) -> None:
    entered = threading.Event()
    finished = threading.Event()

    def dispatch(*_args: Any, **kwargs: Any) -> DispatchCycleResult:
        entered.set()
        kwargs["stop"].wait(5)
        finished.set()
        return _started(0, stopped=True)

    engine, _ = _bot_engine(engine_factory, dispatch)
    engine.start()
    assert entered.wait(5)
    engine.stop()
    assert finished.is_set()


# --- registration ----------------------------------------------------------


def test_cycles_registers_one_launch_bot_cycle_with_the_real_wiring(
    bot_wiring: list[tuple[Any, Any]],
) -> None:
    bots = [c for c in CYCLES if isinstance(c, LaunchBotCycle)]
    assert len(bots) == 1
    cycle = bots[0]
    assert cycle.name == CYCLE_NAME == "launch_bot"
    assert cycle.toggle == "bot"
    assert cycle.cost == "github"
    assert cycle.interval == timedelta(minutes=1)
    assert len(bot_wiring) == 1
    dispatch, client_factory = bot_wiring[0]
    assert dispatch is run_dispatch_cycle
    assert client_factory is create_jenkins_client
