"""Tests for hub.core.sources.build_refresh: the ``keys`` switch."""

from __future__ import annotations

from typing import cast

from mcp_coder.hub.core.model import IssueKey
from mcp_coder.hub.core.sources.build_refresh import BuildRefreshSource
from mcp_coder.mcp_workspace_github import IssueManager
from tests.hub.core.sources import test_build_refresh_started as started
from tests.hub.core.sources.test_build_refresh import (
    K5,
    K6,
    FakeManagers,
    FakeRefresh,
    _ctx,
    _finished,
)
from tests.hub.fakes import FakeClock


def _watch_source(refresh: FakeRefresh, *keys: IssueKey) -> BuildRefreshSource:
    watched = frozenset(keys)
    return BuildRefreshSource(
        refresh=refresh,
        manager_factory=FakeManagers(),
        clock=FakeClock(),
        keys=lambda: watched,
    )


def test_finished_build_of_watched_key_refreshed_without_active_keys() -> None:
    refresh = FakeRefresh()
    source = _watch_source(refresh, K6)

    result = source.poll(_ctx([_finished(K5, 100), _finished(K6, 101)], active=()))

    assert refresh.calls == [("owner/repo", 6)]
    assert set(result.issues) == {K6}


def test_empty_watched_set_refreshes_nothing_even_when_active() -> None:
    refresh = FakeRefresh()
    source = _watch_source(refresh)

    result = source.poll(_ctx([_finished(K5, 100), _finished(K6, 101)]))

    assert not refresh.calls
    assert not result.issues


def test_started_build_of_watched_non_active_key_is_read() -> None:
    refresh = started.FakeRefresh()
    source = BuildRefreshSource(
        refresh=refresh,
        manager_factory=lambda url: cast(IssueManager, object()),
        clock=FakeClock(),
        keys=lambda: frozenset({started.K5}),
    )

    result = source.poll(started._ctx([started.PAIR], active=()))

    assert refresh.calls == [("owner/repo", 5)]
    assert set(result.issues) == {started.K5}
