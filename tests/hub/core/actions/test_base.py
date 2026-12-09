"""Tests for hub.core.actions.base: ``applicable_actions``, ``inline_action``."""

from __future__ import annotations

from typing import Any

from mcp_coder.hub.core.actions.base import (
    Action,
    ActionContext,
    ActionScope,
    applicable_actions,
    inline_action,
)
from mcp_coder.hub.core.model import HubSnapshot, RepoName, RowView
from mcp_coder.hub.core.results import ActionResult
from tests.hub.conftest import make_row, make_snapshot

Call = tuple[str, RowView | None, RepoName | None]


def _noop(ctx: ActionContext, row: RowView | None) -> ActionResult:
    del ctx, row
    return ActionResult(ok=True)


def _action(
    action_id: str, scope: ActionScope, calls: list[Call], result: bool = True
) -> Action:
    def applies(
        row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot
    ) -> bool:
        del snapshot
        calls.append((action_id, row, repo))
        return result

    return Action(action_id, action_id, 1, scope, applies=applies, run=_noop)


def test_repo_action_gets_the_repo() -> None:
    calls: list[Call] = []
    action = _action("prune", "repo", calls)
    found = applicable_actions(
        [action],
        row=None,
        repo=RepoName("repo"),
        snapshot=make_snapshot(),
        scope="repo",
    )
    assert found == [action]
    assert calls == [("prune", None, "repo")]


def test_row_and_global_actions_get_no_repo() -> None:
    calls: list[Call] = []
    row = make_row()
    row_action = _action("open", "row", calls)
    global_action = _action("sync", "global", calls)
    snapshot = make_snapshot(rows=[row])
    actions = [row_action, global_action]
    assert applicable_actions(
        actions, row=row, repo=RepoName("repo"), snapshot=snapshot, scope="row"
    ) == [row_action]
    assert applicable_actions(
        actions, row=None, repo=RepoName("repo"), snapshot=snapshot, scope="global"
    ) == [global_action]
    assert calls == [("open", row, None), ("sync", None, None)]


def test_keeps_registry_order_and_drops_non_applying() -> None:
    calls: list[Call] = []
    late = Action("b", "b", 99, "global", applies=lambda *_: True, run=_noop)
    early = Action("a", "a", 1, "global", applies=lambda *_: True, run=_noop)
    skipped = _action("c", "global", calls, result=False)
    other_scope = _action("d", "row", calls)
    found = applicable_actions(
        [late, skipped, other_scope, early],
        row=None,
        repo=None,
        snapshot=make_snapshot(),
        scope="global",
    )
    assert found == [late, early]
    assert [call[0] for call in calls] == ["c"]


# ----------------------------------------------------------- inline_action


def _always(row: RowView | None, repo: RepoName | None, snap: HubSnapshot) -> bool:
    del row, repo, snap
    return True


def _never(row: RowView | None, repo: RepoName | None, snap: HubSnapshot) -> bool:
    del row, repo, snap
    return False


def _inline(
    action_id: str,
    order: int,
    *,
    inline: bool = True,
    scope: ActionScope = "row",
    applies: Any = _always,
) -> Action:
    return Action(
        action_id, action_id, order, scope, applies=applies, run=_noop, inline=inline
    )


def test_inline_action_picks_the_lowest_order_applicable_inline_action() -> None:
    row = make_row()
    actions = [
        _inline("late", 20),
        _inline("early", 10),
        _inline("menu_only", 5, inline=False),
        _inline("skipped", 1, applies=_never),
        _inline("global", 0, scope="global"),
    ]
    chosen = inline_action(actions, row, make_snapshot(rows=[row]))
    assert chosen is not None
    assert chosen.id == "early"


def test_inline_action_none_without_candidates() -> None:
    row = make_row()
    snapshot = make_snapshot(rows=[row])
    actions = [
        _inline("menu_only", 5, inline=False),
        _inline("skipped", 1, applies=_never),
        _inline("global", 0, scope="global"),
    ]
    assert inline_action(actions, row, snapshot) is None
    assert inline_action([], row, snapshot) is None
