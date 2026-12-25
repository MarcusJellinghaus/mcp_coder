"""Tests for hub.core.actions.refresh_issue: quick refresh of one issue."""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import pytest

from mcp_coder.hub.core.actions import ACTIONS, refresh_issue
from mcp_coder.hub.core.actions.base import ActionContext, applicable_actions
from mcp_coder.hub.core.actions.refresh_issue import REFRESH_ISSUE, REFRESH_PR
from mcp_coder.hub.core.engine import HubEngine
from mcp_coder.hub.core.memory import PendingLabel, RowMemory
from mcp_coder.hub.core.model import Fact, HubSnapshot, LinkIndex, RepoName, RowView
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.rate_budget import utc_now
from mcp_coder.hub.core.results import ActionResult, SourceResult
from mcp_coder.hub.core.settings import Settings
from mcp_coder.mcp_workspace_github import GitHubRateLimitError, IssueData
from tests.hub.builders import (
    NOW,
    issue_facts,
    make_issue,
    make_registry,
    make_row,
    make_snapshot,
)
from tests.hub.fakes import EngineFactory, FakeSource, SnapshotRecorder

KEY = ("owner/repo", 1)


class FakeManager:  # pylint: disable=too-few-public-methods
    """Stands in for ``IssueManager``; records its keyword arguments."""

    def __init__(self, **kwargs: Any) -> None:
        self.kwargs = kwargs


@dataclass
class FakeRefresh:
    """Stands in for ``refresh_issue_in_cache``; returns or raises ``outcome``."""

    outcome: IssueData | Exception | None
    calls: list[tuple[Any, Any, int]] = field(default_factory=list)
    threads: list[threading.Thread] = field(default_factory=list)
    called_at: list[datetime] = field(default_factory=list)

    def __call__(
        self, repo_identifier: Any, issue_manager: Any, number: int
    ) -> IssueData | None:
        self.calls.append((repo_identifier, issue_manager, number))
        self.threads.append(threading.current_thread())
        self.called_at.append(utc_now())
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome


def _patch(
    monkeypatch: pytest.MonkeyPatch, outcome: IssueData | Exception | None
) -> FakeRefresh:
    fake = FakeRefresh(outcome)
    monkeypatch.setattr(refresh_issue, "refresh_issue_in_cache", fake)
    monkeypatch.setattr(refresh_issue, "IssueManager", FakeManager)
    return fake


def _ctx(snapshot: HubSnapshot | None = None) -> ActionContext:
    return ActionContext(
        options=HubOptions(),
        settings=Settings({}),
        registry=make_registry("repo"),
        snapshot=make_snapshot() if snapshot is None else snapshot,
        repo=None,
    )


def _start(factory: EngineFactory) -> HubEngine:
    """Start an engine with one source of issue 1 and ``refresh_issue``; wait for it."""
    recorder = SnapshotRecorder()
    src = FakeSource(result=SourceResult(issues=issue_facts(1)))
    engine = factory(sources=[src], actions=[REFRESH_ISSUE], on_snapshot=recorder)
    engine.start()

    def ready(snapshot: HubSnapshot) -> bool:
        state = snapshot.sources.get("src")
        return len(snapshot.rows) == 1 and state is not None and not state.running

    recorder.wait(ready)
    engine.set_view_mode(engine.snapshot.view_mode.id).result(5)
    return engine


def test_refresh_returns_issue_fact_and_memory_update(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    data = make_issue(1, title="Fresh")
    fake = _patch(monkeypatch, data)
    before = utc_now()
    result = REFRESH_ISSUE.run(_ctx(), make_row())
    after = utc_now()

    assert len(fake.calls) == 1
    repo_identifier, manager, number = fake.calls[0]
    assert repo_identifier.full_name == "owner/repo"
    assert isinstance(manager, FakeManager)
    assert manager.kwargs == {"repo_url": "https://github.com/owner/repo"}
    assert number == 1

    assert result.ok is True
    fact = result.issues[KEY]
    read_at = fact.fetched_at
    assert read_at is not None
    assert read_at.tzinfo is not None
    assert before <= read_at <= after
    assert read_at <= fake.called_at[0]
    assert result.issues == {KEY: Fact(data, read_at)}

    memory = RowMemory(
        busy="refreshing…",
        pending_label=PendingLabel("status-04:x"),
        status_first_seen_at=("status-01:created", NOW),
    )
    updated = result.memory[KEY](memory)
    assert updated.busy == "refreshing…"
    assert updated.pending_label == PendingLabel("status-04:x")
    assert updated.status_first_seen_at == ("status-01:created", NOW)
    assert updated.refreshed_at == read_at


@pytest.mark.parametrize(
    "row",
    [
        make_row(),
        make_row(selected_by=("favourite",)),
        make_row(context=True, selected_by=("groups",)),
    ],
    ids=["active", "not-active", "context"],
)
def test_refresh_of_assessed_issue_forces_pr_health(
    monkeypatch: pytest.MonkeyPatch, row: RowView
) -> None:
    data = make_issue(1)
    _patch(monkeypatch, data)
    result = REFRESH_ISSUE.run(_ctx(), row)

    assert result.ok is True
    assert result.force == {"pr_health": frozenset({KEY})}
    assert result.refresh == {"pr_health": False}
    fact = result.issues[KEY]
    assert fact == Fact(data, fact.fetched_at)
    assert result.memory[KEY](RowMemory()).refreshed_at == fact.fetched_at


@pytest.mark.parametrize(
    ("issue", "row", "snapshot"),
    [
        (make_issue(1, state="closed"), make_row(), make_snapshot()),
        (
            make_issue(1),
            make_row(),
            make_snapshot(links=LinkIndex(is_parent=frozenset({KEY}))),
        ),
    ],
    ids=["closed", "parent"],
)
def test_refresh_of_unassessed_issue_does_not_force(
    monkeypatch: pytest.MonkeyPatch,
    issue: IssueData,
    row: RowView,
    snapshot: HubSnapshot,
) -> None:
    _patch(monkeypatch, issue)
    result = REFRESH_ISSUE.run(_ctx(snapshot), row)

    assert result.ok is True
    assert KEY in result.issues
    assert result.force == {}
    assert result.refresh == {}


def test_refresh_of_gone_issue_removes_it(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch(monkeypatch, None)
    result = REFRESH_ISSUE.run(_ctx(), make_row())
    assert result == ActionResult(ok=True, removed_issues=frozenset({KEY}))


@pytest.mark.parametrize(
    "row",
    [None, make_row(repo_name=RepoName("other"))],
    ids=["no-row", "unconfigured-repo"],
)
def test_refresh_guard_fails_without_calling(
    monkeypatch: pytest.MonkeyPatch, row: RowView | None
) -> None:
    fake = _patch(monkeypatch, make_issue(1))
    result = REFRESH_ISSUE.run(_ctx(), row)
    assert result.ok is False
    assert not fake.calls


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (
            GitHubRateLimitError(
                "limit", reset_at=datetime(2026, 1, 1, 14, 5, tzinfo=UTC)
            ),
            "GitHub rate limit, resets at 14:05 UTC",
        ),
        (
            GitHubRateLimitError("limit", reset_at=None),
            "GitHub rate limit, reset time unknown",
        ),
        (RuntimeError("boom"), "boom"),
    ],
    ids=["rate-limit-reset", "rate-limit-unknown", "runtime-error"],
)
def test_refresh_errors_through_engine(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    engine_factory: EngineFactory,
    error: Exception,
    message: str,
) -> None:
    fake = _patch(monkeypatch, error)
    engine = _start(engine_factory)
    with caplog.at_level(logging.WARNING, logger="mcp_coder.hub.core.engine_actions"):
        result = engine.run_action("refresh_issue", key=KEY).result(5)

    assert result.ok is False
    assert result.message == message
    assert len(fake.calls) == 1
    assert fake.threads[0] is not threading.main_thread()
    warnings = [
        record
        for record in caplog.records
        if record.name == "mcp_coder.hub.core.engine_actions"
        and record.levelno == logging.WARNING
    ]
    assert len(warnings) == 1


def test_refresh_issue_is_registered_row_action() -> None:
    assert REFRESH_ISSUE in ACTIONS
    assert REFRESH_ISSUE.id == "refresh_issue"
    assert REFRESH_ISSUE.label == "Refresh issue"
    assert REFRESH_ISSUE.scope == "row"
    assert REFRESH_ISSUE.busy_label == "refreshing…"
    assert REFRESH_ISSUE.applies(None, None, make_snapshot()) is True


def test_row_menu_lists_open_refresh_issue_favourite_and_history() -> None:
    row = make_row()
    labels = [
        action.label
        for action in applicable_actions(
            ACTIONS,
            row=row,
            repo=None,
            snapshot=make_snapshot(rows=[row]),
            scope="row",
        )
    ]
    assert labels == ["Open issue", "Refresh issue", "Star", "History"]


class TestRefreshPr:
    """``refresh_pr``: forces a ``pr_health`` re-check of a PR row's PR."""

    PR_KEY = ("owner/repo", 518)

    def test_run_on_pr_row_forces_and_refreshes_pr_health(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        fake = _patch(monkeypatch, make_issue(1))
        row = make_row(key=self.PR_KEY, kind="pr")
        result = REFRESH_PR.run(_ctx(), row)

        assert result.ok is True
        assert result.force == {"pr_health": frozenset({self.PR_KEY})}
        assert result.refresh == {"pr_health": False}
        assert result.issues == {}
        assert result.memory == {}
        assert not fake.calls

    @pytest.mark.parametrize("row", [None, make_row()], ids=["no-row", "issue-row"])
    def test_run_without_pr_row_fails(self, row: RowView | None) -> None:
        result = REFRESH_PR.run(_ctx(), row)
        assert result.ok is False
        assert result.force == {}
        assert result.refresh == {}

    def test_is_registered_row_action(self) -> None:
        assert REFRESH_PR in ACTIONS
        assert REFRESH_PR.id == "refresh_pr"
        assert REFRESH_PR.label == "Refresh PR"
        assert REFRESH_PR.scope == "row"
        assert REFRESH_PR.busy_label == "refreshing…"
        assert REFRESH_PR.applies(None, None, make_snapshot()) is True
