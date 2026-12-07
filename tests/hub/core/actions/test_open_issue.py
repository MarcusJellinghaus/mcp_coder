"""Tests for hub.core.actions.open_issue: open the row's issue in the browser."""

from __future__ import annotations

import pytest

from mcp_coder.hub.core.actions import ACTIONS, open_issue
from mcp_coder.hub.core.actions.base import ActionContext
from mcp_coder.hub.core.actions.open_issue import OPEN_ISSUE
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.results import ActionResult
from mcp_coder.hub.core.settings import Settings
from tests.hub.conftest import make_registry, make_row, make_snapshot


def _ctx() -> ActionContext:
    return ActionContext(
        options=HubOptions(),
        settings=Settings({}),
        registry=make_registry("a"),
        snapshot=make_snapshot(),
        repo=None,
    )


def _patch_open(monkeypatch: pytest.MonkeyPatch, returns: bool) -> list[str]:
    calls: list[str] = []

    def fake_open(url: str) -> bool:
        calls.append(url)
        return returns

    monkeypatch.setattr(f"{open_issue.__name__}.webbrowser.open", fake_open)
    return calls


def test_run_opens_issue_url(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _patch_open(monkeypatch, returns=True)
    row = make_row()
    result = OPEN_ISSUE.run(_ctx(), row)
    assert calls == [row.url]
    assert result == ActionResult(ok=True)


def test_run_browser_failure_is_not_ok(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_open(monkeypatch, returns=False)
    row = make_row()
    result = OPEN_ISSUE.run(_ctx(), row)
    assert result.ok is False
    assert result.message == f"could not open {row.url}"


def test_run_without_row_is_not_ok(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _patch_open(monkeypatch, returns=True)
    result = OPEN_ISSUE.run(_ctx(), None)
    assert calls == []
    assert result.ok is False


def test_open_issue_is_registered_row_action() -> None:
    assert OPEN_ISSUE in ACTIONS
    assert OPEN_ISSUE.id == "open_issue"
    assert OPEN_ISSUE.label == "Open issue"
    assert OPEN_ISSUE.scope == "row"
    assert OPEN_ISSUE.busy_label is None
    assert OPEN_ISSUE.applies(make_row(), None, make_snapshot()) is True
