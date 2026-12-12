"""Tests for hub.core.actions.kept_merged: ``dismiss_merged`` and ``clear_merged``."""

from __future__ import annotations

import dataclasses

import pytest

from mcp_coder.hub.core.actions import ACTIONS
from mcp_coder.hub.core.actions.base import ActionContext, applicable_actions
from mcp_coder.hub.core.actions.issue_history import HISTORY
from mcp_coder.hub.core.actions.kept_merged import CLEAR_MERGED, DISMISS_MERGED
from mcp_coder.hub.core.memory import RowMemory
from mcp_coder.hub.core.model import HubSnapshot, IssueKey, RowView, ViewMode
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.results import ActionResult
from mcp_coder.hub.core.rows.merged import select_kept_merged
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.state import EngineState
from mcp_coder.hub.core.ui_registry import MENU_ENTRIES
from tests.hub.builders import (
    ACTIVE_MODE,
    DEFAULT_REPO,
    make_context,
    make_issue,
    make_registry,
    make_row,
    make_snapshot,
)

KEY1: IssueKey = (DEFAULT_REPO, 1)
KEY2: IssueKey = (DEFAULT_REPO, 2)
KEY3: IssueKey = (DEFAULT_REPO, 3)
REGISTRY = make_registry("repo")
ALL_MODE = ViewMode("all", "All", 30, "all", "colours")


def _row(number: int, selected_by: tuple[str, ...]) -> RowView:
    return make_row(
        key=(DEFAULT_REPO, number),
        title=f"Issue {number}",
        selected_by=selected_by,
        context="active" not in selected_by,
    )


def _ctx(snapshot: HubSnapshot) -> ActionContext:
    return ActionContext(
        options=HubOptions(),
        settings=Settings({}),
        registry=REGISTRY,
        snapshot=snapshot,
        repo=None,
    )


@pytest.mark.parametrize(
    ("row", "expected"),
    [
        (_row(1, ("kept_merged",)), True),
        (_row(1, ("active",)), False),
        (_row(1, ("active", "kept_merged")), False),
        (_row(1, ("all_open",)), False),
        (None, False),
    ],
    ids=["kept", "open_active", "closed_session_row", "all_open", "no_row"],
)
def test_dismiss_applies_only_to_kept_rows(row: RowView | None, expected: bool) -> None:
    snapshot = make_snapshot(rows=[row] if row is not None else [])
    assert DISMISS_MERGED.applies(row, None, snapshot) is expected


def test_dismiss_resets_marker_and_keeps_pr_number() -> None:
    row = _row(1, ("kept_merged",))
    result = DISMISS_MERGED.run(_ctx(make_snapshot(rows=[row])), row)
    assert result.ok is True
    assert set(result.memory) == {KEY1}
    updated = result.memory[KEY1](RowMemory(seen_active_open=True, last_pr_number=12))
    assert updated == RowMemory(seen_active_open=False, last_pr_number=12)


@pytest.mark.parametrize(
    "row", [None, _row(1, ("active",))], ids=["no_row", "not_kept"]
)
def test_dismiss_of_other_rows_fails_without_update(row: RowView | None) -> None:
    result = DISMISS_MERGED.run(_ctx(make_snapshot()), row)
    assert result.ok is False
    assert not result.memory


@pytest.mark.parametrize(
    ("mode", "extra"),
    [(ACTIVE_MODE, ()), (ALL_MODE, (_row(4, ("all_open",)),))],
    ids=["active_view", "all_view"],
)
def test_clear_resets_every_kept_row_in_scope(
    mode: ViewMode, extra: tuple[RowView, ...]
) -> None:
    rows = [
        _row(1, ("kept_merged",)),
        _row(2, ("active",)),
        _row(3, ("kept_merged",)),
        *extra,
    ]
    snapshot = make_snapshot(rows=rows, view_mode=mode)
    result = CLEAR_MERGED.run(_ctx(snapshot), None)
    assert result.ok is True
    assert set(result.memory) == {KEY1, KEY3}
    assert result.message == "cleared 2 merged row(s)"
    updated = result.memory[KEY3](RowMemory(seen_active_open=True, last_pr_number=7))
    assert updated == RowMemory(seen_active_open=False, last_pr_number=7)


def test_clear_without_kept_rows_reports_nothing_to_clear() -> None:
    snapshot = make_snapshot(rows=[_row(2, ("active",))])
    result = CLEAR_MERGED.run(_ctx(snapshot), None)
    assert result == ActionResult(ok=True, message="no merged rows")


def test_clear_always_applies() -> None:
    assert CLEAR_MERGED.applies(None, None, make_snapshot()) is True


@pytest.mark.parametrize("action_id", ["dismiss_merged", "clear_merged"])
def test_merged_action_stops_the_selector_picking_the_key(action_id: str) -> None:
    state = EngineState()
    state.record_seen_active({KEY1})
    state.merge(
        None,
        ActionResult(
            ok=True,
            memory={KEY1: lambda m: dataclasses.replace(m, last_pr_number=12)},
        ),
        registry=REGISTRY,
        replace_globals=False,
    )
    issues = {KEY1: make_issue(1, state="closed")}
    before = select_kept_merged(
        issues, {}, {}, make_context(memory=state.view().memory)
    )
    assert before == {KEY1}

    row = _row(1, ("kept_merged",))
    ctx = _ctx(make_snapshot(rows=[row]))
    action = DISMISS_MERGED if action_id == "dismiss_merged" else CLEAR_MERGED
    result = action.run(ctx, row if action is DISMISS_MERGED else None)
    state.merge(None, result, registry=REGISTRY, replace_globals=False)

    memory = state.view().memory
    assert select_kept_merged(issues, {}, {}, make_context(memory=memory)) == set()
    assert memory[KEY1].last_pr_number == 12


def test_actions_are_registered() -> None:
    assert DISMISS_MERGED in ACTIONS
    assert CLEAR_MERGED in ACTIONS
    assert ACTIONS[-1] is HISTORY
    assert (DISMISS_MERGED.scope, CLEAR_MERGED.scope) == ("row", "global")
    assert (DISMISS_MERGED.label, CLEAR_MERGED.label) == (
        "Dismiss merged/closed issue",
        "Clear merged rows",
    )
    ids = {action.id for action in ACTIONS}
    assert {entry.action_id for entry in MENU_ENTRIES} <= ids
    assert "clear_merged" in {entry.action_id for entry in MENU_ENTRIES}


def test_row_menu_of_kept_row_offers_dismiss_before_history() -> None:
    row = _row(1, ("kept_merged",))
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
    assert labels[-2:] == ["Dismiss merged/closed issue", "History"]
