"""One-level tree model over ``HubSnapshot.groups``.

Snapshots are applied incrementally by key (remove, insert, reorder,
``dataChanged``), never with a model reset, so selection, expansion and
scroll position survive a refresh. Cell values are computed on demand from
the ``ColumnSpec`` functions.
"""

from __future__ import annotations

import itertools
from collections.abc import Iterable, Sequence
from typing import Any, overload

from PySide6.QtCore import (
    QAbstractItemModel,
    QModelIndex,
    QObject,
    QPersistentModelIndex,
    Qt,
)
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPalette

from ..core.actions.base import Action, applicable_actions
from ..core.assess.relations import RELATIONS, Relation
from ..core.columns.base import ColumnSpec
from ..core.groups import FAVOURITES_KEY
from ..core.model import (
    Attention,
    GroupKey,
    GroupNode,
    HubSnapshot,
    IssueKey,
    RowView,
)

__all__ = [
    "ATTENTION_COLOURS",
    "ATTENTION_LEGEND",
    "CHIP_ROLE",
    "GREY",
    "INLINE_ACTION_ROLE",
    "KEY_ROLE",
    "LINK_ROLE",
    "HubTreeModel",
    "header_band",
    "inline_action",
]

KEY_ROLE: int = Qt.ItemDataRole.UserRole + 1
"""Role returning the node's key: the row key, or the key of a label-only group."""

INLINE_ACTION_ROLE: int = Qt.ItemDataRole.UserRole + 2
"""Role returning the row's inline ``Action`` (or ``None``); Next Action cells only."""

CHIP_ROLE: int = Qt.ItemDataRole.UserRole + 3
"""Role returning the cell's chip ``QColor`` (or ``None``); columns with a ``chip``."""

LINK_ROLE: int = Qt.ItemDataRole.UserRole + 4
"""Role returning the cell's link text (e.g. ``#7``); ``None`` without a link."""

GREY = QColor(128, 128, 128)
"""Text colour of dimmed rows and of cells reading a stale part."""

ATTENTION_COLOURS: dict[Attention, QColor] = {
    Attention.YELLOW: QColor("#fff4c2"),
    Attention.RED: QColor("#f9c9c9"),
    Attention.DARK_RED: QColor("#e39a9a"),
}
"""Row background tint per attention level; ``Attention.NONE`` has none."""

ATTENTION_LEGEND = (
    "Row colour = attention: yellow (low), red (high), dark red (highest).\n"
    "The reasons are listed in each row's Next Action tooltip.\n"
    "Grey text = dimmed by the view mode, or data that is out of date.\n"
    "Underlined numbers in the link colour (Issue, PR, Jenkins) open the issue,"
    " PR or build on a click."
)
"""Header tooltip of the Next Action column and the text of Help → Legend."""

_TITLE = "title"
"""Column id whose cells carry a group's label and summary."""
_NEXT_ACTION = "next_action"
"""Column id with the attention legend header tooltip and the inline action."""

_AnyIndex = QModelIndex | QPersistentModelIndex
_ROOT = QModelIndex()
"""Invalid index: the root, default parent of the Qt overrides."""
_Location = tuple[GroupKey, IssueKey | None, int]
"""Position-free address of a cell: group key, child key (``None``), column."""

_ids = itertools.count(1)


class _Group:
    """One top-level node, stable per ``GroupKey`` across snapshots.

    ``children`` is the display order; ``node.children`` the snapshot order.
    Child indexes carry ``id`` as internal id; 0 marks a top-level index.
    """

    __slots__ = ("child_pos", "children", "id", "key", "node")

    def __init__(self, node: GroupNode) -> None:
        self.key: GroupKey = node.key
        self.node = node
        self.children: list[RowView] = list(node.children)
        self.child_pos: dict[IssueKey, int] = {}
        self.id = next(_ids)


def _runs(positions: Iterable[int]) -> list[tuple[int, int]]:
    """Return contiguous ``(first, last)`` runs of ``positions``, last run first."""
    runs: list[tuple[int, int]] = []
    for pos in sorted(positions):
        if runs and runs[-1][1] == pos - 1:
            runs[-1] = (runs[-1][0], pos)
        else:
            runs.append((pos, pos))
    return runs[::-1]


def _node_changed(old: GroupNode, new: GroupNode) -> bool:
    """Return whether the fields a group's own cells show differ."""
    return old.row != new.row or old.label != new.label or old.summary != new.summary


def inline_action(
    actions: Sequence[Action], row: RowView, snapshot: HubSnapshot
) -> Action | None:
    """Return the applicable inline row action with the lowest ``order``."""
    candidates = [
        action
        for action in applicable_actions(
            actions, row=row, repo=None, snapshot=snapshot, scope="row"
        )
        if action.inline
    ]
    return min(candidates, key=lambda action: action.order, default=None)


def header_band(palette: QPalette) -> QColor:
    """Return the group header background: the palette's base, slightly darker.

    Derived from the palette, so a dark theme gets a dark band.
    """
    return palette.color(QPalette.ColorRole.Base).darker(105)


def _is_header(group: _Group) -> bool:
    """Return whether a top-level node is a group header, not a standalone row.

    Headers: a node with children, a label-only node, or Favourites.
    """
    return bool(group.children) or group.node.row is None or group.key == FAVOURITES_KEY


def _bold() -> QFont:
    """Return a font that sets only the weight.

    Its resolve mask holds only the weight, so the view's font (family, zoomed
    size) still applies to the rest when the delegate resolves it.
    """
    font = QFont()
    font.setBold(True)
    return font


def _background(spec: ColumnSpec, row: RowView) -> QColor | None:
    """Return the column's own colour, else the row's attention tint."""
    colour = spec.background(row)
    if colour:
        return QColor(colour)
    return ATTENTION_COLOURS.get(row.attention)


def _header_background(spec: ColumnSpec, row: RowView | None) -> QColor:
    """Return a header cell's own colour or attention tint, else the band."""
    colour = _background(spec, row) if row is not None else None
    return colour if colour is not None else header_band(QGuiApplication.palette())


def _chip(spec: ColumnSpec, row: RowView) -> QColor | None:
    """Return the column's chip colour; ``None`` without a chip."""
    colour = spec.chip(row) if spec.chip is not None else None
    return QColor(colour) if colour else None


def _foreground(spec: ColumnSpec, row: RowView) -> QColor | None:
    """Return grey for a dimmed row or a cell reading a stale part."""
    return GREY if row.dimmed or (row.stale & spec.parts) else None


def _relations(row: RowView) -> tuple[Relation, ...]:
    """Return the row's relations to the other rows of its group."""
    return row.cells.get(RELATIONS) or ()


def _shown_relations(
    group: _Group | None, spec: ColumnSpec, row: RowView | None
) -> tuple[Relation, ...]:
    """Return the relations a cell shows: Title cells of group children only.

    Favourites children are no work group, so they show none.
    """
    if group is None or row is None or spec.id != _TITLE:
        return ()
    if group.key == FAVOURITES_KEY:
        return ()
    return _relations(row)


class HubTreeModel(QAbstractItemModel):  # pylint: disable=too-many-instance-attributes
    """Groups as top-level nodes, their children one level below.

    ``columns`` are in display order (the window sorts by ``ColumnSpec.order``);
    ``actions`` are the candidates of the Next Action cell's inline button.
    """

    def __init__(
        self,
        columns: Sequence[ColumnSpec],
        actions: Sequence[Action] = (),
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._columns = tuple(columns)
        self._actions = tuple(actions)
        self._groups: list[_Group] = []
        self._by_key: dict[GroupKey, _Group] = {}
        self._by_id: dict[int, _Group] = {}
        self._pos: dict[GroupKey, int] = {}
        self._parent_of: dict[IssueKey, GroupKey] = {}
        self._header_of: dict[IssueKey, GroupKey] = {}
        self._snapshot_order: list[GroupKey] = []
        self._sort: tuple[int, Qt.SortOrder] | None = None
        self._snapshot: HubSnapshot | None = None

    @property
    def snapshot(self) -> HubSnapshot | None:
        """The last applied snapshot; ``None`` before the first one."""
        return self._snapshot

    # ------------------------------------------------------------------ apply

    def apply_snapshot(self, snapshot: HubSnapshot) -> None:
        """Bring the model to ``snapshot`` with row signals and ``layoutChanged``."""
        nodes = {node.key: node for node in snapshot.groups}
        self._remove_groups(nodes)
        for group in self._groups:
            self._sync_children(group, nodes[group.key])
        self._insert_groups([n for n in snapshot.groups if n.key not in self._by_key])
        changed = self._store_values(nodes)
        self._snapshot = snapshot
        self._snapshot_order = [node.key for node in snapshot.groups]
        self._reorder()
        last = len(self._columns) - 1
        for group_key, child_key in changed:
            first = self._index_at((group_key, child_key, 0))
            # pylint: disable-next=no-member  # inherited Qt signal
            self.dataChanged.emit(first, first.siblingAtColumn(last))

    def _remove_groups(self, nodes: dict[GroupKey, GroupNode]) -> None:
        gone = [i for i, group in enumerate(self._groups) if group.key not in nodes]
        for first, last in _runs(gone):
            self.beginRemoveRows(QModelIndex(), first, last)
            for group in self._groups[first : last + 1]:
                del self._by_key[group.key]
                del self._by_id[group.id]
            del self._groups[first : last + 1]
            self._rebuild_pos()
            self.endRemoveRows()

    def _sync_children(self, group: _Group, node: GroupNode) -> None:
        keys = {child.key for child in node.children}
        parent = self.createIndex(self._pos[group.key], 0)
        gone = [i for i, child in enumerate(group.children) if child.key not in keys]
        for first, last in _runs(gone):
            self.beginRemoveRows(parent, first, last)
            del group.children[first : last + 1]
            self.endRemoveRows()
        present = {child.key for child in group.children}
        added = [child for child in node.children if child.key not in present]
        if added:
            start = len(group.children)
            self.beginInsertRows(parent, start, start + len(added) - 1)
            group.children.extend(added)
            self.endInsertRows()

    def _insert_groups(self, nodes: list[GroupNode]) -> None:
        if not nodes:
            return
        start = len(self._groups)
        self.beginInsertRows(QModelIndex(), start, start + len(nodes) - 1)
        for node in nodes:
            group = _Group(node)
            self._groups.append(group)
            self._by_key[group.key] = group
            self._by_id[group.id] = group
        self._rebuild_pos()
        self.endInsertRows()

    def _store_values(
        self, nodes: dict[GroupKey, GroupNode]
    ) -> list[tuple[GroupKey, IssueKey | None]]:
        """Store the snapshot's nodes and rows in the kept structure.

        Returns:
            ``(group key, child key | None)`` of every node whose values differ.
        """
        changed: list[tuple[GroupKey, IssueKey | None]] = []
        for group in self._groups:
            node = nodes[group.key]
            if group.node is not node and _node_changed(group.node, node):
                changed.append((group.key, None))
            group.node = node
            fresh = {child.key: child for child in node.children}
            for i, old in enumerate(group.children):
                new = fresh[old.key]
                if new is not old and new != old:
                    changed.append((group.key, old.key))
                group.children[i] = new
        return changed

    # ---------------------------------------------------------------- reorder

    def sort(
        self, column: int, order: Qt.SortOrder = Qt.SortOrder.AscendingOrder
    ) -> None:
        """Sort each level by the column's ``sort_key``; column ``-1`` clears it."""
        self._sort = (column, order) if 0 <= column < len(self._columns) else None
        self._reorder()

    def _reorder(self) -> None:
        """Re-establish snapshot order or the active sort; keep persistent indexes."""
        # pylint: disable-next=no-member  # inherited Qt signal
        self.layoutAboutToBeChanged.emit()
        old = self.persistentIndexList()
        locations = [self._location(index) for index in old]
        groups = [self._by_key[key] for key in self._snapshot_order]
        if self._sort is None:
            for group in groups:
                group.children = list(group.node.children)
        else:
            groups = self._sorted(groups, *self._sort)
        self._groups = groups
        self._rebuild_pos()
        self._parent_of = {}
        for group in groups:
            group.child_pos = {c.key: i for i, c in enumerate(group.children)}
            self._parent_of.update(dict.fromkeys(group.child_pos, group.key))
        self._header_of = {
            g.node.row.key: g.key for g in groups if g.node.row is not None
        }
        self.changePersistentIndexList(old, [self._index_at(loc) for loc in locations])
        self.layoutChanged.emit()  # pylint: disable=no-member  # inherited Qt signal

    def _sorted(
        self, groups: list[_Group], column: int, order: Qt.SortOrder
    ) -> list[_Group]:
        spec = self._columns[column]
        desc = order == Qt.SortOrder.DescendingOrder
        for group in groups:
            group.children = sorted(
                group.node.children, key=spec.sort_key, reverse=desc
            )
        pinned = [g for g in groups if g.key == FAVOURITES_KEY]
        rest = [g for g in groups if g.key != FAVOURITES_KEY]
        keyed = [g for g in rest if g.node.row is not None or g.children]
        keyless = [g for g in rest if g.node.row is None and not g.children]

        def group_key(group: _Group) -> Any:
            row = group.node.row if group.node.row is not None else group.children[0]
            return spec.sort_key(row)

        return pinned + sorted(keyed, key=group_key, reverse=desc) + keyless

    def _rebuild_pos(self) -> None:
        self._pos = {group.key: i for i, group in enumerate(self._groups)}

    def _location(self, index: _AnyIndex) -> _Location:
        group = self._group_of(index)
        if group is None:
            return (self._groups[index.row()].key, None, index.column())
        return (group.key, group.children[index.row()].key, index.column())

    def _index_at(self, location: _Location) -> QModelIndex:
        group_key, child_key, column = location
        group = self._by_key.get(group_key)
        if group is None:
            return QModelIndex()
        if child_key is None:
            return self.createIndex(self._pos[group_key], column)
        row = group.child_pos.get(child_key)
        if row is None:
            return QModelIndex()
        return self.createIndex(row, column, group.id)

    def _group_of(self, index: _AnyIndex) -> _Group | None:
        """Return the parent group of a child index; ``None`` for a top-level one."""
        return self._by_id.get(index.internalId())

    # ----------------------------------------------------------------- lookup

    def row_view(self, index: _AnyIndex) -> RowView | None:
        """Return the row of ``index``; ``None`` for a label-only group or invalid."""
        if not index.isValid():
            return None
        group = self._group_of(index)
        if group is None:
            return self._groups[index.row()].node.row
        return group.children[index.row()]

    def index_of(self, key: IssueKey) -> QModelIndex:
        """Return the column-0 index of row ``key`` (or of a label-only group).

        Header rows, then children, then label-only group keys: a group's key
        may equal a child's key when another issue heads the group.
        """
        group_key = self._header_of.get(key)
        if group_key is not None:
            return self._index_at((group_key, None, 0))
        parent_key = self._parent_of.get(key)
        if parent_key is not None:
            return self._index_at((parent_key, key, 0))
        if key in self._by_key:
            return self._index_at((key, None, 0))
        return QModelIndex()

    # ------------------------------------------------------------ Qt overrides

    def index(self, row: int, column: int, parent: _AnyIndex = _ROOT) -> QModelIndex:
        """Return the index of a top-level node or of a child of ``parent``."""
        if not self.hasIndex(row, column, parent):
            return QModelIndex()
        if not parent.isValid():
            return self.createIndex(row, column)
        return self.createIndex(row, column, self._groups[parent.row()].id)

    @overload
    def parent(self) -> QObject | None: ...

    @overload
    def parent(self, child: _AnyIndex) -> QModelIndex: ...

    def parent(self, child: _AnyIndex | None = None) -> QObject | QModelIndex | None:
        """Return the group index of a child; ``QObject.parent()`` without args."""
        if child is None:
            return super().parent()
        if not child.isValid():
            return QModelIndex()
        group = self._group_of(child)
        if group is None or group.key not in self._pos:
            return QModelIndex()
        return self.createIndex(self._pos[group.key], 0)

    def rowCount(self, parent: _AnyIndex = _ROOT) -> int:
        """Return the number of groups, or a group's number of children."""
        if not parent.isValid():
            return len(self._groups)
        if parent.column() != 0 or self._group_of(parent) is not None:
            return 0
        return len(self._groups[parent.row()].children)

    def columnCount(self, parent: _AnyIndex = _ROOT) -> int:
        """Return the number of columns."""
        del parent
        return len(self._columns)

    def data(self, index: _AnyIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        """Return the node key, cell text, colours, font, tooltip or inline action.

        Group headers are bold on ``header_band``, unless the cell has its own
        colour or the row an attention tint.
        """
        if not index.isValid():
            return None
        parent_group = self._group_of(index)
        if parent_group is not None:
            row: RowView | None = parent_group.children[index.row()]
            node = None
        else:
            node = self._groups[index.row()].node
            row = node.row
        spec = self._columns[index.column()]
        if role == KEY_ROLE:
            return row.key if row is not None else node.key if node else None
        if parent_group is None and _is_header(self._groups[index.row()]):
            if role == Qt.ItemDataRole.FontRole:
                return _bold()
            if role == Qt.ItemDataRole.BackgroundRole:
                return _header_background(spec, row)
        relations = _shown_relations(parent_group, spec, row)
        if role == Qt.ItemDataRole.DisplayRole:
            text = self._text(spec, row, node)
            if relations:
                return "".join(r.symbol for r in relations) + " " + text
            return text
        if row is None:
            if role == Qt.ItemDataRole.ToolTipRole and node and spec.id == _TITLE:
                return node.summary
            return None
        if role == Qt.ItemDataRole.BackgroundRole:
            return _background(spec, row)
        if role == Qt.ItemDataRole.ForegroundRole:
            return _foreground(spec, row)
        if role == CHIP_ROLE:
            return _chip(spec, row)
        if role == LINK_ROLE:
            return spec.link(row) if spec.link is not None else None
        if role == Qt.ItemDataRole.ToolTipRole:
            tip = spec.tooltip(row)
            if relations:
                lines = [r.text for r in relations]
                return "\n".join([*lines, tip] if tip else lines)
            return tip
        if role == INLINE_ACTION_ROLE and spec.id == _NEXT_ACTION:
            snapshot = self._snapshot
            return inline_action(self._actions, row, snapshot) if snapshot else None
        return None

    @staticmethod
    def _text(spec: ColumnSpec, row: RowView | None, node: GroupNode | None) -> str:
        """Return the cell text; a group's title cell carries its summary."""
        if row is not None:
            text = spec.text(row)
        elif node is not None and spec.id == _TITLE:
            text = node.label
        else:
            return ""
        if node is not None and node.summary and spec.id == _TITLE:
            return f"{text} {node.summary}"
        return text

    def headerData(
        self,
        section: int,
        orientation: Qt.Orientation,
        role: int = Qt.ItemDataRole.DisplayRole,
    ) -> Any:
        """Return the column header text; the Next Action header tooltip."""
        if orientation != Qt.Orientation.Horizontal or not (
            0 <= section < len(self._columns)
        ):
            return None
        spec = self._columns[section]
        if role == Qt.ItemDataRole.DisplayRole:
            return spec.header
        if role == Qt.ItemDataRole.ToolTipRole and spec.id == _NEXT_ACTION:
            return ATTENTION_LEGEND
        return None

    def flags(self, index: _AnyIndex) -> Qt.ItemFlag:
        """Return enabled and selectable for every valid cell."""
        if not index.isValid():
            return Qt.ItemFlag.NoItemFlags
        return Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
