"""Tests for hub.core.actions.dependabot: ask dependabot to rebase / recreate."""

from __future__ import annotations

from typing import Any

import pytest

from mcp_coder.hub.core.actions import ACTIONS
from mcp_coder.hub.core.actions import dependabot as dependabot_action
from mcp_coder.hub.core.actions.base import ActionContext
from mcp_coder.hub.core.actions.dependabot import (
    ASK_DEPENDABOT_REBASE,
    ASK_DEPENDABOT_RECREATE,
)
from mcp_coder.hub.core.assess.pr_cell import PR_CELL, PR_NO_LAUNCH, PrCell
from mcp_coder.hub.core.model import CellMap, RowView
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.pr_rows import PR_AUTHOR
from mcp_coder.hub.core.settings import Settings
from tests.hub.builders import DEFAULT_REPO, make_registry, make_row, make_snapshot

KEY = (DEFAULT_REPO, 7)
REPO_URL = "https://github.com/owner/repo"


def _row(
    *,
    author: str = "dependabot[bot]",
    state: str | None = "dirty",
    number: int | None = 7,
    no_launch: bool | None = False,
    **overrides: Any,
) -> RowView:
    cells: dict[str, object] = {
        PR_AUTHOR.name: author,
        PR_CELL.name: PrCell(number=number, mergeable_state=state),
    }
    if no_launch is not None:
        cells[PR_NO_LAUNCH.name] = no_launch
    values: dict[str, Any] = {
        "key": KEY,
        "title": "Bump x",
        "url": f"{REPO_URL}/pull/7",
        "selected_by": ("unlinked_prs",),
        "kind": "pr",
        "cells": CellMap(cells),
    }
    values.update(overrides)
    return make_row(**values)


def _ctx(row: RowView, *, options: HubOptions | None = None) -> ActionContext:
    return ActionContext(
        options=options or HubOptions(),
        settings=Settings({}),
        registry=make_registry("repo"),
        snapshot=make_snapshot(rows=[row], issues={}),
        repo=None,
    )


class _FakeManager:
    """Scripted ``IssueManager`` patched into the action module."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.result: dict[str, Any] | Exception = {"id": 42, "body": ""}
        self.urls: list[str] = []
        self.calls: list[tuple[int, str]] = []
        monkeypatch.setattr(dependabot_action, "IssueManager", self._factory)

    def _factory(self, *, repo_url: str) -> _FakeManager:
        self.urls.append(repo_url)
        return self

    def add_comment(self, issue_number: int, body: str) -> dict[str, Any]:
        """Record the call; return or raise the scripted result."""
        self.calls.append((issue_number, body))
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


@pytest.fixture(name="fake")
def fixture_fake(monkeypatch: pytest.MonkeyPatch) -> _FakeManager:
    """The scripted issue manager."""
    return _FakeManager(monkeypatch)


# ------------------------------------------------------------------ applies


@pytest.mark.parametrize("state", ["dirty", "behind"])
def test_rebase_applies_to_conflicting_or_behind_dependabot_pr(state: str) -> None:
    assert ASK_DEPENDABOT_REBASE.applies(_row(state=state), None, make_snapshot())


@pytest.mark.parametrize("state", ["clean", None])
def test_rebase_does_not_apply_to_up_to_date_pr(state: str | None) -> None:
    row = _row(state=state)
    assert ASK_DEPENDABOT_REBASE.applies(row, None, make_snapshot()) is False


@pytest.mark.parametrize("state", ["clean", "dirty", None])
def test_recreate_applies_to_any_dependabot_pr(state: str | None) -> None:
    row = _row(state=state)
    assert ASK_DEPENDABOT_RECREATE.applies(row, None, make_snapshot()) is True


def test_author_match_is_case_insensitive() -> None:
    row = _row(author="Dependabot[bot]")
    assert ASK_DEPENDABOT_REBASE.applies(row, None, make_snapshot()) is True
    assert ASK_DEPENDABOT_RECREATE.applies(row, None, make_snapshot()) is True


@pytest.mark.parametrize(
    "row",
    [
        pytest.param(_row(author="alice"), id="other-author"),
        pytest.param(_row(author=""), id="unknown-author"),
        pytest.param(_row(kind="issue", selected_by=("mine",)), id="issue-row"),
        pytest.param(_row(no_launch=True), id="no-launch"),
        pytest.param(_row(no_launch=None), id="no-launch-unknown"),
        pytest.param(_row(number=None), id="no-number"),
    ],
)
def test_neither_applies(row: RowView) -> None:
    assert ASK_DEPENDABOT_REBASE.applies(row, None, make_snapshot()) is False
    assert ASK_DEPENDABOT_RECREATE.applies(row, None, make_snapshot()) is False


def test_neither_applies_without_row() -> None:
    assert ASK_DEPENDABOT_REBASE.applies(None, None, make_snapshot()) is False
    assert ASK_DEPENDABOT_RECREATE.applies(None, None, make_snapshot()) is False


def test_recreate_confirm_names_pr_number() -> None:
    assert ASK_DEPENDABOT_RECREATE.confirm is not None
    text = ASK_DEPENDABOT_RECREATE.confirm(_row())
    assert text is not None
    assert "#7" in text
    assert ASK_DEPENDABOT_REBASE.confirm is None


def test_actions_registered_menu_only() -> None:
    for action in (ASK_DEPENDABOT_REBASE, ASK_DEPENDABOT_RECREATE):
        assert action in ACTIONS
        assert action.inline is False
        assert action.scope == "row"
        assert action.busy_label == "asking dependabot…"
    assert ASK_DEPENDABOT_REBASE.label == "Ask dependabot to rebase"
    assert ASK_DEPENDABOT_RECREATE.label == "Ask dependabot to recreate"
    orders = [action.order for action in ACTIONS]
    assert orders.count(ASK_DEPENDABOT_REBASE.order) == 1
    assert orders.count(ASK_DEPENDABOT_RECREATE.order) == 1


# ---------------------------------------------------------------------- run


@pytest.mark.parametrize(
    ("action", "command"),
    [(ASK_DEPENDABOT_REBASE, "rebase"), (ASK_DEPENDABOT_RECREATE, "recreate")],
)
def test_run_posts_command(fake: _FakeManager, action: Any, command: str) -> None:
    row = _row()
    result = action.run(_ctx(row), row)
    assert result.ok is True
    assert result.message == f"asked dependabot to {command}"
    assert fake.calls == [(7, f"@dependabot {command}")]
    assert fake.urls == [REPO_URL]
    assert not result.refresh
    assert not result.force
    assert not result.issues
    assert not result.memory


@pytest.mark.parametrize(
    "returned",
    [
        pytest.param({"id": 0, "body": ""}, id="id-zero"),
        pytest.param({}, id="empty-dict"),
    ],
)
def test_run_swallowed_failure_is_not_ok(
    fake: _FakeManager, returned: dict[str, Any]
) -> None:
    fake.result = returned
    row = _row()
    result = ASK_DEPENDABOT_REBASE.run(_ctx(row), row)
    assert result.ok is False
    assert result.message == "ask dependabot failed — see hub.log"


def test_run_error_is_not_ok(fake: _FakeManager) -> None:
    fake.result = RuntimeError("boom")
    row = _row()
    result = ASK_DEPENDABOT_RECREATE.run(_ctx(row), row)
    assert result.ok is False
    assert result.message == "ask dependabot error: boom"


def test_run_refused_under_no_launch(fake: _FakeManager) -> None:
    row = _row()
    result = ASK_DEPENDABOT_REBASE.run(
        _ctx(row, options=HubOptions(no_launch=True)), row
    )
    assert result.ok is False
    assert "--no-launch" in result.message
    assert not fake.calls


def test_run_without_applicable_row_asks_nothing(fake: _FakeManager) -> None:
    row = _row()
    assert ASK_DEPENDABOT_REBASE.run(_ctx(row), None).message == "nothing to ask"
    other = _row(author="alice")
    result = ASK_DEPENDABOT_RECREATE.run(_ctx(other), other)
    assert result.ok is False
    assert result.message == "nothing to ask"
    assert not fake.calls
