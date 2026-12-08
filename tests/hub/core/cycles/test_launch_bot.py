"""Tests for the ``launch_bot`` cycle: repo filter, dispatch call, errors, summary,
record log lines and replacement issues."""

from __future__ import annotations

import logging
import threading
from collections.abc import Iterator, Mapping, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.hub.core.cycles import CYCLES, launch_bot
from mcp_coder.hub.core.cycles.base import CycleContext
from mcp_coder.hub.core.cycles.launch_bot import (
    BOT_SUMMARY,
    CYCLE_NAME,
    BotSummary,
    LaunchBotCycle,
    bot_config_error,
)
from mcp_coder.hub.core.model import Fact, IssueKey, RepoName, RepoState
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.repos import RepoRegistry
from mcp_coder.hub.core.results import CycleResult, SourceResult
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.state import EngineState
from mcp_coder.jenkins_operations.client import JenkinsError, create_jenkins_client
from mcp_coder.mcp_workspace_github import GitHubRateLimitError, IssueData
from mcp_coder.workflows.coordinator.core import DispatchResult
from mcp_coder.workflows.coordinator.cycle import (
    DispatchCycleResult,
    DispatchRecord,
    run_dispatch_cycle,
)
from mcp_coder.workflows.coordinator.dispatch_lock import DispatchLockError, LockHolder
from tests.hub.conftest import (
    EngineFactory,
    make_issue,
    make_registry,
    make_snapshot,
    wait_for,
)

LOGGER = "mcp_coder.hub.bot"
CLIENT = object()
BOT_ON: dict[str, Any] = {"launch": {"bot": True}, "repos": {"a": {"bot": True}}}


class FakeDispatch:
    """Records each call; returns or raises the scripted outcomes in order.

    Each call first appends ``records`` to the call's ``records`` list.
    """

    def __init__(
        self,
        *outcomes: DispatchCycleResult | Exception,
        records: Sequence[DispatchRecord] = (),
    ) -> None:
        self.outcomes = list(outcomes)
        self.records = list(records)
        self.calls: list[tuple[tuple[Any, ...], dict[str, Any]]] = []

    def __call__(self, *args: Any, **kwargs: Any) -> DispatchCycleResult:
        self.calls.append((args, kwargs))
        kwargs["records"].extend(self.records)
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


def _dispatched_summary(
    n: int, *, failed: bool = False, stopped: bool = False
) -> BotSummary:
    return BotSummary("dispatched", started=n, failed=failed, stopped=stopped)


def _lock_held(owner: str) -> BotSummary:
    return BotSummary("lock_held", detail=owner)


def _failed(detail: str) -> BotSummary:
    return BotSummary("failed", detail=detail)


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
    assert _summary(result) == BotSummary("no_repos")
    assert result.log_lines == ()


# --- summary on every handled path ----------------------------------------


@pytest.mark.usefixtures("config_errors")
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
            _lock_held("coordinator"),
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
        (logging.WARNING, "bot cycle failed: dispatch stopped after an error")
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
        _lock_held("coordinator"),
        _lock_held("coordinator"),
        _lock_held("hub"),
        _lock_held("unknown holder"),
        _dispatched_summary(1),
        _dispatched_summary(0),
    ]
    assert _messages(bot_log) == [
        (logging.INFO, "lock held by coordinator"),
        (logging.INFO, "lock held by hub"),
        (logging.INFO, "lock held by unknown holder"),
        (logging.INFO, "dispatch lock free again"),
    ]


def test_no_usable_repo_run_ends_the_lock_skip_line(
    config_errors: dict[str, str], bot_log: pytest.LogCaptureFixture
) -> None:
    holder = LockHolder("coordinator", 1, "t1")
    dispatch = FakeDispatch(_skipped(holder), _skipped(holder))
    cycle = LaunchBotCycle(dispatch, FakeClientFactory())
    cycle.run(_ctx("a"))
    config_errors["a"] = "no executor"
    assert _summary(cycle.run(_ctx("a"))) == BotSummary("no_repos")
    del config_errors["a"]
    assert _summary(cycle.run(_ctx("a"))) == _lock_held("coordinator")
    assert _messages(bot_log) == [
        (logging.INFO, "lock held by coordinator"),
        (logging.WARNING, "bot skips a: no executor"),
        (logging.INFO, "dispatch lock free again"),
        (logging.INFO, "lock held by coordinator"),
    ]


def test_no_usable_repo_run_ends_the_error_line(
    config_errors: dict[str, str], bot_log: pytest.LogCaptureFixture
) -> None:
    dispatch = FakeDispatch(JenkinsError("down"), JenkinsError("down"))
    cycle = LaunchBotCycle(dispatch, FakeClientFactory())
    cycle.run(_ctx("a"))
    config_errors["a"] = "no executor"
    cycle.run(_ctx("a"))
    del config_errors["a"]
    cycle.run(_ctx("a"))
    assert _messages(bot_log) == [
        (logging.WARNING, "bot cycle failed: down"),
        (logging.WARNING, "bot skips a: no executor"),
        (logging.INFO, "bot cycle running again"),
        (logging.WARNING, "bot cycle failed: down"),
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
        _failed("down"),
        _failed("down"),
        _failed("unauthorised"),
        _dispatched_summary(1),
        _dispatched_summary(1),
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


# --- records: log lines and replacement issues ----------------------------

EARLIER = datetime(2026, 1, 1, 11, 0, tzinfo=UTC)
LATER = EARLIER + timedelta(minutes=5)
S01B = "status-01b:analysed-awaiting-blocker"
S02 = "status-02:awaiting-planning"
S03 = "status-03:planning"
S04 = "status-04:plan-review"
LABELS_PATH = object()
LABELS_CONFIG: dict[str, Any] = {
    "workflow_labels": [
        {
            "name": "status-01:created",
            "promotes_to": S02,
            "promotes_to_when_blocked": S01B,
        },
        {"name": S04, "promotes_to": "status-05:plan-ready"},
    ],
}


class LabelsConfig:
    """Counts the labels config loads."""

    def __init__(self) -> None:
        self.loads = 0

    def load(self, path: Any) -> dict[str, Any]:
        """Return ``LABELS_CONFIG`` for ``LABELS_PATH``."""
        assert path is LABELS_PATH
        self.loads += 1
        return LABELS_CONFIG


@pytest.fixture(name="labels_config")
def fixture_labels_config(monkeypatch: pytest.MonkeyPatch) -> LabelsConfig:
    """Labels config: ``status-01`` promotes to ``status-02``, blocked ``status-01b``."""
    labels = LabelsConfig()
    monkeypatch.setattr(launch_bot, "get_labels_config_path", lambda: LABELS_PATH)
    monkeypatch.setattr(launch_bot, "load_labels_config", labels.load)
    return labels


def _key(n: int) -> IssueKey:
    return ("owner/a", n)


def _issue(n: int, *labels: str) -> IssueData:
    return make_issue(n, repo="owner/a", labels=labels)


def _dispatched(
    n: int, result: DispatchResult = DispatchResult.STARTED
) -> DispatchRecord:
    return DispatchRecord("dispatch", "owner/a", n, result)


def _parked(n: int) -> DispatchRecord:
    return DispatchRecord("park", "owner/a", n, None)


def _issue_ctx(
    issues: Mapping[IssueKey, IssueData], repos: Sequence[str] = ("a",)
) -> CycleContext:
    return CycleContext(
        repos=tuple(RepoName(r) for r in repos),
        registry=make_registry(*repos),
        options=HubOptions(),
        settings=Settings({}),
        snapshot=make_snapshot(
            issues=dict(issues),
            repos={RepoName("a"): RepoState(last_fetched=EARLIER)},
        ),
        stop=threading.Event(),
    )


def _run(
    records: Sequence[DispatchRecord],
    issues: Mapping[IssueKey, IssueData],
    *outcomes: DispatchCycleResult | Exception,
    repos: Sequence[str] = ("a",),
) -> CycleResult:
    dispatch = FakeDispatch(*outcomes, records=records)
    return LaunchBotCycle(dispatch, FakeClientFactory()).run(_issue_ctx(issues, repos))


def _labels(result: CycleResult, n: int) -> list[str]:
    value = result.issues[_key(n)].value
    assert value is not None
    return value["labels"]


@pytest.mark.usefixtures("config_errors")
def test_started_replaces_the_label_without_touching_the_snapshot(
    labels_config: LabelsConfig,
) -> None:
    issue = _issue(1, "bug", S02)
    labels_before = issue["labels"]
    issues = {_key(1): issue}
    result = _run([_dispatched(1)], issues)
    fact = result.issues[_key(1)]
    assert _labels(result, 1) == ["bug", S03]
    assert fact.value is not issue
    assert fact.fetched_at == EARLIER
    assert issues == {_key(1): issue}
    assert issue["labels"] is labels_before
    assert labels_before == ["bug", S02]
    assert labels_config.loads == 0


@pytest.mark.usefixtures("config_errors")
@pytest.mark.parametrize(
    ("dispatch_result", "labels"),
    [
        (DispatchResult.NOT_STARTED, [S03]),
        (DispatchResult.STARTED_LABEL_RATE_LIMITED, None),
    ],
)
def test_other_dispatch_results(
    dispatch_result: DispatchResult, labels: list[str] | None
) -> None:
    result = _run([_dispatched(1, dispatch_result)], {_key(1): _issue(1, S02)})
    if labels is None:
        assert result.issues == {}
    else:
        assert _labels(result, 1) == labels


@pytest.mark.usefixtures("config_errors")
def test_park_record_swaps_the_promotion_target_for_its_blocked_label(
    labels_config: LabelsConfig,
) -> None:
    result = _run([_parked(4)], {_key(4): _issue(4, "bug", S02)})
    assert _labels(result, 4) == ["bug", S01B]
    assert result.issues[_key(4)].fetched_at == EARLIER
    assert labels_config.loads == 1


@pytest.mark.usefixtures("config_errors", "labels_config")
def test_park_then_dispatch_of_one_issue_apply_in_sequence(
    bot_log: pytest.LogCaptureFixture,
) -> None:
    result = _run([_parked(1), _dispatched(1)], {_key(1): _issue(1, S02)})
    assert _labels(result, 1) == [S01B]
    assert _messages(bot_log) == [
        (logging.INFO, f"owner/a#1 parked: {S01B}"),
        (logging.INFO, "owner/a#1 started"),
    ]


@pytest.mark.usefixtures("config_errors", "labels_config")
def test_unknown_issue_or_label_gets_no_replacement_but_a_line(
    bot_log: pytest.LogCaptureFixture,
) -> None:
    records = [_dispatched(9), _parked(9), _dispatched(2), _parked(2)]
    result = _run(records, {_key(2): _issue(2, S04)})
    assert result.issues == {}
    assert _messages(bot_log) == [
        (logging.INFO, "owner/a#9 started"),
        (logging.INFO, "owner/a#9 parked"),
        (logging.INFO, "owner/a#2 started"),
        (logging.INFO, "owner/a#2 parked"),
    ]


@pytest.mark.usefixtures("config_errors", "labels_config")
def test_record_lines_text_and_level(bot_log: pytest.LogCaptureFixture) -> None:
    records = [
        _dispatched(1),
        _dispatched(2, DispatchResult.NOT_STARTED),
        _dispatched(3, DispatchResult.STARTED_LABEL_RATE_LIMITED),
        _parked(4),
    ]
    issues = {_key(n): _issue(n, S02) for n in (1, 2, 3, 4)}
    _run(records, issues)
    assert _messages(bot_log) == [
        (logging.INFO, "owner/a#1 started: create-plan"),
        (logging.WARNING, "owner/a#2 not_started: create-plan"),
        (logging.WARNING, "owner/a#3 started_label_rate_limited: create-plan"),
        (logging.INFO, f"owner/a#4 parked: {S01B}"),
    ]


@pytest.mark.usefixtures("config_errors")
def test_raising_dispatch_still_logs_the_collected_records(
    bot_log: pytest.LogCaptureFixture,
) -> None:
    with pytest.raises(RuntimeError, match="boom"):
        _run([_dispatched(1)], {_key(1): _issue(1, S02)}, RuntimeError("boom"))
    assert _messages(bot_log) == [(logging.INFO, "owner/a#1 started: create-plan")]


@pytest.mark.usefixtures("config_errors")
def test_rate_limit_after_a_record_keeps_the_replacement() -> None:
    error = GitHubRateLimitError("limit", reset_at=None)
    result = _run([_dispatched(1)], {_key(1): _issue(1, S02)}, error)
    assert result.rate_limit is error
    assert _summary(result) == BotSummary("rate_limited")
    assert _labels(result, 1) == [S03]


@pytest.mark.usefixtures("config_errors", "labels_config")
@pytest.mark.parametrize(
    ("records", "repos", "expected"),
    [
        ([_dispatched(1)], ("a",), {1: [S03]}),
        ([_parked(1), _parked(2)], ("a", "b"), {1: [S01B], 2: [S01B]}),
    ],
    ids=["dispatch-then-recheck-error", "park-then-capacity-error-of-b"],
)
def test_jenkins_error_after_records_keeps_the_replacements(
    records: list[DispatchRecord],
    repos: tuple[str, ...],
    expected: dict[int, list[str]],
) -> None:
    issues = {_key(n): _issue(n, S02) for n in (1, 2)}
    result = _run(records, issues, JenkinsError("down"), repos=repos)
    assert _summary(result) == _failed("down")
    assert {key[1] for key in result.issues} == set(expected)
    for n, labels in expected.items():
        assert _labels(result, n) == labels


@pytest.mark.usefixtures("config_errors")
def test_replacement_merges_and_the_next_poll_wins() -> None:
    registry: RepoRegistry = make_registry("a")
    state = EngineState(sources=["issue_cache"], cycles=[CYCLE_NAME])
    polled = SourceResult(issues={_key(1): Fact(_issue(1, S02), EARLIER)})
    state.merge("issue_cache", polled, registry=registry, replace_globals=False)
    result = _run([_dispatched(1)], {_key(1): _issue(1, S02)})
    state.merge(CYCLE_NAME, result, registry=registry, replace_globals=True)
    merged = state.view().issues[_key(1)].value
    assert merged is not None and merged["labels"] == [S03]
    later = SourceResult(issues={_key(1): Fact(_issue(1, S04), LATER)})
    state.merge("issue_cache", later, registry=registry, replace_globals=False)
    merged = state.view().issues[_key(1)].value
    assert merged is not None and merged["labels"] == [S04]
