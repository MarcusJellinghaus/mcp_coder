"""Tests for the Pull requests without issue group in the hub tree model."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from mcp_coder.hub.core.columns import COLUMNS
from mcp_coder.hub.core.groups import FAVOURITES_KEY, PR_GROUP_KEY, PR_GROUP_LABEL
from mcp_coder.hub.core.labels import load_label_catalogue
from mcp_coder.hub.core.model import GroupKey, GroupNode, HubSnapshot, RowView
from mcp_coder.hub.core.sources.pr_health import UNLINKED_KEY
from tests.hub.builders import DEFAULT_REPO, make_row, make_snapshot
from tests.hub.conftest import FakeEngine

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")

ORDERED_COLUMNS = sorted(COLUMNS, key=lambda c: c.order)
COLUMN_IDS = [c.id for c in ORDERED_COLUMNS]


def _issue(number: int, status: str) -> RowView:
    return make_row(
        key=(DEFAULT_REPO, number),
        title=f"Issue {number}",
        url=f"https://github.com/{DEFAULT_REPO}/issues/{number}",
        status=load_label_catalogue().status(status),
    )


def _pr(number: int, **overrides: Any) -> RowView:
    return make_row(
        key=(DEFAULT_REPO, number),
        title=f"PR {number}",
        url=f"https://github.com/{DEFAULT_REPO}/pull/{number}",
        kind="pr",
        selected_by=("unlinked_prs",),
        **overrides,
    )


def _node(row: RowView) -> GroupNode:
    return GroupNode(key=row.key, label=row.title, row=row, children=[], summary=None)


def _snapshot() -> HubSnapshot:
    favourite = _issue(20, "status-04:plan-review")
    favourites = GroupNode(FAVOURITES_KEY, "Favourites", None, [favourite], None)
    issues = [
        _node(_issue(10, "status-08:ready-pr")),
        _node(_issue(11, "status-01:created")),
    ]
    pr_group = GroupNode(PR_GROUP_KEY, PR_GROUP_LABEL, None, [_pr(3), _pr(2)], None)
    groups = [favourites, *issues, pr_group]
    rows = [
        favourite,
        *(n.row for n in issues if n.row is not None),
        *pr_group.children,
    ]
    return make_snapshot(rows=rows, groups=groups)


def _top_keys(model: Any) -> list[GroupKey]:
    from PySide6.QtCore import QModelIndex

    from mcp_coder.hub.ui.tree_model import KEY_ROLE

    return [
        model.data(model.index(r, 0, QModelIndex()), KEY_ROLE)
        for r in range(model.rowCount(QModelIndex()))
    ]


@pytest.mark.parametrize("column_id", ["status", "issue"])
def test_pr_group_stays_last_under_sort(qtmodeltester: Any, column_id: str) -> None:
    from PySide6.QtCore import Qt

    from mcp_coder.hub.ui.tree_model import HubTreeModel

    model = HubTreeModel(ORDERED_COLUMNS)
    model.apply_snapshot(_snapshot())
    qtmodeltester.check(model, force_py=True)
    assert _top_keys(model)[-1] == PR_GROUP_KEY

    column = COLUMN_IDS.index(column_id)
    for order in (Qt.SortOrder.AscendingOrder, Qt.SortOrder.DescendingOrder):
        model.sort(column, order)
        keys = _top_keys(model)
        assert keys[0] == FAVOURITES_KEY
        assert keys[-1] == PR_GROUP_KEY
        assert len(keys) == 4

    model.sort(-1)
    assert _top_keys(model) == [
        FAVOURITES_KEY,
        (DEFAULT_REPO, 10),
        (DEFAULT_REPO, 11),
        PR_GROUP_KEY,
    ]


def _unlinked_actions(window: Any) -> dict[str, Any]:
    """Return the View → Pull requests without issue actions by label."""
    view = window.menu("View")
    submenus = [
        act.menu()
        for act in view.actions()
        if act.menu() is not None and act.text() == "Pull requests without issue"
    ]
    assert len(submenus) == 1
    return {act.text(): act for act in submenus[0].actions()}


def test_unlinked_submenu_defaults_to_mine(hub_window: Any) -> None:
    actions = _unlinked_actions(hub_window)
    assert list(actions) == ["Mine", "All", "None"]
    assert all(act.isCheckable() for act in actions.values())
    assert [label for label, act in actions.items() if act.isChecked()] == ["Mine"]


def test_unlinked_submenu_saves_choice(hub_window: Any) -> None:
    actions = _unlinked_actions(hub_window)
    actions["All"].trigger()

    assert hub_window.engine.settings.get(UNLINKED_KEY) == "all"
    assert actions["All"].isChecked()
    assert not actions["Mine"].isChecked()


def test_unlinked_submenu_starts_on_saved_mode(
    make_hub_window: Any, tmp_path: Path
) -> None:
    engine = FakeEngine(settings_path=tmp_path / "hub.json")
    engine.settings.update(UNLINKED_KEY, lambda _old: "none", notify=False)

    actions = _unlinked_actions(make_hub_window(engine))
    assert [label for label, act in actions.items() if act.isChecked()] == ["None"]
