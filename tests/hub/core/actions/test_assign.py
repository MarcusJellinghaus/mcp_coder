"""Tests for hub.core.actions.assign: the "Assign to me" / "Unassign me" actions."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import pytest

from mcp_coder.config.label_config import StatusInfo, VSCodeClaude
from mcp_coder.hub.core.actions import ACTIONS, assign
from mcp_coder.hub.core.actions.assign import ASSIGN_CONFIRM, ASSIGN_ME, UNASSIGN_ME
from mcp_coder.hub.core.actions.base import ActionContext
from mcp_coder.hub.core.actions.refresh_issue import REFRESH_ISSUE, REFRESH_PR
from mcp_coder.hub.core.assess.interactive_session import SESSION_CELL, SessionCell
from mcp_coder.hub.core.memory import RowMemory
from mcp_coder.hub.core.model import CellMap, Fact, HubSnapshot, RowView
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.sources.issue_cache import ME
from mcp_coder.hub.core.sources.issue_cache import SOURCE_NAME as ISSUE_CACHE
from mcp_coder.mcp_workspace_github import IssueData
from tests.hub.builders import NOW, make_issue, make_registry, make_row, make_snapshot

KEY = ("owner/repo", 1)
LOGIN = "Marcus"


def _status(eligible: bool = True) -> StatusInfo:
    return StatusInfo(
        name="status-01:created",
        internal_id="created",
        short="created",
        color="ffffff",
        description="",
        category="human_action",
        default=True,
        vscodeclaude=(
            VSCodeClaude(
                emoji="📝",
                display_name="CREATED",
                stage_short="new",
                commands=("/issue_analyse",),
            )
            if eligible
            else None
        ),
    )


def _cell(*, no_launch: bool = False, launch_interactive: bool = True) -> SessionCell:
    return SessionCell(
        folder=None,
        git=None,
        active=None,
        to_be_deleted=False,
        session_count=0,
        kind=None,
        no_launch=no_launch,
        capacity=None,
        open_mode=None,
        can_delete=False,
        launch_interactive=launch_interactive,
    )


def _row(cell: SessionCell | None = None, **overrides: Any) -> RowView:
    values: dict[str, Any] = {
        "status": _status(),
        "cells": CellMap({SESSION_CELL.name: cell if cell is not None else _cell()}),
    }
    values.update(overrides)
    return make_row(**values)


def _snapshot(
    row: RowView,
    *,
    me: str | None = LOGIN,
    with_me: bool = True,
    state: str = "open",
) -> HubSnapshot:
    global_facts = {ME: Fact(me, NOW)} if with_me else {}
    return make_snapshot(
        rows=[row],
        issues={KEY: make_issue(1, state=state)},
        global_facts=global_facts,
    )


def _ctx(row: RowView, *, no_launch: bool = False) -> ActionContext:
    return ActionContext(
        options=HubOptions(no_launch=no_launch),
        settings=Settings({}),
        registry=make_registry("repo"),
        snapshot=_snapshot(row),
        repo=None,
    )


@dataclass
class FakeGitHub:
    """Stands in for ``IssueManager`` and ``refresh_issue_in_cache``."""

    edited: IssueData | Exception
    refreshed: IssueData | Exception | None
    edit_calls: list[tuple[int, dict[str, Any]]] = field(default_factory=list)
    managers: list[dict[str, Any]] = field(default_factory=list)
    refresh_calls: list[tuple[Any, Any, int]] = field(default_factory=list)

    def manager(self, **kwargs: Any) -> Any:
        self.managers.append(kwargs)
        fake = self

        class _Manager:  # pylint: disable=too-few-public-methods
            def edit_issue(self, issue_number: int, **edits: Any) -> IssueData:
                fake.edit_calls.append((issue_number, edits))
                if isinstance(fake.edited, Exception):
                    raise fake.edited
                return fake.edited

        return _Manager()

    def refresh(
        self, repo_identifier: Any, issue_manager: Any, number: int
    ) -> IssueData | None:
        self.refresh_calls.append((repo_identifier, issue_manager, number))
        if isinstance(self.refreshed, Exception):
            raise self.refreshed
        return self.refreshed


def _patch(
    monkeypatch: pytest.MonkeyPatch,
    *,
    edited: IssueData | Exception | None = None,
    refreshed: IssueData | Exception | None = None,
) -> FakeGitHub:
    fake = FakeGitHub(
        edited=edited if edited is not None else make_issue(1, assignees=[LOGIN]),
        refreshed=refreshed,
    )
    monkeypatch.setattr(assign, "IssueManager", fake.manager)
    monkeypatch.setattr(assign, "refresh_issue_in_cache", fake.refresh)
    return fake


# --- applies -----------------------------------------------------------------


def test_applies_to_unassigned_open_row_with_me() -> None:
    row = _row()
    assert ASSIGN_ME.applies(row, None, _snapshot(row)) is True


@pytest.mark.parametrize(
    ("row", "snapshot_kwargs"),
    [
        (_row(assignment="me"), {}),
        (_row(assignment="other"), {}),
        (_row(), {"state": "closed"}),
        (_row(), {"with_me": False}),
        (_row(), {"me": ""}),
        (_row(), {"me": None}),
        (_row(_cell(no_launch=True)), {}),
        (_row(cells=CellMap()), {}),
    ],
    ids=[
        "assigned-me",
        "assigned-other",
        "closed",
        "no-me-fact",
        "empty-me",
        "none-me",
        "no-launch",
        "no-session-cell",
    ],
)
def test_applies_false(row: RowView, snapshot_kwargs: dict[str, Any]) -> None:
    assert ASSIGN_ME.applies(row, None, _snapshot(row, **snapshot_kwargs)) is False


def test_applies_false_without_row_or_issue() -> None:
    row = _row()
    assert ASSIGN_ME.applies(None, None, _snapshot(row)) is False
    snapshot = make_snapshot(rows=[row], issues={}, global_facts={ME: Fact(LOGIN, NOW)})
    assert ASSIGN_ME.applies(row, None, snapshot) is False


# --- confirm -----------------------------------------------------------------


def test_confirm_when_launch_interactive_and_eligible() -> None:
    assert ASSIGN_ME.confirm is not None
    assert ASSIGN_ME.confirm(_row()) == ASSIGN_CONFIRM


@pytest.mark.parametrize(
    "row",
    [
        _row(_cell(launch_interactive=False)),
        _row(status=None),
        _row(status=_status(eligible=False)),
        _row(held=True),
        _row(cells=CellMap()),
        None,
    ],
    ids=["launch-off", "no-status", "not-eligible", "held", "no-cell", "no-row"],
)
def test_confirm_none(row: RowView | None) -> None:
    assert ASSIGN_ME.confirm is not None
    assert ASSIGN_ME.confirm(row) is None


# --- run ---------------------------------------------------------------------


def test_run_success_returns_refreshed_issue(monkeypatch: pytest.MonkeyPatch) -> None:
    refreshed = make_issue(1, assignees=[LOGIN], title="Fresh")
    fake = _patch(monkeypatch, refreshed=refreshed)
    row = _row()
    result = ASSIGN_ME.run(_ctx(row), row)

    assert result.ok is True
    assert result.message == f"assigned #1 to @{LOGIN}"
    assert fake.managers == [{"repo_url": "https://github.com/owner/repo"}]
    assert fake.edit_calls == [(1, {"add_assignees": [LOGIN]})]
    assert len(fake.refresh_calls) == 1
    repo_identifier, _, number = fake.refresh_calls[0]
    assert repo_identifier.full_name == "owner/repo"
    assert number == 1
    fact = result.issues[KEY]
    assert fact.value == refreshed
    assert fact.fetched_at is not None
    assert result.refresh == {ISSUE_CACHE: False}
    updated = result.memory[KEY](RowMemory())
    assert updated.refreshed_at == fact.fetched_at


def test_run_success_without_cache_entry_patches_snapshot_issue(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch(
        monkeypatch,
        edited=make_issue(1, assignees=["other", LOGIN.lower()]),
        refreshed=None,
    )
    row = _row()
    result = ASSIGN_ME.run(_ctx(row), row)

    assert result.ok is True
    expected = {**make_issue(1), "assignees": ["other", LOGIN.lower()]}
    assert result.issues[KEY].value == expected
    assert result.refresh == {ISSUE_CACHE: False}


def test_run_refresh_failure_after_assign_is_still_ok(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch(
        monkeypatch,
        edited=make_issue(1, assignees=[LOGIN]),
        refreshed=RuntimeError("cache"),
    )
    row = _row()
    result = ASSIGN_ME.run(_ctx(row), row)

    assert result.ok is True
    assert result.message == f"assigned #1 to @{LOGIN} — cache refresh failed: cache"
    expected = {**make_issue(1), "assignees": [LOGIN]}
    assert result.issues[KEY].value == expected
    assert not result.refresh
    assert KEY in result.memory


@pytest.mark.parametrize(
    ("edited", "refreshed"),
    [
        (RuntimeError("boom"), None),
        (make_issue(0, assignees=[LOGIN]), None),
        (make_issue(1, assignees=["other"]), None),
    ],
    ids=["edit-raises", "number-zero", "me-missing"],
)
def test_run_failures(
    monkeypatch: pytest.MonkeyPatch,
    edited: IssueData | Exception,
    refreshed: IssueData | Exception | None,
) -> None:
    _patch(monkeypatch, edited=edited, refreshed=refreshed)
    row = _row()
    result = ASSIGN_ME.run(_ctx(row), row)

    assert result.ok is False
    assert result.message
    assert not result.issues
    assert not result.memory
    assert not result.refresh


def test_run_no_launch_fails_without_calls(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _patch(monkeypatch)
    row = _row()
    result = ASSIGN_ME.run(_ctx(row, no_launch=True), row)

    assert result.ok is False
    assert result.message == "assign disabled (--no-launch)"
    assert not fake.managers
    assert not fake.edit_calls
    assert not fake.refresh_calls


@pytest.mark.parametrize(
    "row",
    [None, _row(assignment="me"), _row(repo_name="other")],
    ids=["no-row", "assigned", "unconfigured-repo"],
)
def test_run_nothing_to_assign(
    monkeypatch: pytest.MonkeyPatch, row: RowView | None
) -> None:
    fake = _patch(monkeypatch)
    result = ASSIGN_ME.run(_ctx(_row()), row)

    assert result.ok is False
    assert result.message == "nothing to assign"
    assert not fake.edit_calls


# --- unassign ----------------------------------------------------------------


def test_unassign_applies_to_my_open_row() -> None:
    row = _row(assignment="me")
    assert UNASSIGN_ME.applies(row, None, _snapshot(row)) is True


@pytest.mark.parametrize(
    ("row", "snapshot_kwargs"),
    [
        (_row(assignment="none"), {}),
        (_row(assignment="other"), {}),
        (_row(assignment="me"), {"state": "closed"}),
        (_row(assignment="me"), {"with_me": False}),
        (_row(assignment="me"), {"me": ""}),
        (_row(_cell(no_launch=True), assignment="me"), {}),
        (_row(assignment="me", cells=CellMap()), {}),
    ],
    ids=[
        "unassigned",
        "assigned-other",
        "closed",
        "no-me-fact",
        "empty-me",
        "no-launch",
        "no-session-cell",
    ],
)
def test_unassign_applies_false(row: RowView, snapshot_kwargs: dict[str, Any]) -> None:
    assert UNASSIGN_ME.applies(row, None, _snapshot(row, **snapshot_kwargs)) is False


def test_unassign_run_success(monkeypatch: pytest.MonkeyPatch) -> None:
    refreshed = make_issue(1, assignees=["other"], title="Fresh")
    fake = _patch(
        monkeypatch, edited=make_issue(1, assignees=["other"]), refreshed=refreshed
    )
    row = _row(assignment="me")
    result = UNASSIGN_ME.run(_ctx(row), row)

    assert result.ok is True
    assert result.message == f"unassigned @{LOGIN} from #1"
    assert fake.edit_calls == [(1, {"remove_assignees": [LOGIN]})]
    assert len(fake.refresh_calls) == 1
    fact = result.issues[KEY]
    assert fact.value == refreshed
    assert result.refresh == {ISSUE_CACHE: False}
    updated = result.memory[KEY](RowMemory())
    assert updated.refreshed_at == fact.fetched_at


def test_unassign_run_fails_when_still_assigned(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch(monkeypatch, edited=make_issue(1, assignees=[LOGIN.lower()]))
    row = _row(assignment="me")
    result = UNASSIGN_ME.run(_ctx(row), row)

    assert result.ok is False
    assert result.message == f"GitHub did not unassign @{LOGIN}"
    assert not result.issues
    assert not result.memory
    assert not result.refresh


def test_unassign_run_no_launch(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _patch(monkeypatch)
    row = _row(assignment="me")
    result = UNASSIGN_ME.run(_ctx(row, no_launch=True), row)

    assert result.ok is False
    assert result.message == "unassign disabled (--no-launch)"
    assert not fake.managers
    assert not fake.edit_calls
    assert not fake.refresh_calls


@pytest.mark.parametrize(
    "row",
    [None, _row(assignment="none"), _row(assignment="me", repo_name="other")],
    ids=["no-row", "unassigned", "unconfigured-repo"],
)
def test_unassign_run_nothing_to_unassign(
    monkeypatch: pytest.MonkeyPatch, row: RowView | None
) -> None:
    fake = _patch(monkeypatch)
    result = UNASSIGN_ME.run(_ctx(_row(assignment="me")), row)

    assert result.ok is False
    assert result.message == "nothing to unassign"
    assert not fake.edit_calls


# --- registry ----------------------------------------------------------------


def test_assign_me_follows_refresh_actions_in_actions() -> None:
    index = ACTIONS.index(REFRESH_ISSUE)
    assert ACTIONS[index + 1] is REFRESH_PR
    assert ACTIONS[index + 2] is ASSIGN_ME
    assert ASSIGN_ME.id == "assign_me"
    assert ASSIGN_ME.label == "Assign to me"
    assert ASSIGN_ME.scope == "row"
    assert ASSIGN_ME.busy_label == "assigning…"
    orders = [action.order for action in ACTIONS]
    assert orders.count(ASSIGN_ME.order) == 2


def test_unassign_me_follows_assign_me_in_actions() -> None:
    assert ACTIONS[ACTIONS.index(ASSIGN_ME) + 1] is UNASSIGN_ME
    assert UNASSIGN_ME.id == "unassign_me"
    assert UNASSIGN_ME.label == "Unassign me"
    assert UNASSIGN_ME.scope == "row"
    assert UNASSIGN_ME.confirm is None
    assert UNASSIGN_ME.busy_label == "unassigning…"
