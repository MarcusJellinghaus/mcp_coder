"""Tests for hub.core.sources.build_refresh."""

from __future__ import annotations

import logging
from collections.abc import Iterable
from datetime import timedelta
from typing import Any, cast

import pytest

from mcp_coder.hub.core.memory import RowMemory
from mcp_coder.hub.core.model import Fact, IssueKey, PartKey
from mcp_coder.hub.core.repos import RepoRegistry
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.sources.base import PollContext
from mcp_coder.hub.core.sources.build_refresh import (
    RETRY_BASE,
    RETRY_MAX,
    BuildRefreshSource,
)
from mcp_coder.hub.core.sources.jenkins import FINISHED_BUILDS, FinishedBuild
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
K6: IssueKey = ("owner/repo", 6)
K9: IssueKey = ("owner/two", 9)


def _build(number: int, *, minutes_ago: int = 10) -> BuildInfo:
    return BuildInfo(
        job_path=JOB,
        folder="Windows-Agents",
        job_name="Executor",
        number=number,
        status="success",
        timestamp=NOW - timedelta(minutes=minutes_ago),
        duration_ms=1000,
        url=f"https://jenkins/job/{JOB}/{number}/",
        display_name=f"#{number}",
        label=None,
    )


def _finished(key: IssueKey, number: int) -> FinishedBuild:
    return FinishedBuild(key, _build(number), None)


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


class FakeManagers:
    """Manager factory recording the repo URLs it was called with."""

    def __init__(self) -> None:
        self.urls: list[str] = []

    def __call__(self, repo_url: str) -> IssueManager:
        self.urls.append(repo_url)
        return cast(IssueManager, object())


def _source(
    refresh: FakeRefresh, managers: FakeManagers | None = None
) -> tuple[BuildRefreshSource, FakeClock]:
    clock = FakeClock()
    source = BuildRefreshSource(
        refresh=refresh, manager_factory=managers or FakeManagers(), clock=clock
    )
    return source, clock


def _ctx(
    entries: Iterable[FinishedBuild] | None,
    active: Iterable[IssueKey] = (K5, K6),
) -> PollContext:
    global_facts: dict[PartKey[Any], Fact[Any]] = {}
    if entries is not None:
        global_facts[FINISHED_BUILDS] = Fact(tuple(entries), NOW)
    return PollContext(
        repos=RepoRegistry(refs=(make_repo_ref("repo"),)),
        settings=Settings({}),
        snapshot=make_snapshot(global_facts=global_facts),
        active_keys=frozenset(active),
        full=False,
    )


def test_source_spec() -> None:
    source = BuildRefreshSource()

    assert source.name == "build_refresh"
    assert source.cost == "github"
    assert source.interval == timedelta(seconds=60)
    assert source.after == ("jenkins",)
    assert source.enabled(Settings({})) is True


@pytest.mark.parametrize("entries", [None, ()], ids=["missing", "empty"])
def test_no_finished_builds_no_refresh(
    entries: tuple[FinishedBuild, ...] | None,
) -> None:
    refresh = FakeRefresh()
    source, _ = _source(refresh)

    result = source.poll(_ctx(entries))

    assert not refresh.calls
    assert not result.issues
    assert not result.memory
    assert result.removed_issues == frozenset()


def test_unconfigured_finished_builds_fact_no_refresh() -> None:
    refresh = FakeRefresh()
    source, _ = _source(refresh)
    ctx = _ctx(None)
    ctx = PollContext(
        repos=ctx.repos,
        settings=ctx.settings,
        snapshot=make_snapshot(global_facts={FINISHED_BUILDS: Fact(None, NOW)}),
        active_keys=ctx.active_keys,
        full=False,
    )

    source.poll(ctx)

    assert not refresh.calls


def test_refreshes_active_keys_once_per_issue() -> None:
    refresh = FakeRefresh()
    managers = FakeManagers()
    source, _ = _source(refresh, managers)
    entries = [_finished(K5, 7), _finished(K5, 8), _finished(K6, 9)]

    result = source.poll(_ctx(entries, active=[K5, K6]))

    assert sorted(refresh.calls) == [("owner/repo", 5), ("owner/repo", 6)]
    assert managers.urls == ["https://github.com/owner/repo"]
    assert result.issues[K5] == Fact(make_issue(5), NOW)
    assert result.issues[K6] == Fact(make_issue(6), NOW)
    assert result.memory[K5](RowMemory()) == RowMemory(refreshed_at=NOW)
    assert result.removed_issues == frozenset()


def test_inactive_key_and_unknown_repo_skipped() -> None:
    refresh = FakeRefresh()
    source, _ = _source(refresh)
    entries = [_finished(K5, 7), _finished(K6, 8), _finished(K9, 9)]

    result = source.poll(_ctx(entries, active=[K5, K9]))

    assert refresh.calls == [("owner/repo", 5)]
    assert set(result.issues) == {K5}


def test_second_run_does_not_refresh_again() -> None:
    refresh = FakeRefresh()
    source, _ = _source(refresh)
    entries = [_finished(K5, 7)]
    source.poll(_ctx(entries))

    second = source.poll(_ctx(entries))

    assert refresh.calls == [("owner/repo", 5)]
    assert not second.issues
    assert not second.memory


def test_new_build_of_same_issue_refreshes_again() -> None:
    refresh = FakeRefresh()
    source, _ = _source(refresh)
    source.poll(_ctx([_finished(K5, 7)]))

    source.poll(_ctx([_finished(K5, 7), _finished(K5, 8)]))

    assert refresh.calls == [("owner/repo", 5), ("owner/repo", 5)]


def test_gone_issue_is_removed() -> None:
    refresh = FakeRefresh()
    refresh.results[5] = None
    source, _ = _source(refresh)

    result = source.poll(_ctx([_finished(K5, 7)]))

    assert result.removed_issues == frozenset({K5})
    assert K5 not in result.issues
    assert result.memory[K5](RowMemory()) == RowMemory(refreshed_at=NOW)


def test_failed_refresh_skipped_and_retried(caplog: pytest.LogCaptureFixture) -> None:
    refresh = FakeRefresh()
    refresh.results[5] = RuntimeError("boom")
    source, clock = _source(refresh)
    entries = [_finished(K5, 7), _finished(K6, 8)]

    with caplog.at_level(
        logging.WARNING, logger="mcp_coder.hub.core.sources.build_refresh"
    ):
        first = source.poll(_ctx(entries))

    assert set(first.issues) == {K6}
    assert K5 not in first.memory
    warnings = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    assert warnings == ["Quick refresh of owner/repo#5 failed: boom"]

    del refresh.results[5]
    refresh.calls.clear()
    clock.advance(RETRY_BASE)
    second = source.poll(_ctx(entries))

    assert refresh.calls == [("owner/repo", 5)]
    assert set(second.issues) == {K5}


def test_failed_build_not_retried_inside_backoff_window() -> None:
    refresh = FakeRefresh()
    refresh.results[5] = RuntimeError("boom")
    source, clock = _source(refresh)
    entries = [_finished(K5, 7)]
    source.poll(_ctx(entries))

    clock.advance(RETRY_BASE - timedelta(seconds=1))
    inside = source.poll(_ctx(entries))

    assert refresh.calls == [("owner/repo", 5)]
    assert not inside.issues

    clock.advance(timedelta(seconds=1))
    source.poll(_ctx(entries))
    assert len(refresh.calls) == 2

    clock.advance(RETRY_BASE)
    source.poll(_ctx(entries))
    assert len(refresh.calls) == 2, "second failure doubles the wait"

    clock.advance(RETRY_BASE)
    source.poll(_ctx(entries))
    assert len(refresh.calls) == 3


def test_backoff_capped_at_retry_max() -> None:
    refresh = FakeRefresh()
    refresh.results[5] = RuntimeError("boom")
    source, clock = _source(refresh)
    entries = [_finished(K5, 7)]
    for _ in range(12):
        source.poll(_ctx(entries))
        clock.advance(RETRY_MAX)
    calls = len(refresh.calls)

    source.poll(_ctx(entries))

    assert calls == 12
    assert len(refresh.calls) == 13


def test_new_build_of_backed_off_issue_refreshes_at_once() -> None:
    refresh = FakeRefresh()
    refresh.results[5] = RuntimeError("boom")
    source, _ = _source(refresh)
    source.poll(_ctx([_finished(K5, 7)]))
    del refresh.results[5]

    result = source.poll(_ctx([_finished(K5, 7), _finished(K5, 8)]))

    assert len(refresh.calls) == 2
    assert set(result.issues) == {K5}


def test_warning_logged_once_per_build(caplog: pytest.LogCaptureFixture) -> None:
    refresh = FakeRefresh()
    refresh.results[5] = RuntimeError("boom")
    source, clock = _source(refresh)

    with caplog.at_level(
        logging.DEBUG, logger="mcp_coder.hub.core.sources.build_refresh"
    ):
        for _ in range(3):
            source.poll(_ctx([_finished(K5, 7)]))
            clock.advance(RETRY_MAX)
        source.poll(_ctx([_finished(K5, 7), _finished(K5, 8)]))

    levels = [
        r.levelno
        for r in caplog.records
        if r.name == "mcp_coder.hub.core.sources.build_refresh"
    ]
    assert len(refresh.calls) == 4
    assert levels == [logging.WARNING, logging.DEBUG, logging.DEBUG, logging.WARNING]


def test_rate_limit_propagates_and_marks_nothing() -> None:
    refresh = FakeRefresh()
    refresh.results[6] = GitHubRateLimitError("limit", reset_at=NOW)
    source, clock = _source(refresh)
    entries = [_finished(K5, 7), _finished(K6, 8)]

    with pytest.raises(GitHubRateLimitError):
        source.poll(_ctx(entries))

    del refresh.results[6]
    refresh.calls.clear()
    clock.advance(timedelta(hours=1))
    result = source.poll(_ctx(entries))

    assert sorted(refresh.calls) == [("owner/repo", 5), ("owner/repo", 6)]
    assert result.issues[K5].fetched_at == NOW + timedelta(hours=1)


def test_build_no_longer_listed_leaves_done() -> None:
    # pylint: disable=protected-access
    refresh = FakeRefresh()
    source, _ = _source(refresh)
    source.poll(_ctx([_finished(K5, 7)]))
    assert source._done == {(JOB, 7)}

    source.poll(_ctx([_finished(K6, 8)]))

    assert source._done == {(JOB, 8)}
