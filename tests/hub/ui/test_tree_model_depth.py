"""HubTreeModel at any depth: indexes, incremental apply, reorder, sort, styling."""

from __future__ import annotations

from typing import Any

import pytest

from mcp_coder.hub.core.columns import COLUMNS
from mcp_coder.hub.core.groups import (
    FAVOURITES_KEY,
    PR_GROUP_KEY,
    PR_GROUP_LABEL,
    header_text,
    iter_rows,
    leaf,
)
from mcp_coder.hub.core.model import (
    Attention,
    GroupKey,
    GroupNode,
    HubSnapshot,
    RowView,
)
from tests.hub.builders import DEFAULT_REPO, make_row, make_snapshot

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")

ORDERED_COLUMNS = sorted(COLUMNS, key=lambda c: c.order)
COL = {c.id: i for i, c in enumerate(ORDERED_COLUMNS)}
R = DEFAULT_REPO


def _row(number: int, title: str | None = None, **overrides: Any) -> RowView:
    return make_row(
        key=(R, number),
        title=title if title is not None else f"Issue {number}",
        url=f"https://github.com/{R}/issues/{number}",
        **overrides,
    )


def _leaf(number: int, title: str | None = None) -> GroupNode:
    return leaf(_row(number, title))


def _parent(row: RowView, *children: GroupNode, **fields: Any) -> GroupNode:
    """Return a node headed by ``row`` with ``children``."""
    return GroupNode(
        key=row.key,
        label=f"#{row.key[1]} {row.title}",
        row=row,
        children=list(children),
        summary=None,
        **fields,
    )


def _label(key: GroupKey, *children: GroupNode, **fields: Any) -> GroupNode:
    """Return a label-only node with ``children``."""
    return GroupNode(
        key=key,
        label=f"#{key[1]} Label",
        row=None,
        children=list(children),
        summary=None,
        **fields,
    )


def _snap(*groups: GroupNode) -> HubSnapshot:
    rows = [g.row for g in groups if g.row is not None]
    rows += [row for g in groups for row in iter_rows(g)]
    return make_snapshot(rows=rows, groups=tuple(groups))


def _model() -> Any:
    from mcp_coder.hub.ui.tree_model import HubTreeModel

    return HubTreeModel(ORDERED_COLUMNS)


def _key(model: Any, index: Any) -> GroupKey:
    from mcp_coder.hub.ui.tree_model import KEY_ROLE

    key: GroupKey = model.data(index, KEY_ROLE)
    return key


def _numbers(model: Any, parent: Any = None) -> list[int]:
    """Return the key numbers of ``parent``'s children in display order."""
    from PySide6.QtCore import QModelIndex

    parent = parent if parent is not None else QModelIndex()
    return [
        _key(model, model.index(r, 0, parent))[1] for r in range(model.rowCount(parent))
    ]


def _view(qtbot: Any, model: Any) -> Any:
    from PySide6.QtWidgets import QTreeView

    view = QTreeView()
    qtbot.addWidget(view)
    view.setModel(model)
    return view


class _Signals:
    """Records the structural, layout and data signals of a model."""

    def __init__(self, model: Any) -> None:
        self.inserted: list[tuple[GroupKey | None, int, int]] = []
        self.removed: list[tuple[GroupKey | None, int, int]] = []
        self.layouts = 0
        self.data: list[GroupKey] = []
        # pylint: disable=no-member  # inherited Qt signals
        model.rowsInserted.connect(
            lambda p, first, last: self.inserted.append(
                (self._parent(model, p), first, last)
            )
        )
        model.rowsRemoved.connect(
            lambda p, first, last: self.removed.append(
                (self._parent(model, p), first, last)
            )
        )
        model.layoutChanged.connect(self._on_layout)
        model.dataChanged.connect(lambda tl, *_: self.data.append(_key(model, tl)))
        # pylint: enable=no-member

    @staticmethod
    def _parent(model: Any, parent: Any) -> GroupKey | None:
        return _key(model, parent) if parent.isValid() else None

    def _on_layout(self, *_args: Any) -> None:
        self.layouts += 1

    def quiet(self) -> bool:
        return not (self.inserted or self.removed or self.layouts or self.data)


def test_three_levels_round_trip(qtmodeltester: Any) -> None:
    from PySide6.QtCore import QModelIndex

    model = _model()
    r1, r2 = _row(1), _row(2)
    model.apply_snapshot(
        _snap(_parent(r1, _parent(r2, _leaf(3), _leaf(4)), _leaf(5)), _leaf(6))
    )
    qtmodeltester.check(model, force_py=True)

    top = model.index(0, 0, QModelIndex())
    depth2 = model.index(0, 0, top)
    depth3 = model.index(1, 0, depth2)
    assert [model.rowCount(i) for i in (top, depth2, depth3)] == [2, 2, 0]
    assert depth3.parent() == depth2
    assert depth2.parent() == top
    assert not top.parent().isValid()
    assert model.row_view(depth2) is r2
    assert model.row_view(depth3).key == (R, 4)
    assert model.index_of((R, 4)) == depth3
    assert model.index_of((R, 2)) == depth2
    assert model.index(1, COL["title"], depth2).parent() == depth2


def test_apply_inserts_and_removes_at_depth(qtmodeltester: Any) -> None:
    model = _model()
    r1, r2, r3 = _row(1), _row(2), _row(3)
    model.apply_snapshot(_snap(_parent(r1, _parent(r2, leaf(r3)), _leaf(5))))
    signals = _Signals(model)

    model.apply_snapshot(_snap(_parent(r1, _parent(r2, leaf(r3), _leaf(4)))))

    assert signals.removed == [((R, 1), 1, 1)]
    assert signals.inserted == [((R, 2), 1, 1)]
    assert _numbers(model, model.index_of(r2.key)) == [3, 4]
    qtmodeltester.check(model, force_py=True)


def test_unchanged_snapshot_is_quiet_and_changed_deep_row_only_repaints() -> None:
    model = _model()
    r1, r2, r3, r4 = _row(1), _row(2), _row(3), _row(4)

    def snapshot(row3: RowView) -> HubSnapshot:
        return _snap(_parent(r1, _parent(r2, leaf(row3), leaf(r4))))

    model.apply_snapshot(snapshot(r3))
    signals = _Signals(model)

    model.apply_snapshot(snapshot(r3))
    assert signals.quiet()

    changed = _row(3, next_action="Run")
    model.apply_snapshot(snapshot(changed))
    assert signals.data == [r3.key]
    assert not (signals.inserted or signals.removed or signals.layouts)
    assert model.row_view(model.index_of(r3.key)) is changed


def test_mixed_levels_keep_persistent_indexes_and_expansion(
    qtbot: Any, qtmodeltester: Any
) -> None:
    from PySide6.QtCore import QPersistentModelIndex

    model = _model()
    r1, r2 = _row(1), _row(2)
    model.apply_snapshot(
        _snap(
            _leaf(10),
            _parent(r1, _leaf(7), _parent(r2, _leaf(3), _leaf(4)), _leaf(5)),
        )
    )
    view = _view(qtbot, model)
    view.expand(model.index_of(r1.key))
    view.expand(model.index_of(r2.key))
    inner = QPersistentModelIndex(model.index_of(r2.key))
    deep = QPersistentModelIndex(model.index_of((R, 4)))
    deep_title = QPersistentModelIndex(
        model.index_of((R, 4)).siblingAtColumn(COL["title"])
    )

    # top-level 10 and depth-2 7 go before the parents; 3 out and 6 in at depth 3
    model.apply_snapshot(
        _snap(_parent(r1, _parent(r2, _leaf(4), _leaf(6)), _leaf(5))),
    )
    qtmodeltester.check(model, force_py=True)

    assert _numbers(model) == [1]
    assert _numbers(model, model.index_of(r1.key)) == [2, 5]
    assert _numbers(model, model.index_of(r2.key)) == [4, 6]
    assert inner.isValid() and _key(model, inner) == r2.key
    assert deep.isValid() and _key(model, deep) == (R, 4)
    assert deep_title.column() == COL["title"] and deep_title.row() == 0
    assert view.isExpanded(model.index_of(r1.key))
    assert view.isExpanded(model.index_of(r2.key))


def test_persistent_index_at_depth_three_survives_reorder_and_sort() -> None:
    from PySide6.QtCore import QPersistentModelIndex, Qt

    model = _model()
    r1, r2 = _row(1), _row(2)

    def snapshot(*numbers: int) -> HubSnapshot:
        return _snap(_parent(r1, _parent(r2, *(_leaf(n) for n in numbers))))

    model.apply_snapshot(snapshot(3, 4, 5))
    deep = QPersistentModelIndex(model.index_of((R, 4)))

    model.apply_snapshot(snapshot(5, 3, 4))
    assert deep.row() == 2 and _key(model, deep) == (R, 4)

    model.apply_snapshot(snapshot(4, 5, 3))
    assert deep.row() == 0 and _key(model, deep) == (R, 4)

    model.sort(COL["title"], Qt.SortOrder.DescendingOrder)
    assert _numbers(model, model.index_of(r2.key)) == [5, 4, 3]
    assert deep.row() == 1 and _key(model, deep) == (R, 4)
    assert _key(model, deep.parent()) == r2.key


def test_row_to_label_only_switch_keeps_inner_node_expanded(qtbot: Any) -> None:
    from PySide6.QtCore import QModelIndex

    model = _model()
    r1, r2 = _row(1), _row(2)
    headed = _snap(_parent(r1, _parent(r2, _leaf(3))))
    model.apply_snapshot(headed)
    view = _view(qtbot, model)
    view.expand(model.index_of(r1.key))
    view.expand(model.index_of(r2.key))

    def inner() -> Any:
        return model.index(0, 0, model.index(0, 0, QModelIndex()))

    model.apply_snapshot(_snap(_parent(r1, _label(r2.key, _leaf(3)))))
    assert model.row_view(inner()) is None
    assert view.isExpanded(inner())
    assert not model.index_of(r2.key).isValid()

    model.apply_snapshot(headed)
    assert model.row_view(inner()) is r2
    assert view.isExpanded(inner())


def test_sort_orders_each_level_by_subtree_extremes(qtmodeltester: Any) -> None:
    from PySide6.QtCore import Qt

    model = _model()
    p1, p2 = _row(1, "m"), _row(2, "c")
    favourites = _label(FAVOURITES_KEY, _leaf(20, "zz"))
    pr_group = GroupNode(PR_GROUP_KEY, PR_GROUP_LABEL, None, [_leaf(30, "aa")], None)
    work = _parent(p1, _leaf(3, "z"), _parent(p2, _leaf(4, "y"), _leaf(5, "a")))
    model.apply_snapshot(_snap(favourites, _leaf(6, "b"), work, pr_group))
    qtmodeltester.check(model, force_py=True)

    # "a" at depth 3 makes group 1 the smallest, ahead of "b"
    model.sort(COL["title"], Qt.SortOrder.AscendingOrder)
    assert _numbers(model) == [0, 1, 6, -1]
    assert _numbers(model, model.index_of(p1.key)) == [2, 3]
    assert _numbers(model, model.index_of(p2.key)) == [5, 4]

    model.sort(COL["title"], Qt.SortOrder.DescendingOrder)
    assert _numbers(model) == [0, 1, 6, -1]
    assert _numbers(model, model.index_of(p1.key)) == [3, 2]
    assert _numbers(model, model.index_of(p2.key)) == [4, 5]

    model.sort(-1)
    assert _numbers(model) == [0, 6, 1, -1]
    assert _numbers(model, model.index_of(p1.key)) == [3, 2]
    assert _numbers(model, model.index_of(p2.key)) == [4, 5]


def test_index_of_prefers_a_deep_row_over_an_equal_group_key(
    qtmodeltester: Any,
) -> None:
    model = _model()
    member = _row(1)
    group = _label((R, 1), _parent(_row(2), leaf(member)))
    model.apply_snapshot(_snap(group, _label((R, 9), _leaf(8))))
    qtmodeltester.check(model, force_py=True)

    index = model.index_of(member.key)
    assert model.row_view(index) is member
    assert index.parent().parent() == model.index(0, 0)
    label_only = model.index_of((R, 9))
    assert label_only == model.index(1, 0)
    assert model.row_view(label_only) is None


def test_inner_parent_and_label_only_styling(qtmodeltester: Any) -> None:
    from PySide6.QtCore import Qt

    from mcp_coder.hub.ui.tree_model import ATTENTION_COLOURS, MARKER_ROLE

    line = f"{R}#3 Issue 3 — failed"
    red_child = _row(3, attention=Attention.RED, attention_reasons=("failed",))
    inner = _parent(
        _row(2), leaf(red_child), attention=Attention.RED, attention_lines=(line,)
    )
    plain_label = _label((R, 50), _leaf(4))
    red_label = _label(
        (R, 60), _leaf(5), attention=Attention.RED, attention_lines=("x",)
    )
    model = _model()
    model.apply_snapshot(_snap(_parent(_row(1), inner, plain_label, red_label)))
    qtmodeltester.check(model, force_py=True)
    font, bg = Qt.ItemDataRole.FontRole, Qt.ItemDataRole.BackgroundRole
    band = _band()

    top = model.index(0, 0)
    inner_index = model.index(0, 0, top)
    plain_index = model.index(1, 0, top)
    red_index = model.index(2, 0, top)
    for column in COL.values():
        assert model.data(top.siblingAtColumn(column), font).bold()
        assert model.data(top.siblingAtColumn(column), bg) == band
        assert model.data(inner_index.siblingAtColumn(column), font).bold()
        assert model.data(inner_index.siblingAtColumn(column), bg) is None
        assert model.data(plain_index.siblingAtColumn(column), font).bold()
        assert model.data(plain_index.siblingAtColumn(column), bg) == band
        assert (
            model.data(red_index.siblingAtColumn(column), bg)
            == ATTENTION_COLOURS[Attention.RED]
        )
    leaf_index = model.index(0, 0, inner_index)
    assert model.data(leaf_index, font) is None

    title = plain_index.siblingAtColumn(COL["title"])
    assert model.data(title) == header_text(plain_label) == "#50 Label — 1"
    assert model.data(plain_index.siblingAtColumn(COL["status"])) == ""

    marker = model.data(inner_index.siblingAtColumn(COL["next_action"]), MARKER_ROLE)
    assert marker == (Attention.RED, f"Red\n{line}")
    red_marker = model.data(red_index.siblingAtColumn(COL["next_action"]), MARKER_ROLE)
    assert red_marker == (Attention.RED, "x")


def _band() -> Any:
    from PySide6.QtGui import QGuiApplication

    from mcp_coder.hub.ui.tree_model import header_band

    return header_band(QGuiApplication.palette())
