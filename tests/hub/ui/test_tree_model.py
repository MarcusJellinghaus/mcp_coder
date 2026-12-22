"""HubTreeModel: incremental snapshots, sort, display text, persistent indexes."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import pytest

from mcp_coder.config.label_config import load_label_catalogue
from mcp_coder.hub.core.assess.epic import PROGRESS
from mcp_coder.hub.core.columns import COLUMNS
from mcp_coder.hub.core.groups import (
    FAVOURITES_KEY,
    PR_GROUP_KEY,
    PR_GROUP_LABEL,
    iter_rows,
    leaf,
)
from mcp_coder.hub.core.model import (
    CellMap,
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
TITLE_COL = [c.id for c in ORDERED_COLUMNS].index("title")
ISSUE_COL = [c.id for c in ORDERED_COLUMNS].index("issue")


def _row(number: int, title: str | None = None, **overrides: Any) -> RowView:
    return make_row(
        key=(DEFAULT_REPO, number),
        title=title if title is not None else f"Issue {number}",
        url=f"https://github.com/{DEFAULT_REPO}/issues/{number}",
        **overrides,
    )


def _node(
    row: RowView, children: Sequence[RowView] = (), summary: str | None = None
) -> GroupNode:
    return GroupNode(
        key=row.key,
        label=row.title,
        row=row,
        children=[leaf(child) for child in children],
        summary=summary,
    )


def _header(
    number: int, label: str, children: Sequence[RowView], summary: str | None = None
) -> GroupNode:
    return GroupNode(
        key=(DEFAULT_REPO, number),
        label=label,
        row=None,
        children=[leaf(child) for child in children],
        summary=summary,
    )


def _header_at(key: GroupKey, label: str, *children: RowView) -> GroupNode:
    return GroupNode(key, label, None, [leaf(child) for child in children], None)


def _snap(*groups: GroupNode) -> HubSnapshot:
    rows = [g.row for g in groups if g.row is not None]
    rows += [row for g in groups for row in iter_rows(g)]
    return make_snapshot(rows=rows, groups=groups)


def _model() -> Any:
    from mcp_coder.hub.ui.tree_model import HubTreeModel

    return HubTreeModel(ORDERED_COLUMNS)


def _title(model: Any, row: int, parent: Any = None) -> str:
    from PySide6.QtCore import QModelIndex

    index = model.index(row, TITLE_COL, parent if parent is not None else QModelIndex())
    return str(model.data(index))


def _tree(model: Any) -> list[tuple[str, list[str]]]:
    """Return ``(title, [child titles])`` of every top-level node, display order."""
    from PySide6.QtCore import QModelIndex

    tree = []
    for r in range(model.rowCount(QModelIndex())):
        parent = model.index(r, 0, QModelIndex())
        children = [_title(model, c, parent) for c in range(model.rowCount(parent))]
        tree.append((_title(model, r), children))
    return tree


def _key(model: Any, index: Any) -> GroupKey:
    from mcp_coder.hub.ui.tree_model import KEY_ROLE

    key: GroupKey = model.data(index, KEY_ROLE)
    return key


def test_scripted_sequence_is_incremental_and_valid(qtmodeltester: Any) -> None:
    model = _model()
    resets: list[int] = []
    structural: list[str] = []
    changed: list[GroupKey] = []
    # pylint: disable=no-member  # inherited Qt signals
    model.modelAboutToBeReset.connect(lambda: resets.append(1))
    model.rowsInserted.connect(lambda *_: structural.append("insert"))
    model.rowsRemoved.connect(lambda *_: structural.append("remove"))
    model.dataChanged.connect(lambda tl, *_: changed.append(_key(model, tl)))
    # pylint: enable=no-member

    r1, r2, r3, r4, r5, r6, r7, r8 = (_row(n) for n in range(1, 9))
    model.apply_snapshot(_snap(_node(r1, [r2, r3]), _node(r4), _node(r5)))
    qtmodeltester.check(model, force_py=True)
    assert _tree(model) == [
        ("Issue 1", ["Issue 2", "Issue 3"]),
        ("Issue 4", []),
        ("Issue 5", []),
    ]

    # rows added: a new group with a child, a new child in a kept group
    model.apply_snapshot(
        _snap(_node(r1, [r2, r3, r8]), _node(r4), _node(r5), _node(r6, [r7]))
    )
    assert _tree(model) == [
        ("Issue 1", ["Issue 2", "Issue 3", "Issue 8"]),
        ("Issue 4", []),
        ("Issue 5", []),
        ("Issue 6", ["Issue 7"]),
    ]

    # rows removed: a group and a child
    model.apply_snapshot(_snap(_node(r1, [r2, r8]), _node(r4), _node(r6, [r7])))
    assert _tree(model) == [
        ("Issue 1", ["Issue 2", "Issue 8"]),
        ("Issue 4", []),
        ("Issue 6", ["Issue 7"]),
    ]

    # a row regrouped: child 2 moves from group 1 to group 6
    model.apply_snapshot(_snap(_node(r1, [r8]), _node(r4), _node(r6, [r7, r2])))
    assert _tree(model) == [
        ("Issue 1", ["Issue 8"]),
        ("Issue 4", []),
        ("Issue 6", ["Issue 7", "Issue 2"]),
    ]

    # rows dimmed: field changes only, no structural signal
    structural.clear()
    changed.clear()
    dim4, dim7 = _row(4, dimmed=True), _row(7, dimmed=True)
    model.apply_snapshot(_snap(_node(r1, [r8]), _node(dim4), _node(r6, [dim7, r2])))
    assert not structural
    assert sorted(changed) == [(DEFAULT_REPO, 4), (DEFAULT_REPO, 7)]
    assert model.row_view(model.index_of((DEFAULT_REPO, 4))) is dim4

    # a sort, then the sort cleared
    from PySide6.QtCore import Qt

    model.sort(TITLE_COL, Qt.SortOrder.DescendingOrder)
    assert _tree(model) == [
        ("Issue 1", ["Issue 8"]),
        ("Issue 6", ["Issue 7", "Issue 2"]),
        ("Issue 4", []),
    ]
    model.sort(-1)
    assert _tree(model) == [
        ("Issue 1", ["Issue 8"]),
        ("Issue 4", []),
        ("Issue 6", ["Issue 7", "Issue 2"]),
    ]
    assert not structural
    assert not resets


def test_persistent_index_follows_its_row(qtmodeltester: Any) -> None:
    from PySide6.QtCore import QPersistentModelIndex, Qt

    model = _model()
    r1, r2, r3, r4, r5 = (_row(n) for n in range(1, 6))
    model.apply_snapshot(_snap(_node(r1), _node(r2), _node(r3), _node(r4, [r5])))
    qtmodeltester.check(model, force_py=True)
    top = QPersistentModelIndex(model.index_of(r3.key))
    child = QPersistentModelIndex(model.index_of(r5.key))
    assert top.row() == 2

    model.apply_snapshot(_snap(_node(r1), _node(r3), _node(r4, [r5])))
    assert top.isValid() and top.row() == 1
    assert _key(model, top) == r3.key
    assert _key(model, child) == r5.key

    model.sort(TITLE_COL, Qt.SortOrder.DescendingOrder)
    assert top.row() == 1
    assert _key(model, top) == r3.key
    assert child.parent().row() == 0
    assert _key(model, child) == r5.key


def test_label_only_group_header(qtmodeltester: Any) -> None:
    from PySide6.QtCore import QModelIndex, Qt

    model = _model()
    c1, c2 = _row(1), _row(2)
    header = _header(100, "Epic", [c1, c2], summary="(3/10)")
    model.apply_snapshot(_snap(header))
    qtmodeltester.check(model, force_py=True)

    index = model.index(0, 0, QModelIndex())
    assert model.rowCount(index) == 2
    assert _title(model, 0) == "Epic (3/10) — 2"
    for col in range(len(ORDERED_COLUMNS)):
        if col != TITLE_COL:
            assert model.data(model.index(0, col, QModelIndex())) == ""
    assert _key(model, index) == (DEFAULT_REPO, 100)
    assert model.row_view(index) is None
    child = model.index(1, 0, index)
    assert model.row_view(child) is c2
    assert model.index_of((DEFAULT_REPO, 100)) == index
    assert model.headerData(TITLE_COL, Qt.Orientation.Horizontal) == "Title"


def _parent(number: int, done: int, total: int) -> RowView:
    return _row(number, cells=CellMap({PROGRESS.name: (done, total)}))


def test_header_row_shows_its_counter_once(qtmodeltester: Any) -> None:
    model = _model()
    model.apply_snapshot(_snap(_node(_parent(1, 1, 2), [_row(2)], summary="(1/2)")))
    qtmodeltester.check(model, force_py=True)

    assert _title(model, 0) == "Issue 1 (1/2)"
    assert model.data(model.index(0, ISSUE_COL)) == "#1"


def test_child_parent_row_shows_its_own_counter(qtmodeltester: Any) -> None:
    from PySide6.QtCore import QModelIndex

    model = _model()
    sub_epic = _parent(2, 0, 3)
    model.apply_snapshot(_snap(_node(_parent(1, 1, 2), [sub_epic, _row(3)])))
    qtmodeltester.check(model, force_py=True)

    head = model.index(0, 0, QModelIndex())
    assert _title(model, 0) == "Issue 1 (1/2)"
    assert _title(model, 0, head) == "Issue 2 (0/3)"
    assert _title(model, 1, head) == "Issue 3"


def test_default_order_sort_and_sort_cleared(qtmodeltester: Any) -> None:
    from PySide6.QtCore import Qt

    model = _model()
    beta = _node(_row(1, "beta"), [_row(10, "x"), _row(11, "z"), _row(12, "y")])
    snapshot = _snap(beta, _node(_row(2, "alpha")), _node(_row(3, "gamma")))
    model.apply_snapshot(snapshot)
    qtmodeltester.check(model, force_py=True)
    default = [("beta", ["x", "z", "y"]), ("alpha", []), ("gamma", [])]
    assert _tree(model) == default

    model.sort(TITLE_COL, Qt.SortOrder.DescendingOrder)
    assert _tree(model) == [("beta", ["z", "y", "x"]), ("gamma", []), ("alpha", [])]

    model.sort(TITLE_COL, Qt.SortOrder.AscendingOrder)
    assert _tree(model) == [("alpha", []), ("beta", ["x", "y", "z"]), ("gamma", [])]

    # the active sort is kept for a new snapshot
    model.apply_snapshot(_snap(*snapshot.groups, _node(_row(4, "aardvark"))))
    assert [title for title, _ in _tree(model)] == [
        "aardvark",
        "alpha",
        "beta",
        "gamma",
    ]

    model.sort(-1)
    assert _tree(model) == [*default, ("aardvark", [])]


def test_label_only_group_sorts_by_its_first_child(qtmodeltester: Any) -> None:
    from PySide6.QtCore import Qt

    model = _model()
    header = _header(100, "Epic", [_row(1, "m"), _row(2, "c")])
    model.apply_snapshot(_snap(_node(_row(3, "b")), header, _node(_row(4, "d"))))
    qtmodeltester.check(model, force_py=True)

    model.sort(TITLE_COL, Qt.SortOrder.AscendingOrder)
    assert _tree(model) == [("b", []), ("Epic — 2", ["c", "m"]), ("d", [])]


def test_group_sorts_by_its_most_advanced_member(qtmodeltester: Any) -> None:
    from PySide6.QtCore import Qt

    status_col = [c.id for c in ORDERED_COLUMNS].index("status")
    catalogue = load_label_catalogue()
    epic = _node(
        _row(1, "epic", status=catalogue.status("status-01:created")),
        [
            _row(2, "child a", status=catalogue.status("status-10:pr-created")),
            _row(3, "child b", status=catalogue.status("status-04:plan-review")),
        ],
    )
    at_08 = _node(_row(4, "at 08", status=catalogue.status("status-08:ready-pr")))
    at_99 = _node(_row(5, "at 99", status=catalogue.status("status-99:merged")))
    model = _model()
    model.apply_snapshot(_snap(epic, at_08, at_99))
    qtmodeltester.check(model, force_py=True)

    model.sort(status_col, Qt.SortOrder.DescendingOrder)
    assert _tree(model) == [
        ("at 99", []),
        ("epic", ["child a", "child b"]),
        ("at 08", []),
    ]

    model.sort(status_col, Qt.SortOrder.AscendingOrder)
    assert _tree(model) == [
        ("epic", ["child b", "child a"]),
        ("at 08", []),
        ("at 99", []),
    ]


def test_favourites_group_stays_first_under_any_sort(qtmodeltester: Any) -> None:
    from PySide6.QtCore import QModelIndex, Qt

    from mcp_coder.hub.ui.tree_model import KEY_ROLE

    model = _model()
    fav_a, fav_b = _row(1, "n"), _row(2, "m")
    favourites = GroupNode(
        FAVOURITES_KEY, "Favourites", None, [leaf(fav_a), leaf(fav_b)], None
    )
    node_x, node_y = _node(_row(3, "b")), _node(_row(4, "y"))
    model.apply_snapshot(_snap(favourites, node_x, node_y))
    qtmodeltester.check(model, force_py=True)

    model.sort(TITLE_COL, Qt.SortOrder.AscendingOrder)
    assert model.data(model.index(0, 0, QModelIndex()), KEY_ROLE) == FAVOURITES_KEY
    assert _tree(model) == [("Favourites — 2", ["m", "n"]), ("b", []), ("y", [])]

    model.sort(TITLE_COL, Qt.SortOrder.DescendingOrder)
    assert model.data(model.index(0, 0, QModelIndex()), KEY_ROLE) == FAVOURITES_KEY
    assert _tree(model) == [("Favourites — 2", ["n", "m"]), ("y", []), ("b", [])]

    model.sort(-1)
    assert _tree(model) == [("Favourites — 2", ["n", "m"]), ("b", []), ("y", [])]

    child = model.index_of(fav_a.key)
    assert child.isValid()
    assert _key(model, child.parent()) == FAVOURITES_KEY


LABEL_BUG_KEY: GroupKey = ("label:bug", 0)


def _pinned_snapshot(label_child: RowView | None = None) -> HubSnapshot:
    """Favourites, "Label: bug", a work group and the PR group, snapshot order."""
    favourites = _header_at(FAVOURITES_KEY, "Favourites", _row(1, "n"))
    label_child = label_child if label_child is not None else _row(2, "z")
    label_group = _header_at(LABEL_BUG_KEY, "Label: bug", label_child)
    work = _node(_row(3, "m"), [_row(4, "a")])
    pr_group = _header_at(PR_GROUP_KEY, PR_GROUP_LABEL, _row(5, "b"))
    return _snap(favourites, label_group, work, pr_group)


@pytest.mark.parametrize("column_id", [c.id for c in ORDERED_COLUMNS])
def test_pinned_groups_stay_first_and_pr_group_last_under_any_sort(
    qtmodeltester: Any, column_id: str
) -> None:
    from PySide6.QtCore import QModelIndex, Qt

    model = _model()
    model.apply_snapshot(_pinned_snapshot())
    qtmodeltester.check(model, force_py=True)
    column = [c.id for c in ORDERED_COLUMNS].index(column_id)
    expected = [FAVOURITES_KEY, LABEL_BUG_KEY, (DEFAULT_REPO, 3), PR_GROUP_KEY]
    for order in (Qt.SortOrder.AscendingOrder, Qt.SortOrder.DescendingOrder):
        model.sort(column, order)
        keys = [
            _key(model, model.index(r, 0, QModelIndex()))
            for r in range(model.rowCount(QModelIndex()))
        ]
        assert keys == expected


def test_label_group_child_title_is_plain(qtmodeltester: Any) -> None:
    from PySide6.QtCore import Qt

    child = _row(2)
    model = _model()
    model.apply_snapshot(_pinned_snapshot(child))
    qtmodeltester.check(model, force_py=True)
    index = model.index_of(child.key).siblingAtColumn(TITLE_COL)
    assert _key(model, index.parent()) == LABEL_BUG_KEY
    assert model.data(index) == "Issue 2"
    assert model.data(index, Qt.ItemDataRole.ToolTipRole) == "Issue 2"


def test_index_of_and_snapshot(qtmodeltester: Any) -> None:
    model = _model()
    assert model.snapshot is None
    r1, r2 = _row(1), _row(2)
    snapshot = _snap(_node(r1, [r2]))
    model.apply_snapshot(snapshot)
    qtmodeltester.check(model, force_py=True)

    assert model.snapshot is snapshot
    top = model.index_of(r1.key)
    child = model.index_of(r2.key)
    assert top.row() == 0 and not top.parent().isValid()
    assert child.row() == 0 and child.parent() == top
    assert model.row_view(child) is r2
    assert not model.index_of((DEFAULT_REPO, 999)).isValid()


def test_index_of_tells_child_from_header_when_child_key_is_group_key(
    qtmodeltester: Any,
) -> None:
    model = _model()
    header, child = _row(5), _row(1)
    group = GroupNode(
        key=(DEFAULT_REPO, 1),
        label=header.title,
        row=header,
        children=[leaf(child)],
        summary="(0/1)",
    )
    model.apply_snapshot(_snap(group))
    qtmodeltester.check(model, force_py=True)

    child_index = model.index_of((DEFAULT_REPO, 1))
    header_index = model.index_of((DEFAULT_REPO, 5))
    assert model.row_view(child_index).key == (DEFAULT_REPO, 1)
    assert child_index.parent() == header_index
    assert model.row_view(header_index).key == (DEFAULT_REPO, 5)
    assert not header_index.parent().isValid()


def _depth_two_model() -> Any:
    """Return a model: a row group with a child that has a child, plus a label header."""
    r1, r2, r3, r4 = (_row(n) for n in range(1, 5))
    inner = _node(r2, [r3])
    outer = GroupNode(r1.key, r1.title, r1, [inner], None)
    model = _model()
    model.apply_snapshot(_snap(outer, _header(100, "Epic", [r4])))
    return model


def test_index_is_invalid_out_of_bounds(qtmodeltester: Any) -> None:
    from PySide6.QtCore import QModelIndex

    model = _depth_two_model()
    qtmodeltester.check(model, force_py=True)
    root = QModelIndex()
    columns = len(ORDERED_COLUMNS)
    assert not model.index(-1, 0, root).isValid()
    assert not model.index(model.rowCount(root), 0, root).isValid()
    assert not model.index(0, -1, root).isValid()
    assert not model.index(0, columns, root).isValid()
    top = model.index(0, 0, root)
    assert not model.index(0, 0, top.siblingAtColumn(1)).isValid()
    assert not model.index(model.rowCount(top), 0, top).isValid()

    child = model.index(0, 0, top)
    deep = model.index(0, columns - 1, child)
    assert deep.isValid()
    assert deep.parent() == child
    assert _key(model, deep) == (DEFAULT_REPO, 3)


def test_flags_are_qt_defaults_without_a_python_override(
    qtmodeltester: Any,
) -> None:
    from PySide6.QtCore import QModelIndex, Qt

    from mcp_coder.hub.ui.tree_model import HubTreeModel

    model = _depth_two_model()
    qtmodeltester.check(model, force_py=True)
    expected = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
    row_cell = model.index(0, TITLE_COL)
    header_cell = model.index(1, ISSUE_COL)
    assert model.row_view(row_cell) is not None
    assert model.row_view(header_cell) is None
    assert model.flags(row_cell) == expected
    assert model.flags(header_cell) == expected
    assert model.flags(QModelIndex()) == Qt.ItemFlag.NoItemFlags
    assert "flags" not in vars(HubTreeModel)
