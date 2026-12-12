"""Tests for the started-build trigger of hub.core.sources.build_refresh."""

from __future__ import annotations

import logging
from collections.abc import Iterable, Sequence
from datetime import datetime, timedelta
from typing import Any, cast

import pytest

from mcp_coder.hub.core.cycles import launch_bot
from mcp_coder.hub.core.memory import RowMemory
from mcp_coder.hub.core.model import CycleState, Fact, IssueKey, PartKey
from mcp_coder.hub.core.repos import RepoRegistry
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.sources import build_refresh
from mcp_coder.hub.core.sources.base import PollContext
from mcp_coder.hub.core.sources.build_refresh import RETRY_BASE, BuildRefreshSource
from mcp_coder.hub.core.sources.jenkins import (
    FINISHED_BUILDS,
    STARTED_BUILDS,
    FinishedBuild,
    StartKey,
)
from mcp_coder.jenkins_operations.models import BuildInfo
from mcp_coder.mcp_workspace_github import (
    GitHubRateLimitError,
    IssueData,
    IssueManager,
    RepoIdentifier,
)
from tests.hub.builders import NOW, make_issue, make_repo_ref, make_snapshot
from tests.hub.conftest import FakeClock

JOB = "Windows-Agents/Executor"
K5: IssueKey = ("owner/repo", 5)
STEP = "implement"
DISPATCH = "status-05:plan-ready"
BUSY = "status-06:implementing"
PAIR: StartKey = (K5, STEP)


def _at(seconds: int) -> datetime:
    return NOW + timedelta(seconds=seconds)


class FakeRefresh:
    """Records ``(full_name, number)`` per call; scripted result per issue."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, int]] = []
        self.results: dict[int, IssueData | None | Exception] = {}

    def __call__(
        self, repo: RepoIdentifier, manager: IssueManager, number: int
    ) -> IssueData | None:
        del manager
        self.calls.append((repo.full_name, number))
        result = self.results.get(number, make_issue(number))
        if isinstance(result, Exception):
            raise result
        return result


def _source(refresh: FakeRefresh) -> tuple[BuildRefreshSource, FakeClock]:
    clock = FakeClock()
    source = BuildRefreshSource(
        refresh=refresh,
        manager_factory=lambda url: cast(IssueManager, object()),
        clock=clock,
    )
    return source, clock


def _finished(key: IssueKey, number: int) -> FinishedBuild:
    build = BuildInfo(
        job_path=JOB,
        folder="Windows-Agents",
        job_name="Executor",
        number=number,
        status="success",
        timestamp=NOW - timedelta(minutes=10),
        duration_ms=1000,
        url=f"https://jenkins/job/{JOB}/{number}/",
        display_name=f"#{number}",
        label=None,
    )
    return FinishedBuild(key, build, None)


def _ctx(  # pylint: disable=too-many-arguments
    pairs: Iterable[StartKey] | None,
    at: datetime = NOW,
    *,
    labels: Sequence[str] = (DISPATCH,),
    active: Iterable[IssueKey] = (K5,),
    launch_running: bool = False,
    finished: Iterable[FinishedBuild] = (),
) -> PollContext:
    global_facts: dict[PartKey[Any], Fact[Any]] = {}
    if pairs is not None:
        global_facts[STARTED_BUILDS] = Fact(frozenset(pairs), at)
    finished = tuple(finished)
    if finished:
        global_facts[FINISHED_BUILDS] = Fact(finished, at)
    cycles = {"launch_bot": CycleState(running=True)} if launch_running else {}
    return PollContext(
        repos=RepoRegistry(refs=(make_repo_ref("repo"),)),
        settings=Settings({}),
        snapshot=make_snapshot(
            global_facts=global_facts,
            issues={K5: make_issue(5, labels=labels)},
            cycles=cycles,
        ),
        active_keys=frozenset(active),
        full=False,
    )


def test_stale_label_read_once_then_settled() -> None:
    refresh = FakeRefresh()
    refresh.results[5] = make_issue(5, labels=[BUSY])
    source, _ = _source(refresh)

    result = source.poll(_ctx([PAIR], _at(0)))

    assert refresh.calls == [("owner/repo", 5)]
    assert result.issues[K5] == Fact(make_issue(5, labels=[BUSY]), NOW)
    assert result.memory[K5](RowMemory()) == RowMemory(refreshed_at=NOW)
    assert result.removed_issues == frozenset()

    for second in (15, 30):
        later = source.poll(_ctx([PAIR], _at(second)))
        assert not later.issues
    assert len(refresh.calls) == 1


def test_busy_label_in_snapshot_never_read() -> None:
    refresh = FakeRefresh()
    source, _ = _source(refresh)

    for second in (0, 15, 30):
        result = source.poll(_ctx([PAIR], _at(second), labels=[BUSY]))
        assert not result.issues

    assert not refresh.calls


def test_dispatch_label_retried_three_times_per_newer_fact() -> None:
    refresh = FakeRefresh()
    refresh.results[5] = make_issue(5, labels=[DISPATCH])
    source, _ = _source(refresh)

    for second in range(0, 120, 15):
        source.poll(_ctx([PAIR], _at(second)))

    assert len(refresh.calls) == 4


def test_same_fact_time_not_retried() -> None:
    refresh = FakeRefresh()
    refresh.results[5] = make_issue(5, labels=[DISPATCH])
    source, clock = _source(refresh)

    source.poll(_ctx([PAIR], _at(0)))
    clock.advance(timedelta(minutes=5))
    source.poll(_ctx([PAIR], _at(0)))

    assert len(refresh.calls) == 1


def test_no_status_label_retried_on_next_fact() -> None:
    refresh = FakeRefresh()
    refresh.results[5] = make_issue(5, labels=["bug"])
    source, _ = _source(refresh)

    source.poll(_ctx([PAIR], _at(0)))
    source.poll(_ctx([PAIR], _at(15)))

    assert len(refresh.calls) == 2


def test_other_status_label_not_retried() -> None:
    refresh = FakeRefresh()
    refresh.results[5] = make_issue(5, labels=["status-01b:blocked"])
    source, _ = _source(refresh)

    source.poll(_ctx([PAIR], _at(0)))
    source.poll(_ctx([PAIR], _at(15)))

    assert len(refresh.calls) == 1


def test_launch_bot_running_skips_start_reads() -> None:
    refresh = FakeRefresh()
    source, _ = _source(refresh)

    running = source.poll(_ctx([PAIR], _at(0), launch_running=True))
    after = source.poll(_ctx([PAIR], _at(15), labels=[BUSY]))

    assert not refresh.calls
    assert not running.issues
    assert not after.issues


def test_stale_label_read_after_launch_bot_cycle_ends() -> None:
    refresh = FakeRefresh()
    refresh.results[5] = make_issue(5, labels=[BUSY])
    source, _ = _source(refresh)

    running = source.poll(_ctx([PAIR], _at(0), launch_running=True))
    assert not refresh.calls
    assert not running.issues

    after = source.poll(_ctx([PAIR], _at(15)))

    assert refresh.calls == [("owner/repo", 5)]
    assert after.issues[K5].value == make_issue(5, labels=[BUSY])


def test_unknown_step_and_inactive_key_not_read() -> None:
    refresh = FakeRefresh()
    source, _ = _source(refresh)
    k6: IssueKey = ("owner/repo", 6)

    source.poll(_ctx([(K5, "no-such-step"), (k6, STEP)], _at(0)))

    assert not refresh.calls


def test_rate_limit_propagates_and_pair_read_again() -> None:
    refresh = FakeRefresh()
    refresh.results[5] = GitHubRateLimitError("limit", reset_at=NOW)
    source, clock = _source(refresh)

    with pytest.raises(GitHubRateLimitError):
        source.poll(_ctx([PAIR], _at(0)))

    refresh.results[5] = make_issue(5, labels=[BUSY])
    clock.advance(timedelta(hours=1))
    result = source.poll(_ctx([PAIR], _at(0)))

    assert len(refresh.calls) == 2
    assert result.issues[K5].fetched_at == NOW + timedelta(hours=1)


def test_error_backs_off_then_stale_retries_capped(
    caplog: pytest.LogCaptureFixture,
) -> None:
    refresh = FakeRefresh()
    refresh.results[5] = RuntimeError("boom")
    source, clock = _source(refresh)

    with caplog.at_level(
        logging.WARNING, logger="mcp_coder.hub.core.sources.build_refresh"
    ):
        source.poll(_ctx([PAIR], _at(0)))
    warnings = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    assert warnings == ["Quick refresh of owner/repo#5 failed: boom"]

    clock.advance(RETRY_BASE - timedelta(seconds=1))
    source.poll(_ctx([PAIR], _at(15)))
    assert len(refresh.calls) == 1, "inside the back-off even with a newer fact"

    refresh.results[5] = make_issue(5, labels=[DISPATCH])
    clock.advance(timedelta(seconds=1))
    source.poll(_ctx([PAIR], _at(30)))
    assert len(refresh.calls) == 2

    for second in range(45, 200, 15):
        clock.advance(timedelta(seconds=15))
        source.poll(_ctx([PAIR], _at(second)))
    assert len(refresh.calls) == 5, "first good read plus 3 retries"


def test_pair_leaving_and_reappearing_reads_again() -> None:
    refresh = FakeRefresh()
    refresh.results[5] = make_issue(5, labels=[BUSY])
    source, _ = _source(refresh)

    source.poll(_ctx([PAIR], _at(0)))
    source.poll(_ctx([], _at(15)))
    source.poll(_ctx([PAIR], _at(30)))

    assert len(refresh.calls) == 2


def test_finished_and_started_of_same_key_read_once() -> None:
    # pylint: disable=protected-access
    refresh = FakeRefresh()
    refresh.results[5] = make_issue(5, labels=[BUSY])
    source, _ = _source(refresh)

    result = source.poll(_ctx([PAIR], _at(0), finished=[_finished(K5, 7)]))

    assert refresh.calls == [("owner/repo", 5)]
    assert set(result.issues) == {K5}
    assert source._done == {(JOB, 7)}
    assert source._start_done == {PAIR}


def test_missing_started_builds_fact_no_read() -> None:
    refresh = FakeRefresh()
    source, _ = _source(refresh)

    result = source.poll(_ctx(None))

    assert not refresh.calls
    assert not result.issues


def test_launch_bot_cycle_name_matches() -> None:
    assert build_refresh.LAUNCH_BOT_CYCLE == launch_bot.CYCLE_NAME
