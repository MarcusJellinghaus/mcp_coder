"""Tests for the ``launch_bot`` cycle's outcome line, skipped repos and lock streak."""

from __future__ import annotations

import dataclasses
import logging
import threading
from datetime import timedelta
from typing import Any

import pytest

from mcp_coder.hub.core.cycles import launch_bot
from mcp_coder.hub.core.cycles.base import CycleContext, cycle_repos
from mcp_coder.hub.core.cycles.bot_config import BotConfigProblem
from mcp_coder.hub.core.cycles.bot_summary import (
    BOT_SUMMARY,
    BotSummary,
    outcome_line,
)
from mcp_coder.hub.core.cycles.launch_bot import (
    LaunchBotCycle,
)
from mcp_coder.hub.core.model import RepoName
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.repos import RepoRegistry
from mcp_coder.hub.core.results import CycleResult
from mcp_coder.hub.core.settings import Settings
from mcp_coder.jenkins_operations.client_base import JenkinsError
from mcp_coder.workflows.coordinator.cycle import DispatchCycleResult
from mcp_coder.workflows.coordinator.dispatch_lock import LockHolder
from tests.hub.builders import make_registry, make_repo_ref, make_snapshot
from tests.hub.core.cycles.conftest import (
    START,
    Clock,
    FakeClientFactory,
    FakeDispatch,
    bot_messages,
)

BAD_MESSAGE = "coordinator.repos.bad: broken"


def _ctx(*repos: str) -> CycleContext:
    """Requested run over ``repos`` with default settings."""
    return CycleContext(
        repos=tuple(RepoName(r) for r in repos),
        registry=make_registry(*repos),
        options=HubOptions(),
        settings=Settings({}),
        snapshot=make_snapshot(),
        stop=threading.Event(),
        requested=True,
    )


def _summary(result: CycleResult) -> Any:
    return result.global_facts[BOT_SUMMARY].value


def _started(n: int, **kwargs: Any) -> DispatchCycleResult:
    return DispatchCycleResult(started=n, failed=False, **kwargs)


def _skipped(holder: LockHolder | None) -> DispatchCycleResult:
    return DispatchCycleResult(
        started=0, failed=False, lock_skipped=True, holder=holder
    )


# --- outcome_line ----------------------------------------------------------


@pytest.mark.parametrize(
    ("summary", "level", "text"),
    [
        (BotSummary("dispatched", started=2), logging.INFO, "started 2"),
        (BotSummary("dispatched"), logging.INFO, "0 started"),
        (
            BotSummary("dispatched", started=1, failed=True, stopped=True),
            logging.INFO,
            "started 1, failed, stopped",
        ),
        (
            BotSummary("lock_held", detail="coordinator", pid=7, since=START),
            logging.INFO,
            "lock held by coordinator",
        ),
        (BotSummary("rate_limited"), logging.INFO, "rate limited"),
        (BotSummary("no_repos"), logging.INFO, "no usable repo"),
        (BotSummary("failed", detail="down"), logging.WARNING, "failed: down"),
    ],
)
def test_outcome_line(summary: BotSummary, level: int, text: str) -> None:
    assert outcome_line(summary) == (level, text)


# --- one change-only outcome line -----------------------------------------


@pytest.mark.usefixtures("config_errors")
def test_same_outcome_logs_once(bot_log: pytest.LogCaptureFixture) -> None:
    cycle = LaunchBotCycle(FakeDispatch(_started(0), _started(0)), FakeClientFactory())
    cycle.run(_ctx("a"))
    cycle.run(_ctx("a"))
    assert bot_messages(bot_log) == [(logging.INFO, "0 started")]


@pytest.mark.usefixtures("config_errors")
def test_each_changed_outcome_logs_one_line(bot_log: pytest.LogCaptureFixture) -> None:
    dispatch = FakeDispatch(
        _started(0),
        _skipped(LockHolder("coordinator", 1, "t1")),
        _skipped(LockHolder("coordinator", 2, "t2")),  # new pid only: no line
        _started(2),
    )
    cycle = LaunchBotCycle(dispatch, FakeClientFactory())
    for _ in range(4):
        cycle.run(_ctx("a"))
    assert bot_messages(bot_log) == [
        (logging.INFO, "0 started"),
        (logging.INFO, "lock held by coordinator"),
        (logging.INFO, "started 2"),
    ]


@pytest.mark.usefixtures("config_errors")
def test_failed_outcome_is_a_warning_and_recovery_is_the_next_outcome(
    bot_log: pytest.LogCaptureFixture,
) -> None:
    dispatch = FakeDispatch(
        JenkinsError("down"),
        JenkinsError("down"),
        JenkinsError("unauthorised"),
        _started(1),
        _skipped(None),
        _started(1),
    )
    cycle = LaunchBotCycle(dispatch, FakeClientFactory())
    for _ in range(6):
        cycle.run(_ctx("a"))
    messages = bot_messages(bot_log)
    assert messages == [
        (logging.WARNING, "failed: down"),
        (logging.WARNING, "failed: unauthorised"),
        (logging.INFO, "started 1"),
        (logging.INFO, "lock held by unknown holder"),
        (logging.INFO, "started 1"),
    ]
    texts = [text for _level, text in messages]
    assert "dispatch lock free again" not in texts
    assert "bot cycle running again" not in texts


def test_no_usable_repo_is_an_outcome_between_two_lock_skips(
    config_errors: dict[str, str], bot_log: pytest.LogCaptureFixture
) -> None:
    holder = LockHolder("coordinator", 1, "t1")
    cycle = LaunchBotCycle(
        FakeDispatch(_skipped(holder), _skipped(holder)), FakeClientFactory()
    )
    cycle.run(_ctx("a"))
    config_errors["a"] = "no executor"
    assert _summary(cycle.run(_ctx("a"))) == BotSummary(
        "no_repos", skipped=(("a", "no executor"),)
    )
    del config_errors["a"]
    cycle.run(_ctx("a"))
    assert bot_messages(bot_log) == [
        (logging.INFO, "lock held by coordinator"),
        (logging.WARNING, "bot skips a: no executor"),
        (logging.INFO, "no usable repo"),
        (logging.INFO, "lock held by coordinator"),
    ]


# --- skipped repos (config) -----------------------------------------------


def _registry(bad_job_path: str | None) -> RepoRegistry:
    """``bad`` (job path as given) and ``good`` (job path set), in that order."""
    bad = dataclasses.replace(make_repo_ref("bad", 0), executor_job_path=bad_job_path)
    good = dataclasses.replace(make_repo_ref("good", 1), executor_job_path="F/good")
    return RepoRegistry(refs=(bad, good))


def _scoped_ctx(registry: RepoRegistry, settings: Settings) -> CycleContext:
    """Requested run over ``cycle_repos("bot", …)``, as the engine builds it."""
    return CycleContext(
        repos=cycle_repos("bot", registry, settings, HubOptions()),
        registry=registry,
        options=HubOptions(),
        settings=settings,
        snapshot=make_snapshot(),
        stop=threading.Event(),
        requested=True,
    )


@pytest.fixture(name="bad_problem")
def fixture_bad_problem(
    monkeypatch: pytest.MonkeyPatch,
) -> dict[str, BotConfigProblem]:
    """Scripted ``bot_config_problem``: per repo name, None when absent."""
    problems: dict[str, BotConfigProblem] = {}
    monkeypatch.setattr(launch_bot, "get_dispatch_delay_seconds", lambda: 7)
    monkeypatch.setattr(launch_bot, "bot_config_problem", problems.get)
    return problems


@pytest.mark.parametrize(
    ("job_path", "settings"),
    [
        (None, {"launch": {"bot": True}, "repos": {"bad": {"bot": True}}}),
        ("F/bad", {"launch": {"bot": True}}),
    ],
    ids=["no-job-path-bot-saved-true", "invalid-section-default-settings"],
)
def test_failing_repo_in_the_bot_set_is_skipped_and_warned_once(
    bad_problem: dict[str, BotConfigProblem],
    bot_log: pytest.LogCaptureFixture,
    job_path: str | None,
    settings: dict[str, Any],
) -> None:
    bad_problem["bad"] = BotConfigProblem(job_path is None, BAD_MESSAGE)
    ctx = _scoped_ctx(_registry(job_path), Settings(settings))
    assert ctx.repos == ("bad", "good")
    dispatch = FakeDispatch(_started(0), _started(0))
    cycle = LaunchBotCycle(dispatch, FakeClientFactory())
    first = _summary(cycle.run(ctx))
    second = _summary(cycle.run(ctx))
    assert first.skipped == second.skipped == (("bad", BAD_MESSAGE),)
    assert [call[0][0] for call in dispatch.calls] == [["good"], ["good"]]
    warnings = [m for lvl, m in bot_messages(bot_log) if lvl == logging.WARNING]
    assert warnings == [f"bot skips bad: {BAD_MESSAGE}"]


@pytest.mark.parametrize(
    ("job_path", "settings"),
    [
        ("F/bad", {"launch": {"bot": True}, "repos": {"bad": {"bot": False}}}),
        (None, {"launch": {"bot": True}}),
    ],
    ids=["invalid-section-bot-saved-false", "no-job-path-default-settings"],
)
def test_repo_outside_the_bot_set_is_not_counted(
    bad_problem: dict[str, BotConfigProblem],
    bot_log: pytest.LogCaptureFixture,
    job_path: str | None,
    settings: dict[str, Any],
) -> None:
    bad_problem["bad"] = BotConfigProblem(job_path is None, BAD_MESSAGE)
    ctx = _scoped_ctx(_registry(job_path), Settings(settings))
    assert ctx.repos == ("good",)
    dispatch = FakeDispatch(_started(0))
    result = LaunchBotCycle(dispatch, FakeClientFactory()).run(ctx)
    assert _summary(result).skipped == ()
    assert [call[0][0] for call in dispatch.calls] == [["good"]]
    assert not [m for lvl, m in bot_messages(bot_log) if lvl == logging.WARNING]


# --- lock pid / since ------------------------------------------------------


@pytest.mark.usefixtures("config_errors")
def test_lock_since_is_the_first_skipped_run_and_a_dispatch_resets_it(
    clock: Clock,
) -> None:
    dispatch = FakeDispatch(
        _skipped(LockHolder("coordinator", 1, "t1")),
        _skipped(LockHolder("coordinator", 2, "t2")),
        _started(0),
        _skipped(None),
    )
    cycle = LaunchBotCycle(dispatch, FakeClientFactory())
    first = _summary(cycle.run(_ctx("a")))
    clock.now = START + timedelta(minutes=1)
    second = _summary(cycle.run(_ctx("a")))
    clock.now = START + timedelta(minutes=2)
    cycle.run(_ctx("a"))
    clock.now = START + timedelta(minutes=3)
    fourth = _summary(cycle.run(_ctx("a")))
    assert (first.pid, first.since) == (1, START)
    assert (second.pid, second.since) == (2, START)
    assert (fourth.pid, fourth.since) == (None, START + timedelta(minutes=3))
