"""Tests for hub.core.app: ``build_engine`` and front-end independence."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from mcp_coder.hub.core import actions, log_handlers, rows, sources
from mcp_coder.hub.core.actions.base import Action, ActionContext
from mcp_coder.hub.core.app import build_engine
from mcp_coder.hub.core.log_handlers import LogHandlerSpec
from mcp_coder.hub.core.model import Fact, HubSnapshot, RepoName, RowView
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.rate_budget import RATE_LIMIT
from mcp_coder.hub.core.results import ActionResult, SourceResult
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.sources.build_refresh import BuildRefreshSource
from mcp_coder.hub.core.sources.cpu import CpuSource
from mcp_coder.hub.core.sources.issue_cache import IssueCacheSource
from mcp_coder.hub.core.sources.jenkins import JenkinsSource
from mcp_coder.hub.core.sources.pr_health import PrHealthSource
from mcp_coder.hub.core.sources.rate_limit import RateLimitSource
from mcp_coder.hub.core.sources.repo_alerts import RepoAlertsSource
from mcp_coder.hub.core.sources.sessions import SessionsSource
from mcp_coder.mcp_workspace_github import RateLimitStatus
from mcp_coder.utils import user_config
from tests.hub.builders import issue_facts, make_registry, select_all
from tests.hub.fakes import FakeSource, wait_for


class FakeFrontEnd:
    """Front end that only receives snapshots and runs actions."""

    def __init__(self) -> None:
        self.snapshots: list[HubSnapshot] = []

    def on_snapshot(self, snapshot: HubSnapshot) -> None:
        """Keep the snapshot."""
        self.snapshots.append(snapshot)

    @property
    def rows(self) -> tuple[RowView, ...]:
        """Rows of the last snapshot."""
        return self.snapshots[-1].rows if self.snapshots else ()


def _greet(_ctx: ActionContext, row: RowView | None) -> ActionResult:
    return ActionResult(ok=True, message=f"hello {row.key[1] if row else '-'}")


def test_front_end_gets_rows_and_an_action_result(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    src = FakeSource(result=SourceResult(issues=issue_facts(1)))
    greet = Action(
        id="greet",
        label="Greet",
        order=1,
        scope="row",
        applies=lambda *_: True,
        run=_greet,
    )
    monkeypatch.setattr(sources, "SOURCES", [src])
    monkeypatch.setattr(actions, "ACTIONS", [greet])
    monkeypatch.setattr(rows, "ROW_SELECTORS", [select_all()])
    front = FakeFrontEnd()
    engine = build_engine(
        HubOptions(),
        front.on_snapshot,
        settings_path=tmp_path / "hub.json",
        registry_provider=lambda: (make_registry("repo"), None),
    )
    try:
        engine.start()
        wait_for(lambda: len(front.rows) == 1)
        row = front.rows[0]
        assert row.key == ("owner/repo", 1)
        assert row.repo_name == "repo"
        result = engine.run_action("greet", key=row.key).result(5)
        assert result.ok is True
        assert result.message == "hello 1"
    finally:
        engine.stop()


def test_log_handlers_read_at_call_time(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    built: list[Settings] = []

    def factory(settings: Settings) -> logging.Handler:
        built.append(settings)
        return logging.NullHandler()

    monkeypatch.setattr(
        log_handlers, "LOG_HANDLERS", [LogHandlerSpec("probe", 1, factory)]
    )
    monkeypatch.setattr(sources, "SOURCES", [])
    engine = build_engine(
        HubOptions(),
        lambda _s: None,
        settings_path=tmp_path / "hub.json",
        registry_provider=lambda: (make_registry("repo"), None),
    )
    try:
        assert list(engine.log_handlers) == ["probe"]
        assert len(built) == 1
        engine.start()
        assert engine.log_handlers["probe"] in logging.getLogger().handlers
    finally:
        engine.stop()
    assert engine.log_handlers["probe"] not in logging.getLogger().handlers


def test_settings_saved_to_the_given_path(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(
        user_config, "get_config_file_path", lambda: tmp_path / "config.toml"
    )
    path = tmp_path / "hub.json"
    engine = build_engine(HubOptions(), lambda _s: None, settings_path=path)
    try:
        engine.set_view_mode("all").result(5)
        engine.settings.flush()
        assert '"view_mode": "all"' in path.read_text(encoding="utf-8")
        assert not engine.snapshot.issues
    finally:
        engine.stop()


def test_default_registry_reads_config_toml(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    config = tmp_path / "config.toml"
    config.write_text(
        '[coordinator.repos.coder]\nrepo_url = "https://github.com/owner/coder.git"\n'
        "[coordinator.repos.broken]\nauto_merge = true\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(user_config, "get_config_file_path", lambda: config)
    monkeypatch.setattr(sources, "SOURCES", [])
    front = FakeFrontEnd()
    engine = build_engine(
        HubOptions(), front.on_snapshot, settings_path=tmp_path / "hub.json"
    )
    try:
        engine.start()
        wait_for(lambda: bool(front.snapshots) and bool(front.snapshots[-1].repos))
        repos = front.snapshots[-1].repos
        assert set(repos) == {"coder", "broken"}
        assert repos[RepoName("coder")].error is None
        assert repos[RepoName("broken")].error == "repo_url missing"
        assert front.snapshots[-1].config_error is None
    finally:
        engine.stop()


def test_sources_are_registered() -> None:
    assert [type(source) for source in sources.SOURCES] == [
        IssueCacheSource,
        SessionsSource,
        RateLimitSource,
        PrHealthSource,
        JenkinsSource,
        BuildRefreshSource,
        CpuSource,
        RepoAlertsSource,
    ]


def test_build_engine_pauses_github_sources_on_low_budget(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    now = datetime.now(UTC)
    status = RateLimitStatus(5000, 100, 4900, now + timedelta(hours=1), now)
    budget = FakeSource(
        "budget",
        result=SourceResult(global_facts={RATE_LIMIT: Fact({"core": status}, now)}),
    )
    gh = FakeSource("gh", cost="github")
    monkeypatch.setattr(sources, "SOURCES", [budget, gh])
    engine = build_engine(
        HubOptions(),
        lambda _s: None,
        settings_path=tmp_path / "hub.json",
        registry_provider=lambda: (make_registry("repo"), None),
    )
    try:
        engine.start()
        wait_for(lambda: RATE_LIMIT in engine.snapshot.global_facts and gh.polls == 1)
        engine.tick()
        engine.set_view_mode(engine.snapshot.view_mode.id).result(5)
        assert engine.snapshot.sources["gh"].next_due is None
    finally:
        engine.stop()
