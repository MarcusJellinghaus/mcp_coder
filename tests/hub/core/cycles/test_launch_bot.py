"""Tests for the ``launch_bot`` cycle: repo filter, dispatch call, errors, summary."""

from __future__ import annotations

import logging
import threading
from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.hub.core.cycles import CYCLES, launch_bot
from mcp_coder.hub.core.cycles.base import CycleContext
from mcp_coder.hub.core.cycles.launch_bot import (
    BOT_SUMMARY,
    CYCLE_NAME,
    LaunchBotCycle,
    bot_config_error,
)
from mcp_coder.hub.core.model import RepoName
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.results import CycleResult
from mcp_coder.hub.core.settings import Settings
from mcp_coder.jenkins_operations.client import JenkinsError, create_jenkins_client
from mcp_coder.mcp_workspace_github import GitHubRateLimitError
from mcp_coder.workflows.coordinator.cycle import (
    DispatchCycleResult,
    run_dispatch_cycle,
)
from mcp_coder.workflows.coordinator.dispatch_lock import DispatchLockError, LockHolder
from tests.hub.conftest import EngineFactory, make_registry, make_snapshot, wait_for

LOGGER = "mcp_coder.hub.bot"
CLIENT = object()
BOT_ON: dict[str, Any] = {"launch": {"bot": True}, "repos": {"a": {"bot": True}}}


class FakeDispatch:
    """Records each call; returns or raises the scripted outcomes in order."""

    def __init__(self, *outcomes: DispatchCycleResult | Exception) -> None:
        self.outcomes = list(outcomes)
        self.calls: list[tuple[tuple[Any, ...], dict[str, Any]]] = []

    def __call__(self, *args: Any, **kwargs: Any) -> DispatchCycleResult:
        self.calls.append((args, kwargs))
        outcome = (
            self.outcomes.pop(0)
            if self.outcomes
            else DispatchCycleResult(started=0, failed=False)
        )
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


class FakeClientFactory:
    """Returns ``CLIENT`` or raises ``error``; counts the calls."""

    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.calls = 0

    def __call__(self) -> Any:
        self.calls += 1
        if self.error is not None:
            raise self.error
        return CLIENT


@pytest.fixture(name="config_errors")
def fixture_config_errors(monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    """Per-repo scripted ``validate_repo_config`` errors; delay is 7 s."""
    errors: dict[str, str] = {}

    def load(repo: str) -> dict[str, Any]:
        return {"repo": repo}

    def validate(repo: str, config: dict[str, Any]) -> None:
        assert config == {"repo": repo}
        if repo in errors:
            raise ValueError(errors[repo])

    monkeypatch.setattr(launch_bot, "load_repo_config", load)
    monkeypatch.setattr(launch_bot, "validate_repo_config", validate)
    monkeypatch.setattr(launch_bot, "get_dispatch_delay_seconds", lambda: 7)
    return errors


@pytest.fixture(name="bot_log")
def fixture_bot_log(
    caplog: pytest.LogCaptureFixture,
) -> Iterator[pytest.LogCaptureFixture]:
    """Capture ``mcp_coder.hub.bot`` at INFO; the level is restored after."""
    logger = logging.getLogger(LOGGER)
    old = logger.level
    caplog.set_level(logging.INFO, logger=LOGGER)
    yield caplog
    logger.setLevel(old)


def _ctx(*repos: str, stop: threading.Event | None = None) -> CycleContext:
    return CycleContext(
        repos=tuple(RepoName(r) for r in repos),
        registry=make_registry(*repos),
        options=HubOptions(),
        settings=Settings({}),
        snapshot=make_snapshot(),
        stop=stop if stop is not None else threading.Event(),
    )


def _summary(result: CycleResult) -> Any:
    return result.global_facts[BOT_SUMMARY].value


def _messages(log: pytest.LogCaptureFixture) -> list[tuple[int, str]]:
    return [(r.levelno, r.getMessage()) for r in log.records if r.name == LOGGER]


def _started(n: int, **kwargs: Any) -> DispatchCycleResult:
    return DispatchCycleResult(started=n, failed=False, **kwargs)


def _skipped(holder: LockHolder | None) -> DispatchCycleResult:
    return DispatchCycleResult(
        started=0, failed=False, lock_skipped=True, holder=holder
    )


# --- bot_config_error ------------------------------------------------------


def test_bot_config_error_returns_the_validation_message(
    config_errors: dict[str, str],
) -> None:
    config_errors["b"] = "missing executor_job_path"
    assert bot_config_error(RepoName("a")) is None
    assert bot_config_error(RepoName("b")) == "missing executor_job_path"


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
    assert _summary(result) == "2 started"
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
    assert _summary(result) == "no repo with executor settings"
    assert result.log_lines == ()


# --- summary on every handled path ----------------------------------------


@pytest.mark.usefixtures("config_errors")
@pytest.mark.parametrize(
    ("outcome", "summary"),
    [
        (_started(3), "3 started"),
        (DispatchCycleResult(started=1, failed=True), "1 started, failed"),
        (_started(0, stopped=True), "0 started, stopped"),
        (
            DispatchCycleResult(started=2, failed=True, stopped=True),
            "2 started, failed, stopped",
        ),
        (
            _skipped(LockHolder("coordinator", 12, "2026-01-01T12:00:00+01:00")),
            "lock held by coordinator",
        ),
        (_skipped(None), "lock held by unknown holder"),
    ],
)
def test_summary_of_a_returned_dispatch(
    outcome: DispatchCycleResult, summary: str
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
        (logging.WARNING, "bot cycle failed: dispatch stopped after an error")
    ]


@pytest.mark.usefixtures("config_errors")
@pytest.mark.parametrize(
    "error",
    [JenkinsError("jenkins down"), DispatchLockError("lock file broken")],
)
def test_handled_dispatch_error_ends_in_failed_summary(error: Exception) -> None:
    result = LaunchBotCycle(FakeDispatch(error), FakeClientFactory()).run(_ctx("a"))
    assert _summary(result) == f"failed: {error}"
    assert result.rate_limit is None
    assert result.log_lines == ()


@pytest.mark.usefixtures("config_errors")
def test_value_error_from_client_factory_takes_no_dispatch() -> None:
    dispatch = FakeDispatch()
    factory = FakeClientFactory(ValueError("Jenkins not configured"))
    result = LaunchBotCycle(dispatch, factory).run(_ctx("a"))
    assert not dispatch.calls
    assert _summary(result) == "failed: Jenkins not configured"


@pytest.mark.usefixtures("config_errors")
def test_rate_limit_sets_cycle_result_rate_limit(
    bot_log: pytest.LogCaptureFixture,
) -> None:
    error = GitHubRateLimitError("limit", reset_at=None)
    result = LaunchBotCycle(FakeDispatch(error), FakeClientFactory()).run(_ctx("a"))
    assert result.rate_limit is error
    assert _summary(result) == "rate limited"
    assert result.log_lines == ()
    assert not _messages(bot_log)


@pytest.mark.usefixtures("config_errors")
def test_unhandled_error_propagates() -> None:
    cycle = LaunchBotCycle(FakeDispatch(RuntimeError("boom")), FakeClientFactory())
    with pytest.raises(RuntimeError, match="boom"):
        cycle.run(_ctx("a"))


# --- lock-skip lines -------------------------------------------------------


@pytest.mark.usefixtures("config_errors")
def test_lock_skip_lines_only_on_change(bot_log: pytest.LogCaptureFixture) -> None:
    dispatch = FakeDispatch(
        _skipped(LockHolder("coordinator", 1, "t1")),
        _skipped(LockHolder("coordinator", 2, "t2")),  # pid/started only: no line
        _skipped(LockHolder("hub", 3, "t3")),
        _skipped(None),
        _started(1),
        _started(0),
    )
    cycle = LaunchBotCycle(dispatch, FakeClientFactory())
    summaries = [_summary(cycle.run(_ctx("a"))) for _ in range(6)]
    assert summaries == [
        "lock held by coordinator",
        "lock held by coordinator",
        "lock held by hub",
        "lock held by unknown holder",
        "1 started",
        "0 started",
    ]
    assert _messages(bot_log) == [
        (logging.INFO, "lock held by coordinator"),
        (logging.INFO, "lock held by hub"),
        (logging.INFO, "lock held by unknown holder"),
        (logging.INFO, "dispatch lock free again"),
    ]


# --- handled-error lines ---------------------------------------------------


@pytest.mark.usefixtures("config_errors")
def test_handled_error_lines_only_on_change(bot_log: pytest.LogCaptureFixture) -> None:
    dispatch = FakeDispatch(
        JenkinsError("down"),
        JenkinsError("down"),
        JenkinsError("unauthorised"),
        _started(1),
        _started(1),
    )
    cycle = LaunchBotCycle(dispatch, FakeClientFactory())
    summaries = [_summary(cycle.run(_ctx("a"))) for _ in range(5)]
    assert summaries == [
        "failed: down",
        "failed: down",
        "failed: unauthorised",
        "1 started",
        "1 started",
    ]
    assert _messages(bot_log) == [
        (logging.WARNING, "bot cycle failed: down"),
        (logging.WARNING, "bot cycle failed: unauthorised"),
        (logging.INFO, "bot cycle running again"),
    ]


# --- engine ----------------------------------------------------------------


def _bot_engine(
    factory: EngineFactory, dispatch: Any, **overrides: Any
) -> tuple[Any, LaunchBotCycle]:
    cycle = LaunchBotCycle(dispatch, FakeClientFactory())
    values: dict[str, Any] = {"settings": BOT_ON, "repos": make_registry("a")}
    values.update(overrides)
    return factory(cycles=[cycle], **values), cycle


@pytest.mark.usefixtures("config_errors")
def test_engine_runs_the_cycle_with_the_bot_toggles_on(
    engine_factory: EngineFactory,
) -> None:
    dispatch = FakeDispatch()
    engine, _ = _bot_engine(engine_factory, dispatch)
    engine.start()
    wait_for(lambda: len(dispatch.calls) == 1)
    assert dispatch.calls[0][0][0] == ["a"]


@pytest.mark.usefixtures("config_errors")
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


@pytest.mark.usefixtures("config_errors")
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


@pytest.mark.usefixtures("config_errors")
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
    assert len(CYCLES) == 1
    cycle = CYCLES[0]
    assert isinstance(cycle, LaunchBotCycle)
    assert cycle.name == CYCLE_NAME == "launch_bot"
    assert cycle.toggle == "bot"
    assert cycle.cost == "github"
    assert cycle.interval == timedelta(minutes=1)
    assert len(bot_wiring) == 1
    dispatch, client_factory = bot_wiring[0]
    assert dispatch is run_dispatch_cycle
    assert client_factory is create_jenkins_client
