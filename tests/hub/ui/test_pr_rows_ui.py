"""Tests for the Pull requests without issue group in the hub tree model."""

from __future__ import annotations

from typing import Any

import pytest

from mcp_coder.hub.core.columns import COLUMNS
from mcp_coder.hub.core.groups import FAVOURITES_KEY, PR_GROUP_KEY, PR_GROUP_LABEL
from mcp_coder.hub.core.labels import load_label_catalogue
from mcp_coder.hub.core.model import GroupKey, GroupNode, HubSnapshot, RowView
from tests.hub.conftest import DEFAULT_REPO, make_row, make_snapshot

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
