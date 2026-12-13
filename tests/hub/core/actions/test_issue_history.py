"""Tests for hub.core.actions.issue_history: the row action ``history``."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

import pytest

from mcp_coder.hub.core import history
from mcp_coder.hub.core.actions import ACTIONS
from mcp_coder.hub.core.actions.base import ActionContext
from mcp_coder.hub.core.actions.issue_history import HISTORY
from mcp_coder.hub.core.history import HistoryPayload
from mcp_coder.hub.core.model import HubSnapshot
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.settings import Settings
from tests.hub.builders import NOW, make_registry, make_row, make_snapshot

PAUSED_UNTIL: datetime = NOW + timedelta(minutes=10)


@dataclass
class FakeLoad:
    """Stands in for ``history.load_history``; records its arguments."""

    payload: HistoryPayload
    calls: list[tuple[Any, ...]] = field(default_factory=list)

    def __call__(self, *args: Any) -> HistoryPayload:
        self.calls.append(args)
        return self.payload


def _patch(monkeypatch: pytest.MonkeyPatch, payload: HistoryPayload) -> FakeLoad:
    fake = FakeLoad(payload)
    monkeypatch.setattr(history, "load_history", fake)
    return fake


def _ctx(snapshot: HubSnapshot | None = None) -> ActionContext:
    return ActionContext(
        options=HubOptions(),
        settings=Settings({}),
        registry=make_registry("repo"),
        snapshot=snapshot if snapshot is not None else make_snapshot(),
        repo=None,
    )


def _payload(
    github_error: str | None = None, jenkins_error: str | None = None
) -> HistoryPayload:
    return HistoryPayload(
        entries=(),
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
    assert HISTORY.inline is False
    assert HISTORY.busy_label == "loading history…"
    assert HISTORY.applies(None, None, make_snapshot()) is True


def test_history_returns_loaded_payload(monkeypatch: pytest.MonkeyPatch) -> None:
    payload = _payload()
    fake = _patch(monkeypatch, payload)
    ctx = _ctx(make_snapshot(paused_until=PAUSED_UNTIL))
    row = make_row()

    result = HISTORY.run(ctx, row)

    assert fake.calls == [(ctx.registry, row.repo_name, row.key, PAUSED_UNTIL)]
    assert result.ok is True
    assert result.payload is payload
    assert not result.issues
    assert not result.memory


def test_history_is_ok_when_both_parts_failed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    payload = _payload(github_error="boom", jenkins_error="down")
    _patch(monkeypatch, payload)

    result = HISTORY.run(_ctx(), make_row())

    assert result.ok is True
    assert result.payload is payload


def test_history_without_row_fails_without_loading(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = _patch(monkeypatch, _payload())

    result = HISTORY.run(_ctx(), None)

    assert result.ok is False
    assert not fake.calls
