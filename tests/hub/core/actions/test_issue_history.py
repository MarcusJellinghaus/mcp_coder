"""Tests for hub.core.actions.issue_history: the row action ``history``."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

import pytest

from mcp_coder.hub.core.actions import ACTIONS
from mcp_coder.hub.core.actions.base import ActionContext
from mcp_coder.hub.core.actions.issue_history import HISTORY
from mcp_coder.hub.core.model import HubSnapshot, RepoName
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.settings import Settings
from mcp_coder.services.issue_timeline import load as timeline_load
from mcp_coder.services.issue_timeline.timeline import IssueTimeline
from tests.hub.builders import NOW, make_registry, make_row, make_snapshot

PAUSED_UNTIL: datetime = NOW + timedelta(minutes=10)


@dataclass
class FakeLoad:
    """Stands in for ``timeline_load.load_timeline``; records its arguments."""

    timeline: IssueTimeline
    calls: list[tuple[Any, ...]] = field(default_factory=list)

    def __call__(self, *args: Any) -> IssueTimeline:
        self.calls.append(args)
        return self.timeline


def _patch(monkeypatch: pytest.MonkeyPatch, timeline: IssueTimeline) -> FakeLoad:
    fake = FakeLoad(timeline)
    monkeypatch.setattr(timeline_load, "load_timeline", fake)
    return fake


def _ctx(snapshot: HubSnapshot | None = None) -> ActionContext:
    return ActionContext(
        options=HubOptions(),
        settings=Settings({}),
        registry=make_registry("repo"),
        snapshot=snapshot if snapshot is not None else make_snapshot(),
        repo=None,
    )


def _timeline(
    github_error: str | None = None, jenkins_error: str | None = None
) -> IssueTimeline:
    return IssueTimeline(
        rows=(),
        now=NOW,
        github_error=github_error,
        jenkins_error=jenkins_error,
        jenkins_note=None if jenkins_error else "last 100 builds searched",
    )


def test_history_is_registered_before_dependency_chart() -> None:
    assert ACTIONS[-2] is HISTORY
    assert HISTORY.id == "history"
    assert HISTORY.label == "History"
    assert HISTORY.order == 130
    assert HISTORY.scope == "row"
    assert HISTORY.busy_label == "loading history…"
    assert HISTORY.long_running is True
    assert HISTORY.applies(None, None, make_snapshot()) is True


def test_history_returns_loaded_timeline(monkeypatch: pytest.MonkeyPatch) -> None:
    timeline = _timeline()
    fake = _patch(monkeypatch, timeline)
    ctx = _ctx(make_snapshot(paused_until=PAUSED_UNTIL))
    row = make_row()
    ref = ctx.registry.by_name("repo")
    assert ref is not None

    result = HISTORY.run(ctx, row)

    assert len(fake.calls) == 1
    args = fake.calls[0]
    assert args[:5] == (
        "repo",
        ref.repo_url,
        ref.executor_job_path,
        row.key[1],
        PAUSED_UNTIL,
    )
    assert isinstance(args[5], datetime)
    assert args[5].tzinfo is not None
    assert result.ok is True
    assert result.payload is timeline
    assert not result.issues
    assert not result.memory


def test_history_is_ok_when_both_parts_failed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    timeline = _timeline(github_error="boom", jenkins_error="down")
    _patch(monkeypatch, timeline)

    result = HISTORY.run(_ctx(), make_row())

    assert result.ok is True
    assert result.payload is timeline


def test_history_without_row_fails_without_loading(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = _patch(monkeypatch, _timeline())

    result = HISTORY.run(_ctx(), None)

    assert result.ok is False
    assert not fake.calls


def test_history_of_unconfigured_repo_fails_without_loading(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = _patch(monkeypatch, _timeline())

    result = HISTORY.run(_ctx(), make_row(repo_name=RepoName("other")))

    assert result.ok is False
    assert result.message == "repo other not configured"
    assert not fake.calls
