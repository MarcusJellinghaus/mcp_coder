"""Tests for the ``launch_bot`` cycle's warnings: lock held, waiting work."""

from __future__ import annotations

import logging
import threading
from collections.abc import Mapping
from dataclasses import replace
from datetime import timedelta
from typing import Any

import pytest

from mcp_coder.config.label_config import LabelCatalogue, catalogue_from_config
from mcp_coder.hub.core.cycles import launch_bot
from mcp_coder.hub.core.cycles.base import CycleContext
from mcp_coder.hub.core.cycles.bot_summary import BOT_SUMMARY, BotSummary
from mcp_coder.hub.core.cycles.launch_bot import (
    CYCLE_NAME,
    LaunchBotCycle,
)
from mcp_coder.hub.core.footer.launch_bot import render_launch_bot
from mcp_coder.hub.core.model import (
    Attention,
    CycleState,
    Fact,
    IssueKey,
    RepoName,
)
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.repos import RepoRegistry
from mcp_coder.hub.core.results import CycleResult
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.sources.jenkins import (
    BUILD_LIST,
    EXECUTORS,
    BuildList,
    JenkinsExecutors,
)
from mcp_coder.jenkins_operations.models import BuildInfo, ExecutorSummary
from mcp_coder.mcp_workspace_github import IssueData
from mcp_coder.workflows.coordinator.cycle import DispatchCycleResult
from mcp_coder.workflows.coordinator.dispatch_lock import LockHolder
from tests.hub.builders import (
    make_issue,
    make_registry,
    make_repo_ref,
    make_snapshot,
)
from tests.hub.core.cycles.conftest import (
    START,
    Clock,
    FakeClientFactory,
    FakeDispatch,
    bot_messages,
)
from tests.label_data import minimal_labels_config

S05 = "status-05:plan-ready"
S06 = "status-06:implementing"
S11 = "status-11:issue-analysis-bot"
S11A = "status-11a:issue-analysis-auto-bot"
IDLE = ExecutorSummary(busy=1, total=2, queued=0)
CLEARED = (logging.INFO, "Launch bot warning cleared")


def _key(n: int) -> IssueKey:
    return ("owner/a", n)


def _issue(n: int, *labels: str, blocked: bool = False) -> IssueData:
    issue = make_issue(n, repo="owner/a", labels=labels)
    if blocked:
        issue["blocked_by_open"] = 1
    return issue


PENDING = {_key(1): _issue(1, S05)}


def _ctx(
    issues: Mapping[IssueKey, IssueData],
    *,
    previous: BotSummary | None = None,
    requested: bool = False,
    executors: ExecutorSummary | None = None,
    capacity: int | None = None,
    registry: RepoRegistry | None = None,
    builds: tuple[BuildInfo, ...] = (),
) -> CycleContext:
    """Run over repo ``a``; a timer run unless ``requested``."""
    facts: dict[Any, Fact[Any]] = {BUILD_LIST: Fact(BuildList((), builds), START)}
    if previous is not None:
        facts[BOT_SUMMARY] = Fact(previous, None)
    if executors is not None:
        facts[EXECUTORS] = Fact(JenkinsExecutors(executors, None, capacity), START)
    return CycleContext(
        repos=(RepoName("a"),),
        registry=registry if registry is not None else make_registry("a"),
        options=HubOptions(),
        settings=Settings({}),
        snapshot=make_snapshot(issues=dict(issues), global_facts=facts),
        stop=threading.Event(),
        requested=requested,
    )


def _summary(result: CycleResult) -> BotSummary:
    value = result.global_facts[BOT_SUMMARY].value
    assert isinstance(value, BotSummary)
    return value


def _started(n: int) -> DispatchCycleResult:
    return DispatchCycleResult(started=n, failed=False)


def _skipped() -> DispatchCycleResult:
    return DispatchCycleResult(
        started=0,
        failed=False,
        lock_skipped=True,
        holder=LockHolder("coordinator", 42, "t"),
    )


def _warnings(log: pytest.LogCaptureFixture) -> list[str]:
    return [text for level, text in bot_messages(log) if level == logging.WARNING]


def _hhmm(minutes: int) -> str:
    return f"{(START + timedelta(minutes=minutes)).astimezone():%H:%M}"


LOCK_WARNING = (
    f"Launch bot has not dispatched since {_hhmm(0)}: the dispatch lock is held"
    " by coordinator (pid 42). The scheduled coordinator job dispatches"
    " meanwhile; disable it to let the hub dispatch."
)
"""The lock warning of a streak that started at ``START``."""


@pytest.fixture(name="ignore_labels")
def fixture_ignore_labels(monkeypatch: pytest.MonkeyPatch) -> None:
    """Label catalogue with the ignore label ``wait``."""
    config: dict[str, Any] = {
        **minimal_labels_config(),
        "ignore_labels": [{"name": "wait", "color": "cccccc", "description": "d"}],
    }
    monkeypatch.setattr(
        launch_bot, "load_label_catalogue", lambda: catalogue_from_config(config)
    )


# --- lock held -------------------------------------------------------------


@pytest.mark.usefixtures("config_errors", "ignore_labels")
def test_lock_held_five_minutes_with_pending_work_warns_once_then_clears(
    clock: Clock, bot_log: pytest.LogCaptureFixture
) -> None:
    dispatch = FakeDispatch(*[_skipped()] * 4, _started(1))
    cycle = LaunchBotCycle(dispatch, FakeClientFactory())
    previous: BotSummary | None = None
    seen: list[tuple[int, str | None]] = []
    # Skips at 0 / 1 / 3 / 7 min (back-off 1, 2, 4 min), carry-overs between.
    for minute in (0, 1, 2, 3, 4, 5, 6, 7):
        clock.now = START + timedelta(minutes=minute)
        previous = _summary(cycle.run(_ctx(PENDING, previous=previous)))
        seen.append((minute, previous.warning))
    assert len(dispatch.calls) == 4
    assert seen == [
        (0, None),
        (1, None),
        (2, None),
        (3, None),
        (4, None),
        (5, LOCK_WARNING),
        (6, LOCK_WARNING),
        (7, LOCK_WARNING),
    ]
    assert _warnings(bot_log) == [LOCK_WARNING]
    clock.now = START + timedelta(minutes=8)
    result = cycle.run(_ctx(PENDING, previous=previous, requested=True))
    assert _summary(result).warning is None
    assert bot_messages(bot_log)[-2:] == [(logging.INFO, "started 1"), CLEARED]


@pytest.mark.usefixtures("config_errors", "ignore_labels")
def test_carry_over_without_pending_work_resets_the_lock_streak(
    clock: Clock, bot_log: pytest.LogCaptureFixture
) -> None:
    dispatch = FakeDispatch(_skipped(), _skipped())
    cycle = LaunchBotCycle(dispatch, FakeClientFactory())
    first = _summary(cycle.run(_ctx(PENDING, requested=True)))
    clock.now = START + timedelta(minutes=6)
    idle = {_key(1): _issue(1, S06)}
    carried = _summary(cycle.run(_ctx(idle, previous=first)))
    clock.now = START + timedelta(minutes=7)
    again = _summary(cycle.run(_ctx(PENDING, previous=carried, requested=True)))
    assert len(dispatch.calls) == 2
    assert carried.warning is None
    assert again.since == START + timedelta(minutes=7)
    assert again.warning is None
    assert not _warnings(bot_log)


# --- waiting work ----------------------------------------------------------


def _waiting_warning(keys: str) -> str:
    return (
        f"Launch bot started nothing for {keys} waiting > 10 min with nothing"
        " running or queued (last run: 0 started)"
    )


@pytest.mark.usefixtures("config_errors", "ignore_labels")
def test_pickup_issue_waiting_eleven_minutes_with_idle_executors_warns(
    clock: Clock, bot_log: pytest.LogCaptureFixture
) -> None:
    dispatch = FakeDispatch(_started(0), _started(0), _started(0), _started(1))
    cycle = LaunchBotCycle(dispatch, FakeClientFactory())
    first = _summary(cycle.run(_ctx(PENDING, requested=True, executors=IDLE)))
    assert first.warning is None
    clock.now = START + timedelta(minutes=11)
    warned = _summary(cycle.run(_ctx(PENDING, requested=True, executors=IDLE)))
    assert warned.warning == _waiting_warning("owner/a#1")
    again = _summary(cycle.run(_ctx(PENDING, requested=True, executors=IDLE)))
    assert again.warning == warned.warning
    assert _warnings(bot_log) == [_waiting_warning("owner/a#1")]
    cleared = _summary(cycle.run(_ctx(PENDING, requested=True, executors=IDLE)))
    assert cleared.warning is None
    assert CLEARED in bot_messages(bot_log)


@pytest.mark.usefixtures("config_errors", "ignore_labels")
@pytest.mark.parametrize(
    ("executors", "capacity"),
    [
        (ExecutorSummary(busy=2, total=2, queued=0), None),
        (ExecutorSummary(busy=1, total=2, queued=1), None),
        (None, None),
        (ExecutorSummary(busy=5, total=7, queued=0), 5),
    ],
    ids=["all-busy", "queued", "unknown", "all-busy-at-capacity"],
)
def test_busy_queued_or_unknown_executors_raise_no_waiting_warning(
    clock: Clock,
    bot_log: pytest.LogCaptureFixture,
    executors: ExecutorSummary | None,
    capacity: int | None,
) -> None:
    cycle = LaunchBotCycle(FakeDispatch(), FakeClientFactory())
    cycle.run(_ctx(PENDING, requested=True, executors=executors, capacity=capacity))
    clock.now = START + timedelta(minutes=11)
    result = cycle.run(
        _ctx(PENDING, requested=True, executors=executors, capacity=capacity)
    )
    assert _summary(result).warning is None
    assert not _warnings(bot_log)


@pytest.mark.usefixtures("config_errors", "ignore_labels")
def test_carry_over_without_pickup_issues_clears_the_waiting_warning(
    clock: Clock, bot_log: pytest.LogCaptureFixture
) -> None:
    cycle = LaunchBotCycle(FakeDispatch(), FakeClientFactory())
    cycle.run(_ctx(PENDING, requested=True, executors=IDLE))
    clock.now = START + timedelta(minutes=11)
    warned = _summary(cycle.run(_ctx(PENDING, requested=True, executors=IDLE)))
    clock.now = START + timedelta(minutes=12)
    carried = _summary(cycle.run(_ctx({}, previous=warned, executors=IDLE)))
    assert warned.warning == _waiting_warning("owner/a#1")
    assert carried == BotSummary("dispatched")
    assert bot_messages(bot_log)[-1] == CLEARED


@pytest.mark.usefixtures("config_errors")
def test_broken_labels_config_skips_the_waiting_rule_on_carry_over(
    clock: Clock, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken() -> LabelCatalogue:
        raise ValueError("'workflow_labels' must be a list")

    monkeypatch.setattr(launch_bot, "load_label_catalogue", broken)
    cycle = LaunchBotCycle(FakeDispatch(_skipped()), FakeClientFactory())
    first = _summary(cycle.run(_ctx(PENDING, requested=True, executors=IDLE)))
    clock.now = START + timedelta(seconds=30)  # inside the back-off: carry-over
    carried = _summary(cycle.run(_ctx(PENDING, previous=first, executors=IDLE)))
    assert carried == first
    assert carried.warning is None


@pytest.mark.usefixtures("config_errors", "ignore_labels")
@pytest.mark.parametrize(
    "issue",
    [_issue(1, S05, blocked=True), _issue(1, S05, "Wait")],
    ids=["open-native-blocker", "ignore-label"],
)
def test_issue_skipped_on_purpose_never_counts_as_waiting(
    clock: Clock, bot_log: pytest.LogCaptureFixture, issue: IssueData
) -> None:
    issues = {_key(1): issue}
    cycle = LaunchBotCycle(FakeDispatch(), FakeClientFactory())
    cycle.run(_ctx(issues, requested=True, executors=IDLE))
    clock.now = START + timedelta(minutes=11)
    result = cycle.run(_ctx(issues, requested=True, executors=IDLE))
    summary = _summary(result)
    assert summary.warning is None
    assert not _warnings(bot_log)
    snapshot = make_snapshot(
        cycles={CYCLE_NAME: CycleState(last_run=clock.now)},
        global_facts={BOT_SUMMARY: Fact(summary, None)},
    )
    item = render_launch_bot(snapshot)
    assert item is not None
    assert item.attention is Attention.NONE


@pytest.mark.usefixtures("config_errors", "ignore_labels")
@pytest.mark.parametrize("label", [S11, S11A], ids=["analyse", "analyse-auto"])
@pytest.mark.parametrize(
    ("issue_conversation", "warns"),
    [(False, False), (True, True)],
    ids=["flag-off", "flag-on"],
)
def test_analyse_issue_pickup_waits_only_with_issue_conversation_on(
    clock: Clock,
    bot_log: pytest.LogCaptureFixture,
    issue_conversation: bool,
    warns: bool,
    label: str,
) -> None:
    issues = {_key(1): _issue(1, label)}
    registry = RepoRegistry(
        refs=(replace(make_repo_ref("a"), issue_conversation=issue_conversation),)
    )
    cycle = LaunchBotCycle(FakeDispatch(), FakeClientFactory())
    cycle.run(_ctx(issues, requested=True, executors=IDLE, registry=registry))
    clock.now = START + timedelta(minutes=11)
    result = cycle.run(_ctx(issues, requested=True, executors=IDLE, registry=registry))
    expected = _waiting_warning("owner/a#1") if warns else None
    assert _summary(result).warning == expected
    assert _warnings(bot_log) == ([expected] if expected else [])


def _build(display_name: str, status: str = "running") -> BuildInfo:
    return BuildInfo(
        job_path="Jobs/A",
        folder="Jobs",
        job_name="A",
        number=7,
        status=status,
        timestamp=START,
        duration_ms=None,
        url="https://jenkins.example.com/job/Jobs/job/A/7/",
        display_name=display_name,
    )


@pytest.mark.usefixtures("config_errors", "ignore_labels")
@pytest.mark.parametrize(
    ("build", "warns"),
    [
        (_build("a - #1 - implement - #7"), False),
        (_build("a - #1 - create-plan - #7"), True),
        (_build("a - #2 - implement - #7"), True),
        (_build("a - #1 - implement - #7", status="success"), True),
    ],
    ids=["same-step", "other-step", "other-issue", "finished"],
)
def test_issue_whose_step_already_runs_never_counts_as_waiting(
    clock: Clock,
    bot_log: pytest.LogCaptureFixture,
    build: BuildInfo,
    warns: bool,
) -> None:
    cycle = LaunchBotCycle(FakeDispatch(), FakeClientFactory())
    cycle.run(_ctx(PENDING, requested=True, executors=IDLE, builds=(build,)))
    clock.now = START + timedelta(minutes=11)
    result = cycle.run(_ctx(PENDING, requested=True, executors=IDLE, builds=(build,)))
    expected = _waiting_warning("owner/a#1") if warns else None
    assert _summary(result).warning == expected
    assert _warnings(bot_log) == ([expected] if expected else [])
