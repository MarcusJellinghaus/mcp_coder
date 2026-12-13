"""HubTreeModel.apply_snapshot: signals only for what changed (rule U3)."""

from __future__ import annotations

import dataclasses
from collections.abc import Sequence
from typing import Any

import pytest

from mcp_coder.hub.core.columns import COLUMNS
from mcp_coder.hub.core.groups import FAVOURITES_KEY, iter_rows, leaf
from mcp_coder.hub.core.model import GroupKey, GroupNode, HubSnapshot, RowView
from tests.hub.builders import DEFAULT_REPO, make_row, make_snapshot

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")

ORDERED_COLUMNS = sorted(COLUMNS, key=lambda c: c.order)
_IDS = [c.id for c in ORDERED_COLUMNS]
TITLE_COL = _IDS.index("title")
NEXT_COL = _IDS.index("next_action")


def _row(number: int, **overrides: Any) -> RowView:
    return make_row(
        key=(DEFAULT_REPO, number),
        title=f"Issue {number}",
        url=f"https://github.com/{DEFAULT_REPO}/issues/{number}",
        **overrides,
    )


def _changed(row: RowView, **fields: Any) -> RowView:
    """Return a new rendered row object: ``row`` with ``fields`` replaced."""
    values = {f.name: getattr(row, f.name) for f in dataclasses.fields(row)}
    values.pop("render")
    values.update(fields)
    return make_row(**values)


def _node(row: RowView, children: Sequence[RowView] = ()) -> GroupNode:
    return GroupNode(
        key=row.key,
        label=row.title,
        row=row,
        children=[leaf(child) for child in children],
        summary=None,
    )


def _snap(*groups: GroupNode) -> HubSnapshot:
    rows = [g.row for g in groups if g.row is not None]
    rows += [row for g in groups for row in iter_rows(g)]
    return make_snapshot(rows=rows, groups=tuple(groups))


class _Counter:
    """Counts ``layoutChanged`` and records the ``dataChanged`` top-left keys."""

    def __init__(self, model: Any) -> None:
        from mcp_coder.hub.ui.tree_model import KEY_ROLE

        self.layouts = 0
        self.data: list[GroupKey] = []
        # pylint: disable=no-member  # inherited Qt signals
        model.layoutChanged.connect(self._on_layout)
        model.dataChanged.connect(
            lambda tl, *_: self.data.append(model.data(tl, KEY_ROLE))
        )
        # pylint: enable=no-member

    def _on_layout(self, *_args: Any) -> None:
        self.layouts += 1

    def reset(self) -> None:
        self.layouts = 0
        self.data = []


def _model() -> Any:
    from mcp_coder.hub.ui.tree_model import HubTreeModel

    return HubTreeModel(ORDERED_COLUMNS)


def _children(model: Any, group_row: int) -> list[GroupKey]:
    from PySide6.QtCore import QModelIndex

    from mcp_coder.hub.ui.tree_model import KEY_ROLE

    parent = model.index(group_row, 0, QModelIndex())
    return [
        model.data(model.index(r, 0, parent), KEY_ROLE)
        for r in range(model.rowCount(parent))
    ]


def _top(model: Any) -> list[GroupKey]:
    from PySide6.QtCore import QModelIndex

    from mcp_coder.hub.ui.tree_model import KEY_ROLE

    return [
        model.data(model.index(r, 0, QModelIndex()), KEY_ROLE)
        for r in range(model.rowCount(QModelIndex()))
    ]


def test_same_groups_object_emits_nothing() -> None:
    model = _model()
    first = _snap(_node(_row(1), [_row(2)]), _node(_row(3)))
    model.apply_snapshot(first)
    counter = _Counter(model)
    second = dataclasses.replace(first, footer=())

    model.apply_snapshot(second)

    assert counter.layouts == 0
    assert not counter.data
    assert model.snapshot is second


def test_replaced_row_without_sort_emits_one_data_changed(qtmodeltester: Any) -> None:
    model = _model()
    r1, r2, r3 = _row(1), _row(2), _row(3)
    model.apply_snapshot(_snap(_node(r1, [r2]), _node(r3)))
    counter = _Counter(model)

    model.apply_snapshot(_snap(_node(r1, [_changed(r2, next_action="Run")]), _node(r3)))

    assert counter.layouts == 0
    assert counter.data == [r2.key]
    qtmodeltester.check(model, force_py=True)


def test_sort_on_unchanged_column_skips_layout() -> None:
    model = _model()
    r1, r2, r3 = _row(1), _row(2), _row(3)
    model.apply_snapshot(_snap(_node(r1, [r2, r3])))
    model.sort(TITLE_COL)
    counter = _Counter(model)

    model.apply_snapshot(_snap(_node(r1, [_changed(r2, next_action="Run"), r3])))

    assert counter.layouts == 0
    assert counter.data == [r2.key]


def test_sort_key_change_on_sort_column_relayouts() -> None:
    model = _model()
    r1 = _row(1)
    r2, r3 = _row(2, next_action="a"), _row(3, next_action="b")
    model.apply_snapshot(_snap(_node(r1, [r2, r3])))
    model.sort(NEXT_COL)
    assert _children(model, 0) == [r2.key, r3.key]
    counter = _Counter(model)

    model.apply_snapshot(_snap(_node(r1, [_changed(r2, next_action="c"), r3])))

    assert counter.layouts == 1
    assert _children(model, 0) == [r3.key, r2.key]


def test_row_added_and_removed_relayout() -> None:
    model = _model()
    r1, r2, r3 = _row(1), _row(2), _row(3)
    model.apply_snapshot(_snap(_node(r1, [r2])))
    counter = _Counter(model)

    model.apply_snapshot(_snap(_node(r1, [r2, r3])))
    assert counter.layouts == 1

    model.apply_snapshot(_snap(_node(r1, [r2])))
    assert counter.layouts == 2

    model.apply_snapshot(_snap(_node(r1, [r2]), _node(r3)))
    assert counter.layouts == 3

    model.apply_snapshot(_snap(_node(r1, [r2])))
    assert counter.layouts == 4


def test_child_added_and_removed_in_two_groups(qtmodeltester: Any) -> None:
    model = _model()
    r1, r2, r3, r4, r5, r6 = (_row(n) for n in range(1, 7))
    model.apply_snapshot(_snap(_node(r1, [r2, r3]), _node(r4, [r5])))
    counter = _Counter(model)

    model.apply_snapshot(_snap(_node(r1, [r2]), _node(r4, [r5, r6])))

    assert counter.layouts == 1
    assert _top(model) == [r1.key, r4.key]
    assert _children(model, 0) == [r2.key]
    assert _children(model, 1) == [r5.key, r6.key]
    qtmodeltester.check(model, force_py=True)


def test_group_order_change_relayouts() -> None:
    model = _model()
    r1, r2 = _row(1), _row(2)
    model.apply_snapshot(_snap(_node(r1), _node(r2)))
    counter = _Counter(model)

    model.apply_snapshot(_snap(_node(r2), _node(r1)))

    assert counter.layouts == 1
    assert _top(model) == [r2.key, r1.key]


def test_child_order_change_relayouts_without_sort() -> None:
    model = _model()
    r1, r2, r3 = _row(1), _row(2), _row(3)
    model.apply_snapshot(_snap(_node(r1, [r2, r3])))
    counter = _Counter(model)

    model.apply_snapshot(_snap(_node(r1, [r3, r2])))

    assert counter.layouts == 1
    assert _children(model, 0) == [r3.key, r2.key]


def test_header_row_to_another_issue_relayouts() -> None:
    model = _model()
    r1, r2, r3 = _row(1), _row(2), _row(3)
    key = (DEFAULT_REPO, 99)
    first = GroupNode(key=key, label="group", row=r1, children=[leaf(r3)], summary=None)
    model.apply_snapshot(_snap(first))
    counter = _Counter(model)

    node = GroupNode(key=key, label="group", row=r2, children=[leaf(r3)], summary=None)
    model.apply_snapshot(_snap(node))

    assert counter.layouts == 1
    index = model.index_of(r2.key)
    assert index.isValid() and not index.parent().isValid()
    assert not model.index_of(r1.key).isValid()


def test_header_swapped_with_child_finds_both() -> None:
    model = _model()
    r1, r2 = _row(1), _row(2)
    key = r1.key
    model.apply_snapshot(_snap(_node(r1, [r2])))
    counter = _Counter(model)

    node = GroupNode(key=key, label="group", row=r2, children=[leaf(r1)], summary=None)
    model.apply_snapshot(_snap(node))

    assert counter.layouts == 1
    header = model.index_of(r2.key)
    assert header.isValid() and not header.parent().isValid()
    child = model.index_of(r1.key)
    assert child.isValid() and child.parent() == header


def test_header_lifted_to_favourites_finds_it_as_child() -> None:
    model = _model()
    r1, r2 = _row(1), _row(2)
    model.apply_snapshot(_snap(_node(r1, [r2])))
    counter = _Counter(model)

    favourites = GroupNode(
        key=FAVOURITES_KEY,
        label="Favourites",
        row=None,
        children=[leaf(r1)],
        summary=None,
    )
    group = GroupNode(
        key=r1.key, label="group", row=None, children=[leaf(r2)], summary=None
    )
    model.apply_snapshot(_snap(favourites, group))

    assert counter.layouts == 1
    child = model.index_of(r1.key)
    assert child.isValid()
    assert model.parent(child) == model.index(0, 0)
    assert model.row_view(model.index(1, 0)) is None


def test_header_to_none_without_membership_change_relayouts() -> None:
    model = _model()
    r1, r2 = _row(1), _row(2)
    model.apply_snapshot(_snap(_node(r1, [r2])))
    counter = _Counter(model)

    group = GroupNode(
        key=r1.key, label="group", row=None, children=[leaf(r2)], summary=None
    )
    model.apply_snapshot(make_snapshot(rows=[r2], groups=(group,)))

    assert counter.layouts == 1
    assert model.index_of(r1.key) == model.index(0, 0)
    assert model.row_view(model.index(0, 0)) is None
