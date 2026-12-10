"""Tests for when the ``launch_bot`` cycle dispatches: signature, pending work,
timer gate and lock-skip back-off."""

from __future__ import annotations

import threading
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from mcp_coder.hub.core.cycles import launch_bot
from mcp_coder.hub.core.cycles.base import CycleContext, TriggeredCycle
from mcp_coder.hub.core.cycles.launch_bot import (
    BOT_SUMMARY,
    LOCK_BACKOFF_BASE,
    LOCK_BACKOFF_MAX,
    BotSummary,
    LaunchBotCycle,
    bot_signature,
    bot_work_pending,
)
from mcp_coder.hub.core.model import Fact, IssueKey, RepoName
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.results import CycleResult
from mcp_coder.hub.core.settings import Settings
from mcp_coder.mcp_workspace_github import IssueData
from mcp_coder.workflows.coordinator.cycle import DispatchCycleResult
from mcp_coder.workflows.coordinator.dispatch_lock import LockHolder
from tests.hub.conftest import make_issue, make_registry, make_snapshot
from tests.hub.core.cycles.conftest import (
    FakeClientFactory,
    FakeDispatch,
    bot_messages,
)

START = datetime(2026, 1, 1, 11, 0, tzinfo=UTC)
S05 = "status-05:plan-ready"
S06 = "status-06:implementing"
S10 = "status-10:pr-created"
COVERED_A = frozenset({"owner/a"})


def _key(n: int, repo: str = "owner/a") -> IssueKey:
    return (repo, n)


def _issue(n: int, *labels: str, repo: str = "owner/a") -> IssueData:
    return make_issue(n, repo=repo, labels=labels)


def _blocked(issue: IssueData) -> IssueData:
    blocked = issue.copy()
    blocked["blocked_by_open"] = 1
    return blocked


def _summary(result: CycleResult) -> Any:
    return result.global_facts[BOT_SUMMARY].value


def _skipped(holder: LockHolder | None) -> DispatchCycleResult:
    return DispatchCycleResult(
        started=0, failed=False, lock_skipped=True, holder=holder
    )


class Clock:
    """Replaces ``launch_bot._now``; the test moves it by hand."""

    def __init__(self) -> None:
        self.now = START

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture(name="clock")
def fixture_clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    """A hand-moved clock for the cycle."""
    clock = Clock()
    monkeypatch.setattr(launch_bot, "_now", clock)
    return clock


def _timer_ctx(
    issues: Mapping[IssueKey, IssueData],
    *,
    repos: Sequence[str] = ("a",),
    previous: BotSummary | None = None,
    requested: bool = False,
) -> CycleContext:
    """Context of a timer run (unless ``requested``) over ``repos``; ``b`` is shown too."""
    global_facts: dict[Any, Fact[Any]] = {}
    if previous is not None:
        global_facts[BOT_SUMMARY] = Fact(previous, None)
    return CycleContext(
        repos=tuple(RepoName(r) for r in repos),
        registry=make_registry("a", "b"),
        options=HubOptions(),
        settings=Settings({}),
        snapshot=make_snapshot(issues=dict(issues), global_facts=global_facts),
        stop=threading.Event(),
        requested=requested,
    )


PENDING = {_key(1): _issue(1, S05)}


# --- bot_signature / bot_work_pending --------------------------------------


def test_signature_ignores_titles_assignees_and_other_labels() -> None:
    before = {_key(1): _issue(1, "bug", S05)}
    after = {
        _key(1): make_issue(
            1,
            repo="owner/a",
            labels=["enhancement", S05],
            assignees=["me"],
            title="Renamed",
        )
    }
    assert bot_signature(before, COVERED_A) == bot_signature(after, COVERED_A)


def test_signature_changes_on_a_status_swap_and_on_the_blocker_flag() -> None:
    base = bot_signature({_key(1): _issue(1, S05)}, COVERED_A)
    swapped = bot_signature({_key(1): _issue(1, S06)}, COVERED_A)
    blocked = bot_signature({_key(1): _blocked(_issue(1, S05))}, COVERED_A)
    assert base != swapped
    assert base != blocked
    assert base == frozenset({(_key(1), frozenset({S05}), False)})


@pytest.mark.parametrize(
    ("labels", "state", "pending"),
    [
        ((S05,), "open", True),
        ((S10,), "open", True),
        ((S06,), "open", False),
        ((S05,), "closed", False),
        ((), "open", False),
    ],
)
def test_bot_work_pending(labels: tuple[str, ...], state: str, pending: bool) -> None:
    issues = {_key(1): make_issue(1, repo="owner/a", labels=labels, state=state)}
    assert bot_work_pending(issues, COVERED_A) is pending


@pytest.mark.parametrize("label", [S05, S10])
def test_repo_with_bot_off_is_ignored(label: str) -> None:
    issues = {_key(1, "owner/b"): _issue(1, label, repo="owner/b")}
    assert not bot_work_pending(issues, COVERED_A)
    swapped = {_key(1, "owner/b"): _issue(1, S06, repo="owner/b")}
    assert bot_signature(issues, COVERED_A) == bot_signature(swapped, COVERED_A)


def test_cycle_signature_covers_only_its_repos() -> None:
    cycle = LaunchBotCycle(FakeDispatch(), FakeClientFactory())
    issues = {_key(1): _issue(1, S05), _key(2, "owner/b"): _issue(2, repo="owner/b")}
    sig = cycle.signature(
        make_snapshot(issues=issues), (RepoName("a"),), make_registry("a", "b")
    )
    assert sig == frozenset({(_key(1), frozenset({S05}), False)})


def test_launch_bot_cycle_is_a_triggered_cycle() -> None:
    assert isinstance(
        LaunchBotCycle(FakeDispatch(), FakeClientFactory()), TriggeredCycle
    )


# --- timer gate ------------------------------------------------------------


@pytest.mark.usefixtures("config_errors")
def test_timer_run_without_pending_work_returns_the_previous_summary(
    bot_log: pytest.LogCaptureFixture,
) -> None:
    dispatch = FakeDispatch()
    previous = BotSummary("dispatched", started=2)
    ctx = _timer_ctx({_key(1): _issue(1, S06)}, previous=previous)
    result = LaunchBotCycle(dispatch, FakeClientFactory()).run(ctx)
    assert not dispatch.calls
    assert _summary(result) == previous
    assert not result.issues
    assert not bot_messages(bot_log)


@pytest.mark.usefixtures("config_errors")
def test_timer_run_without_pending_work_and_without_summary_returns_nothing() -> None:
    dispatch = FakeDispatch()
    result = LaunchBotCycle(dispatch, FakeClientFactory()).run(_timer_ctx({}))
    assert not dispatch.calls
    assert result.global_facts == {}


@pytest.mark.usefixtures("config_errors")
def test_timer_run_ignores_pending_work_of_a_repo_with_bot_off() -> None:
    dispatch = FakeDispatch()
    issues = {_key(1, "owner/b"): _issue(1, S05, repo="owner/b")}
    LaunchBotCycle(dispatch, FakeClientFactory()).run(_timer_ctx(issues))
    assert not dispatch.calls


@pytest.mark.usefixtures("config_errors")
def test_timer_run_with_pending_work_dispatches() -> None:
    dispatch = FakeDispatch(DispatchCycleResult(started=1, failed=False))
    result = LaunchBotCycle(dispatch, FakeClientFactory()).run(_timer_ctx(PENDING))
    assert len(dispatch.calls) == 1
    assert _summary(result) == BotSummary("dispatched", started=1)


@pytest.mark.usefixtures("config_errors")
def test_requested_run_without_pending_work_dispatches() -> None:
    dispatch = FakeDispatch()
    ctx = _timer_ctx({}, requested=True)
    LaunchBotCycle(dispatch, FakeClientFactory()).run(ctx)
    assert len(dispatch.calls) == 1


# --- lock-skip back-off ----------------------------------------------------


@pytest.mark.usefixtures("config_errors")
def test_lock_skip_backs_timer_runs_off_and_a_normal_run_resets(
    clock: Clock,
) -> None:
    holder = LockHolder("coordinator", 1, "t1")
    dispatch = FakeDispatch(_skipped(holder), _skipped(holder))
    cycle = LaunchBotCycle(dispatch, FakeClientFactory())
    held = BotSummary("lock_held", detail="coordinator")

    def run() -> CycleResult:
        return cycle.run(_timer_ctx(PENDING, previous=held))

    run()  # first skip: back-off 1 min
    assert len(dispatch.calls) == 1
    clock.now = START + timedelta(seconds=59)
    assert _summary(run()) == held
    assert len(dispatch.calls) == 1
    clock.now = START + timedelta(minutes=1)
    run()  # second skip: back-off 2 min
    assert len(dispatch.calls) == 2
    clock.now = START + timedelta(minutes=2, seconds=59)
    run()
    assert len(dispatch.calls) == 2
    clock.now = START + timedelta(minutes=3)
    run()  # normal run: back-off reset
    assert len(dispatch.calls) == 3
    run()
    assert len(dispatch.calls) == 4


@pytest.mark.usefixtures("config_errors")
def test_requested_run_ignores_the_lock_back_off(clock: Clock) -> None:
    dispatch = FakeDispatch(_skipped(None))
    cycle = LaunchBotCycle(dispatch, FakeClientFactory())
    cycle.run(_timer_ctx(PENDING))
    clock.now = START + timedelta(seconds=10)
    cycle.run(_timer_ctx(PENDING, requested=True))
    assert len(dispatch.calls) == 2


@pytest.mark.usefixtures("config_errors")
def test_lock_back_off_doubles_up_to_the_cap(clock: Clock) -> None:
    dispatch = FakeDispatch(*[_skipped(None)] * 6)
    cycle = LaunchBotCycle(dispatch, FakeClientFactory())
    for _ in range(6):  # back-offs 1, 2, 4, 8, 8, 8 min
        cycle.run(_timer_ctx(PENDING, requested=True))
    clock.now = START + LOCK_BACKOFF_MAX - timedelta(seconds=1)
    cycle.run(_timer_ctx(PENDING))
    assert len(dispatch.calls) == 6
    clock.now = START + LOCK_BACKOFF_MAX
    cycle.run(_timer_ctx(PENDING))
    assert len(dispatch.calls) == 7
    backoff = (LOCK_BACKOFF_BASE, LOCK_BACKOFF_MAX)
    assert backoff == (timedelta(minutes=1), timedelta(minutes=8))
