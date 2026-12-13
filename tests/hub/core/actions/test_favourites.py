"""Tests for hub.core.actions.favourites: Star, Unstar and Star an issue…."""

from __future__ import annotations

import pytest

from mcp_coder.hub.core.actions import ACTIONS
from mcp_coder.hub.core.actions.base import (
    Action,
    ActionContext,
    applicable_actions,
)
from mcp_coder.hub.core.actions.favourites import (
    ADD_FAVOURITE,
    ADD_FAVOURITE_DIALOG,
    REMOVE_FAVOURITE,
    AddFavouritePayload,
)
from mcp_coder.hub.core.model import HubSnapshot, RowView
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.results import ActionResult
from mcp_coder.hub.core.rows.favourites import FAVOURITES, LOCAL_FAVOURITES
from mcp_coder.hub.core.settings import Settings
from tests.hub.builders import make_issue, make_registry, make_row, make_snapshot

KEY = ("owner/repo", 1)
FAVOURITE_IDS = {"add_favourite", "remove_favourite"}


def _row(*selected_by: str) -> RowView:
    return make_row(selected_by=selected_by)


def _snapshot(row: RowView, *, state: str = "open") -> HubSnapshot:
    return make_snapshot(rows=[row], issues={KEY: make_issue(1, state=state)})


@pytest.mark.parametrize(
    ("selected_by", "state", "add", "remove"),
    [
        (("active",), "open", True, False),
        (("active",), "closed", False, False),
        ((FAVOURITES,), "open", True, False),
        ((FAVOURITES,), "closed", False, False),
        ((LOCAL_FAVOURITES,), "open", False, True),
        ((FAVOURITES, LOCAL_FAVOURITES), "open", False, True),
        (("active", LOCAL_FAVOURITES), "open", False, True),
    ],
)
def test_applies_per_row_state(
    selected_by: tuple[str, ...], state: str, add: bool, remove: bool
) -> None:
    row = _row(*selected_by)
    snapshot = _snapshot(row, state=state)
    assert ADD_FAVOURITE.applies(row, None, snapshot) is add
    assert REMOVE_FAVOURITE.applies(row, None, snapshot) is remove


def test_add_needs_a_cached_issue() -> None:
    row = _row("active")
    snapshot = make_snapshot(rows=[row], issues={})
    assert ADD_FAVOURITE.applies(row, None, snapshot) is False


def test_neither_applies_without_a_row() -> None:
    snapshot = make_snapshot()
    assert ADD_FAVOURITE.applies(None, None, snapshot) is False
    assert REMOVE_FAVOURITE.applies(None, None, snapshot) is False


@pytest.mark.parametrize("action", [ADD_FAVOURITE, REMOVE_FAVOURITE])
def test_run_is_an_ok_no_op(action: Action) -> None:
    row = _row("active")
    ctx = ActionContext(
        options=HubOptions(),
        settings=Settings({}),
        registry=make_registry("repo"),
        snapshot=_snapshot(row),
        repo=None,
    )
    assert action.run(ctx, row) == ActionResult(ok=True)


def test_both_are_registered_row_actions_without_busy_inline_or_confirm() -> None:
    for action in (ADD_FAVOURITE, REMOVE_FAVOURITE):
        assert action in ACTIONS
        assert action.scope == "row"
        assert action.order == 130
        assert action.busy_label is None
        assert action.inline is False
        assert action.confirm is None
    assert ADD_FAVOURITE.id == "add_favourite"
    assert ADD_FAVOURITE.label == "Star"
    assert REMOVE_FAVOURITE.id == "remove_favourite"
    assert REMOVE_FAVOURITE.label == "Unstar"


def test_add_applies_to_pinned_pr_row_not_starred() -> None:
    row = make_row(key=KEY, kind="pr", selected_by=(FAVOURITES,))
    snapshot = make_snapshot(rows=[row], issues={})
    assert ADD_FAVOURITE.applies(row, None, snapshot) is True
    assert REMOVE_FAVOURITE.applies(row, None, snapshot) is False


@pytest.mark.parametrize(
    ("selected_by", "expected"),
    [
        (("active",), "add_favourite"),
        ((FAVOURITES,), "add_favourite"),
        ((LOCAL_FAVOURITES,), "remove_favourite"),
        ((FAVOURITES, LOCAL_FAVOURITES), "remove_favourite"),
    ],
)
def test_row_menu_lists_exactly_one_of_them(
    selected_by: tuple[str, ...], expected: str
) -> None:
    row = _row(*selected_by)
    actions = applicable_actions(
        ACTIONS, row=row, repo=None, snapshot=_snapshot(row), scope="row"
    )
    assert [a.id for a in actions if a.id in FAVOURITE_IDS] == [expected]


def test_add_favourite_dialog_is_a_registered_global_action() -> None:
    assert ADD_FAVOURITE_DIALOG in ACTIONS
    assert ADD_FAVOURITE_DIALOG.id == "add_favourite_dialog"
    assert ADD_FAVOURITE_DIALOG.label == "Star an issue…"
    assert ADD_FAVOURITE_DIALOG.order == 60
    assert ADD_FAVOURITE_DIALOG.scope == "global"
    assert ADD_FAVOURITE_DIALOG.busy_label is None
    assert ADD_FAVOURITE_DIALOG.applies(None, None, make_snapshot()) is True


def test_add_favourite_dialog_payload_lists_shown_repos_only() -> None:
    registry = make_registry("a", "b", "c")
    ctx = ActionContext(
        options=HubOptions(),
        settings=Settings({"repos": {"b": {"show": False}}}),
        registry=registry,
        snapshot=make_snapshot(),
        repo=None,
    )
    result = ADD_FAVOURITE_DIALOG.run(ctx, None)
    a, _b, c = registry.refs
    assert result == ActionResult(ok=True, payload=AddFavouritePayload(repos=(a, c)))
