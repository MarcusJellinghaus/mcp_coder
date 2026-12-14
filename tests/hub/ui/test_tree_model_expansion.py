"""HubTreeModel expansion keys: the key under which a node's collapse is remembered."""

from __future__ import annotations

from typing import Any

import pytest

from mcp_coder.hub.core.columns import COLUMNS
from mcp_coder.hub.core.groups import (
    FAVOURITES_KEY,
    PR_GROUP_KEY,
    PR_GROUP_LABEL,
    iter_rows,
    leaf,
)
from mcp_coder.hub.core.model import (
    GroupKey,
    GroupNode,
    HubSnapshot,
    IssueKey,
    LinkIndex,
    RowView,
)
from tests.hub.builders import DEFAULT_REPO, make_row, make_snapshot

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")

ORDERED_COLUMNS = sorted(COLUMNS, key=lambda c: c.order)
R = DEFAULT_REPO


def _row(number: int) -> RowView:
    return make_row(
        key=(R, number),
        title=f"Issue {number}",
        url=f"https://github.com/{R}/issues/{number}",
    )


def _leaf(number: int) -> GroupNode:
    return leaf(_row(number))


def _parent(
    row: RowView, *children: GroupNode, key: GroupKey | None = None
) -> GroupNode:
    """Return a node headed by ``row`` with ``children``; ``key`` defaults to the row's."""
    return GroupNode(
        key=key if key is not None else row.key,
        label=f"#{row.key[1]} {row.title}",
        row=row,
        children=list(children),
        summary=None,
    )


def _label(key: GroupKey, *children: GroupNode) -> GroupNode:
    """Return a label-only node with ``children``."""
    return GroupNode(
        key=key,
        label=f"#{key[1]} Label",
        row=None,
        children=list(children),
        summary=None,
    )


def _snap(
    *groups: GroupNode, headers: dict[GroupKey, IssueKey | None] | None = None
) -> HubSnapshot:
    rows = [g.row for g in groups if g.row is not None]
    rows += [row for g in groups for row in iter_rows(g)]
    return make_snapshot(
        rows=rows, groups=tuple(groups), links=LinkIndex(headers=headers or {})
    )


def _model(snapshot: HubSnapshot) -> Any:
    from mcp_coder.hub.ui.tree_model import HubTreeModel

    model = HubTreeModel(ORDERED_COLUMNS)
    model.apply_snapshot(snapshot)
    return model


def test_leaf_and_invalid_index_have_no_key() -> None:
    from PySide6.QtCore import QModelIndex

    model = _model(_snap(_leaf(1), _parent(_row(2), _leaf(3))))

    assert model.expansion_key(model.index_of((R, 1))) is None
    assert model.expansion_key(model.index_of((R, 3))) is None
    assert model.expansion_key(QModelIndex()) is None


def test_top_level_group_uses_its_header_key() -> None:
    from PySide6.QtCore import QPersistentModelIndex

    # group key (smallest member 2) differs from the header 5 heading it
    group = _parent(_row(5), _leaf(2), _leaf(7), key=(R, 2))
    model = _model(_snap(group, headers={(R, 2): (R, 5)}))

    top = model.index(0, 0)
    assert model.expansion_key(top) == (R, 5)
    assert model.expansion_key(QPersistentModelIndex(top)) == (R, 5)


def test_top_level_group_without_header_uses_its_node_key() -> None:
    headless = _label((R, 2), _leaf(3))
    absent = _parent(_row(10), _leaf(11))
    model = _model(_snap(headless, absent, headers={(R, 2): None}))

    assert model.expansion_key(model.index(0, 0)) == (R, 2)
    assert model.expansion_key(model.index(1, 0)) == (R, 10)


def test_inner_nodes_use_their_node_key() -> None:
    inner_row = _parent(_row(2), _leaf(3))
    inner_label = _label((R, 50), _leaf(4))
    # the header mapping applies to the top level only
    model = _model(
        _snap(_parent(_row(1), inner_row, inner_label), headers={(R, 2): (R, 9)})
    )
    top = model.index(0, 0)

    assert model.expansion_key(model.index(0, 0, top)) == (R, 2)
    label_index = model.index(1, 0, top)
    assert model.row_view(label_index) is None
    assert model.expansion_key(label_index) == (R, 50)


def test_sentinel_groups_use_their_own_key() -> None:
    favourites = _label(FAVOURITES_KEY, _leaf(1))
    bug = _label(("label:bug", 0), _leaf(2))
    pr_group = GroupNode(PR_GROUP_KEY, PR_GROUP_LABEL, None, [_leaf(3)], None)
    model = _model(_snap(favourites, bug, pr_group))

    keys = [model.expansion_key(model.index(r, 0)) for r in range(3)]
    assert keys == [FAVOURITES_KEY, ("label:bug", 0), PR_GROUP_KEY]


def test_parent_nodes_yields_every_node_with_children() -> None:
    group = _parent(_row(5), _parent(_row(6), _leaf(7)), _leaf(2), key=(R, 2))
    snapshot = _snap(
        _leaf(1),
        group,
        _label(FAVOURITES_KEY, _parent(_row(20), _label((R, 30), _leaf(21)))),
        headers={(R, 2): (R, 5)},
    )
    model = _model(snapshot)

    found = list(model.parent_nodes())

    keys = sorted(key for key, _ in found)
    assert keys == sorted([(R, 5), (R, 6), FAVOURITES_KEY, (R, 20), (R, 30)])
    for key, index in found:
        assert index.isValid()
        assert index.column() == 0
        assert model.rowCount(index) > 0
        assert model.expansion_key(index) == key
