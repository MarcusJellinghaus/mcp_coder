"""Tests for hub.core.app: ``watch_sources`` and ``build_watch_engine``."""

from __future__ import annotations

import json
import logging
from collections.abc import Collection, Mapping
from datetime import timedelta
from pathlib import Path

import pytest

from mcp_coder.config.label_config import (
    build_label_lookups,
    get_labels_config_path,
    load_labels_config,
)
from mcp_coder.hub.core import sources
from mcp_coder.hub.core.app import (
    WatchScope,
    build_watch_engine,
    pr_created_filter,
    watch_sources,
)
from mcp_coder.hub.core.favourite_entries import LOCAL_FAVOURITES_KEY
from mcp_coder.hub.core.model import HubSnapshot, IssueKey
from mcp_coder.hub.core.results import RefreshOutcome, SourceResult
from mcp_coder.hub.core.settings import MemorySettingsStore
from mcp_coder.hub.core.sources import issue_cache
from mcp_coder.hub.core.sources.build_refresh import BuildRefreshSource
from mcp_coder.hub.core.sources.issue_cache import IssueCacheSource
from mcp_coder.hub.core.sources.jenkins import JenkinsSource
from mcp_coder.hub.core.sources.pr_health import PrHealthSource
from mcp_coder.hub.core.sources.rate_limit import RateLimitSource
from mcp_coder.hub.core.sources.sessions import SessionsSource
from mcp_coder.mcp_workspace_github import IssueData
from tests.hub.builders import issue_facts, make_issue, make_registry
from tests.hub.core.sources.test_issue_cache import G2
from tests.hub.core.sources.test_issue_cache import fixture_g2 as fixture_g2
from tests.hub.fakes import FakeClock, FakeSource, SnapshotRecorder, wait_for

KEY: IssueKey = ("owner/repo", 1)


def _has_row(snapshot: HubSnapshot, key: IssueKey) -> bool:
    return any(row.key == key for row in snapshot.rows)


def test_headless_engine_is_read_only(tmp_path: Path) -> None:
    path = tmp_path / "hub.json"
    path.write_text(json.dumps({"view_mode": "all"}), encoding="utf-8")
    saved = path.read_bytes()
    files = sorted(p.name for p in tmp_path.iterdir())
    root_handlers = list(logging.getLogger().handlers)
    clock = FakeClock()
    recorder = SnapshotRecorder()
    engine, scope = build_watch_engine(
        recorder,
        settings_path=path,
        registry_provider=lambda: (make_registry("repo"), None),
        sources=[FakeSource(result=SourceResult(issues=issue_facts(1)))],
        clock=clock,
    )
    assert scope.set_keys([KEY]) == frozenset()
    try:
        engine.start()
        clock.advance(timedelta(minutes=2))
        engine.tick()
        snapshot = recorder.wait(lambda s: _has_row(s, KEY))
        assert snapshot.view_mode.id == "active"
        assert snapshot.cycles == {}
        assert engine.run_action("open_issue", key=KEY).result(5).ok is False
        assert engine.log_handlers == {}
        assert logging.getLogger().handlers == root_handlers
    finally:
        engine.stop()
    assert path.read_bytes() == saved
    assert sorted(p.name for p in tmp_path.iterdir()) == files


def test_runtime_set_keys_shows_new_repo(tmp_path: Path) -> None:
    cache = FakeSource("issue_cache", interval=timedelta(hours=1))
    engine, scope = build_watch_engine(
        lambda _s: None,
        settings_path=tmp_path / "hub.json",
        registry_provider=lambda: (make_registry("a", "b"), None),
        sources=[cache],
        clock=FakeClock(),
    )
    scope.set_keys([("owner/a", 1)])
    try:
        engine.start()
        wait_for(lambda: cache.polls == 1)

        scope.set_keys([("owner/a", 1), ("owner/b", 2)])

        wait_for(lambda: cache.polls == 2)
        assert engine.settings.get(LOCAL_FAVOURITES_KEY) == [
            "owner/a#1",
            "owner/b#2",
        ]
        assert engine.settings.get("repos.b.show") is True
        assert scope.keys() == frozenset({("owner/a", 1), ("owner/b", 2)})
    finally:
        engine.stop()


def test_closed_watched_issue_survives_full_refresh(
    g2: G2, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    del g2
    closed = make_issue(1, state="closed")
    calls: list[tuple[bool, Mapping[str, Collection[int]] | None]] = []

    def build_cached(
        repo_names: list[str],
        sessions: object = None,
        force_refresh: bool = False,
        extra_issues: Mapping[str, Collection[int]] | None = None,
    ) -> tuple[dict[str, dict[int, IssueData]], set[str]]:
        del repo_names, sessions
        calls.append((force_refresh, extra_issues))
        listed = 1 in (extra_issues or {}).get("owner/repo", ())
        return ({"owner/repo": {1: closed}} if listed else {}), set()

    monkeypatch.setattr(issue_cache, "build_cached_issues_by_repo", build_cached)
    scopes: list[WatchScope] = []

    def watched() -> frozenset[IssueKey]:
        return scopes[0].keys()

    engine, scope = build_watch_engine(
        lambda _s: None,
        settings_path=tmp_path / "hub.json",
        registry_provider=lambda: (make_registry("repo"), None),
        sources=[IssueCacheSource(keys=watched, launch_preview=False)],
        clock=FakeClock(),
    )
    scopes.append(scope)
    scope.set_keys([KEY])
    try:
        engine.start()
        wait_for(lambda: len(calls) >= 1)

        # The publish of the poll runs before the refresh future resolves.
        outcome = engine.refresh("issue_cache", full=True).result(5)

        assert outcome is RefreshOutcome.DONE
        assert calls[-1] == (True, {"owner/repo": [1]})
        assert engine.snapshot.issues[KEY]["state"] == "closed"
    finally:
        engine.stop()


def test_watch_sources_are_fresh_and_without_cpu(tmp_path: Path) -> None:
    store = MemorySettingsStore(tmp_path / "hub.json")
    scope = WatchScope(store, lambda: (make_registry("repo"), None))

    built = watch_sources(scope, clock=FakeClock())

    assert [type(source) for source in built] == [
        IssueCacheSource,
        SessionsSource,
        RateLimitSource,
        PrHealthSource,
        JenkinsSource,
        BuildRefreshSource,
    ]
    registered = {id(source) for source in sources.SOURCES}
    assert not any(id(source) in registered for source in built)


def test_pr_created_filter() -> None:
    names = build_label_lookups(load_labels_config(get_labels_config_path()))[
        "id_to_name"
    ]
    select = pr_created_filter()

    created = make_issue(1, labels=[names["pr_created"]])
    other = make_issue(2, labels=[names["created"]])

    assert select(KEY, created) is True
    assert select(("owner/repo", 2), other) is False
