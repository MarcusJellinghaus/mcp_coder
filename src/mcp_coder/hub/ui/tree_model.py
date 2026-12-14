"""Tree model over ``HubSnapshot.groups``, any depth.

Snapshots are applied incrementally by key (remove, insert, reorder,
``dataChanged``), never with a model reset, so selection, expansion and
scroll position survive a refresh. Cell roles are lookups of the render values
precomputed at publish time (``render.cell``); only tooltips call a
``ColumnSpec`` function, on demand.
"""

from __future__ import annotations

import functools
import itertools
from collections.abc import Iterable, Iterator, Sequence
from typing import Any, NamedTuple, cast, overload

from PySide6.QtCore import (
    QAbstractItemModel,
    QModelIndex,
    QModelRoleData,
    QModelRoleDataSpan,
    QObject,
    QPersistentModelIndex,
    Qt,
)
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPalette

from ..core.columns.base import ColumnSpec
from ..core.groups import (
    PR_GROUP_KEY,
    attention_lines_text,
    header_text,
    header_tooltip,
    is_pinned_group,
)
from ..core.model import (
    Attention,
    GroupKey,
    GroupNode,
    HubSnapshot,
    IssueKey,
    RowView,
)
from ..core.notify import ATTENTION_MARKER
from ..core.render import cell
from .theme import background, is_dark

__all__ = [
    "ATTENTION_COLOURS",
    "ATTENTION_LEVELS",
    "GREY",
    "KEY_ROLE",
    "LINK_ROLE",
    "MARKER_ROLE",
    "NEXT_ACTION_COLUMN",
    "NEXT_ACTION_HEADER_TIP",
    "PAINT_ROLE",
    "AttentionLevel",
    "CellPaint",
    "HubTreeModel",
    "header_band",
]

KEY_ROLE: int = Qt.ItemDataRole.UserRole + 1
"""Role returning the node's key: the row key, or the key of a label-only group."""

LINK_ROLE: int = Qt.ItemDataRole.UserRole + 4
"""Role returning the cell's link text (e.g. ``#7``); ``None`` without a link."""

MARKER_ROLE: int = Qt.ItemDataRole.UserRole + 5
"""Role returning ``(level, hover text)`` of the cell's "!" marker, or ``None``; Next Action cells only."""

PAINT_ROLE: int = Qt.ItemDataRole.UserRole + 6
"""Role returning the cell's ``CellPaint``: everything ``CellDelegate.paint`` reads, in one call."""

GREY = QColor(128, 128, 128)
"""Text colour of dimmed rows and of cells reading a stale part."""


class CellPaint(NamedTuple):
    """What the delegate paints beyond Qt's default: one value per custom element."""

    chip: QColor | None
    """Chip colour of a column with a ``chip``; ``None`` without one."""
    link: str | None
    """Link text, as ``LINK_ROLE``, but ``None`` unless it occurs in the cell text."""
    marker: tuple[Attention, str] | None
    """The "!" marker, as ``MARKER_ROLE``."""
    plain: bool
    """Whether ``ForegroundRole`` is ``GREY`` (dimmed row or stale cell)."""


class AttentionLevel(NamedTuple):
    """Name and colours of one attention level; the one table the legend and the "!" read."""

    name: str
    """Level name shown in the legend and the "!" tooltip, e.g. ``"Dark red"``."""
    tint: str
    """Light row background, ``#rrggbb``; ``theme.background`` maps it for dark."""
    marker: str
    """Colour of the "!" in a light palette."""
    dark_marker: str
    """Colour of the "!" in a dark palette."""


ATTENTION_LEVELS: dict[Attention, AttentionLevel] = {
    Attention.YELLOW: AttentionLevel("Yellow", "#fff4c2", "#8a5a00", "#ffd54f"),
    Attention.RED: AttentionLevel("Red", "#f9c9c9", "#c62828", "#ff8a80"),
    Attention.DARK_RED: AttentionLevel("Dark red", "#e39a9a", "#6d0000", "#ffcdd2"),
}
"""Name, row tint and "!" colours per attention level; ``Attention.NONE`` has none.

The tints are keys of ``theme.DARK_BACKGROUNDS``: changing one needs a matching
dark entry there.
"""

ATTENTION_COLOURS: dict[Attention, QColor] = {
    level: QColor(entry.tint) for level, entry in ATTENTION_LEVELS.items()
}
"""Row background tint per attention level; ``Attention.NONE`` has none."""

NEXT_ACTION_HEADER_TIP = (
    f"Row colour = attention; hover a row's {ATTENTION_MARKER} for the reasons."
    " Help → Legend explains the colours and symbols."
)
"""Header tooltip of the Next Action column; Help → Legend has the full text."""

_TITLE = "title"
"""Column id whose cells carry a group's label and summary."""
NEXT_ACTION_COLUMN = "next_action"
"""Column id with the "!" marker and the attention legend header tooltip."""

_SERVED_ROLES = frozenset(
    {
        int(Qt.ItemDataRole.DisplayRole),
        int(Qt.ItemDataRole.FontRole),
        int(Qt.ItemDataRole.BackgroundRole),
        int(Qt.ItemDataRole.ForegroundRole),
        int(Qt.ItemDataRole.ToolTipRole),
        LINK_ROLE,
        MARKER_ROLE,
        PAINT_ROLE,
    }
)
"""Roles ``data()`` answers besides ``KEY_ROLE``; others return ``None`` at once."""

_AnyIndex = QModelIndex | QPersistentModelIndex
_ROOT = QModelIndex()
"""Invalid index: the root, default parent of the Qt overrides."""
_Location = tuple[tuple[GroupKey, ...], int]
"""Position-free address of a cell: key path from the top level, column."""

_ROOT_KEY: GroupKey = ("", -2)
"""Key of the root's synthetic node; never shown, no issue has number -2."""

_ids = itertools.count(1)


class _Node:
    """One model node, stable per (parent, key) across snapshots.

    ``children`` is the display order, ``pos`` its key -> row lookup;
    ``node.children`` the snapshot order. An index carries the ``id`` of its
    parent ``_Node`` as internal id. The root's ``node`` is a synthetic
    ``GroupNode`` whose children are the snapshot's top-level groups.
    """

    __slots__ = ("children", "id", "key", "node", "parent", "pos")

    def __init__(self, node: GroupNode, parent: _Node | None) -> None:
        self.key: GroupKey = node.key
        self.node = node
        self.parent = parent
        self.children: list[_Node] = []
        self.pos: dict[GroupKey, int] = {}
        self.id = next(_ids)

    def set_children(self, children: list[_Node]) -> None:
        """Set the display order and rebuild ``pos`` from it."""
        self.children = children
        self.pos = {child.key: i for i, child in enumerate(children)}


def _root_node(groups: Sequence[GroupNode]) -> GroupNode:
    """Return the synthetic node the root holds: the top-level groups as children."""
    return GroupNode(_ROOT_KEY, "", None, list(groups), None)


def _row_key(node: GroupNode) -> IssueKey | None:
    return node.row.key if node.row is not None else None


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
    return (
        old.row != new.row
        or old.label != new.label
        or old.summary != new.summary
        or old.attention != new.attention
        or old.attention_lines != new.attention_lines
    )


def header_band(palette: QPalette) -> QColor:
    """Return the group header background: the palette's base, a step off it.

    Darker in a light palette, lighter in a dark one, so the band stands out
    from the rows in both.
    """
    base = palette.color(QPalette.ColorRole.Base)
    return base.lighter(135) if is_dark(palette) else base.darker(105)


_BOLD: QFont | None = None
"""The header font, created on first use (needs no ``QGuiApplication`` before)."""


def _bold() -> QFont:
    """Return a font that sets only the weight.

    Its resolve mask holds only the weight, so the view's font (family, zoomed
    size) still applies to the rest when the delegate resolves it.
    """
    global _BOLD  # pylint: disable=global-statement  # lazy module-level cache
    if _BOLD is None:
        _BOLD = QFont()
        _BOLD.setBold(True)
    return _BOLD


@functools.lru_cache(maxsize=256)
def _qcolor(hex_colour: str) -> QColor:
    """Return the ``QColor`` of a hex colour; cached, the set of colours is small."""
    return QColor(hex_colour)


def _row_marker(row: RowView, node: GroupNode) -> tuple[Attention, str] | None:
    """Return the "!" of a row's Next Action cell: level and hover text, or ``None``.

    ``node`` is the node whose row is ``row``, at any depth; its attention lines
    (red descendants) follow the row's own reasons and can raise the level.
    """
    level = row.attention
    lines = attention_lines_text(node)
    if lines:
        level = max(level, node.attention)
    if level < Attention.YELLOW:
        return None
    parts = [ATTENTION_LEVELS[level].name, *row.attention_reasons]
    if lines:
        parts.append(lines)
    return level, "\n".join(parts)


def _label_marker(node: GroupNode) -> tuple[Attention, str] | None:
    """Return the "!" of a label-only header: its attention and lines, or ``None``."""
    text = attention_lines_text(node)
    return (node.attention, text) if text else None


def _row_paint(spec: ColumnSpec, row: RowView, node: GroupNode) -> CellPaint:
    """Return the ``CellPaint`` of a row cell from its precomputed render values."""
    values = cell(row, spec)
    link = values.link if values.link and values.link in values.text else None
    return CellPaint(
        _qcolor(values.chip) if values.chip else None,
        link,
        _row_marker(row, node) if spec.id == NEXT_ACTION_COLUMN else None,
        values.grey,
    )


class HubTreeModel(QAbstractItemModel):  # pylint: disable=too-many-instance-attributes
    """Groups as top-level nodes, their children below them to any depth.

    ``columns`` are in display order (the window sorts by ``ColumnSpec.order``).
    """

    def __init__(
        self, columns: Sequence[ColumnSpec], parent: QObject | None = None
    ) -> None:
        super().__init__(parent)
        self._columns = tuple(columns)
        self._root = _Node(_root_node(()), None)
        self._by_id: dict[int, _Node] = {self._root.id: self._root}
        """Every node by id: an index's internal id finds its parent node."""
        self._row_at: dict[IssueKey, _Node] = {}
        """Row key -> node at any depth; first in display order wins."""
        self._sort: tuple[int, Qt.SortOrder] | None = None
        self._snapshot: HubSnapshot | None = None
        self._band: QColor | None = None
        self._dark: bool | None = None

    @property
    def snapshot(self) -> HubSnapshot | None:
        """The last applied snapshot; ``None`` before the first one."""
        return self._snapshot

    # ------------------------------------------------------------------ apply

    def apply_snapshot(self, snapshot: HubSnapshot) -> None:
        """Bring the model to ``snapshot``, signalling only what changed.

        The same ``groups`` object as the last snapshot means no model work.
        Otherwise rows and nodes that are new objects get ``dataChanged``;
        ``layoutChanged`` follows only when membership, a header row, the
        snapshot order or a sort key of the active sort column changed.
        """
        prev = self._snapshot
        self._snapshot = snapshot
        if prev is not None and snapshot.groups is prev.groups:
            return
        self._band = None
        self._dark = None
        changed: list[_Node] = []
        self._root.node = _root_node(snapshot.groups)
        structural = self._sync(self._root, snapshot.groups, changed)
        self._reorder(force=structural)
        self._rebuild_row_at()
        last = len(self._columns) - 1
        for mnode in changed:
            first = self._index_of_node(mnode)
            # pylint: disable-next=no-member  # inherited Qt signal
            self.dataChanged.emit(first, first.siblingAtColumn(last))

    def _sync(
        self, mnode: _Node, new: Sequence[GroupNode], changed: list[_Node]
    ) -> bool:
        """Remove and append ``mnode``'s children by key to match ``new``, recursively.

        Kept children get their new ``GroupNode``; those whose own cells differ
        are appended to ``changed``. ``pos`` is refreshed before each
        ``end*Rows`` and before the recursion, so deeper levels resolve their
        parent index through the current positions.

        Returns:
            Whether a node was removed or added at this level or below, or a
            kept node's row turned into another issue or label-only.
        """
        fresh = {node.key: node for node in new}
        parent = self._index_of_node(mnode)
        gone = [i for i, child in enumerate(mnode.children) if child.key not in fresh]
        for first, last in _runs(gone):
            self.beginRemoveRows(parent, first, last)
            for child in mnode.children[first : last + 1]:
                self._unregister(child)
            mnode.set_children(mnode.children[:first] + mnode.children[last + 1 :])
            self.endRemoveRows()
        kept = list(mnode.children)
        added = [node for node in new if node.key not in mnode.pos]
        if added:
            start = len(mnode.children)
            self.beginInsertRows(parent, start, start + len(added) - 1)
            mnode.set_children(kept + [self._build(node, mnode) for node in added])
            self.endInsertRows()
        structural = bool(gone or added)
        for child in kept:
            node = fresh[child.key]
            old = child.node
            if old is node:
                continue
            if old.row is not node.row or _node_changed(old, node):
                changed.append(child)
            structural = structural or _row_key(old) != _row_key(node)
            child.node = node
            structural = self._sync(child, node.children, changed) or structural
        return structural

    def _build(self, node: GroupNode, parent: _Node) -> _Node:
        """Return a new registered ``_Node`` subtree for ``node``, snapshot order."""
        mnode = _Node(node, parent)
        self._by_id[mnode.id] = mnode
        mnode.set_children([self._build(child, mnode) for child in node.children])
        return mnode

    def _unregister(self, mnode: _Node) -> None:
        """Forget the ids of ``mnode`` and its subtree."""
        del self._by_id[mnode.id]
        for child in mnode.children:
            self._unregister(child)

    def _rebuild_row_at(self) -> None:
        """Map every row key to its node, pre-order in display order."""
        row_at: dict[IssueKey, _Node] = {}
        stack = list(reversed(self._root.children))
        while stack:
            mnode = stack.pop()
            row = mnode.node.row
            if row is not None:
                row_at.setdefault(row.key, mnode)
            stack.extend(reversed(mnode.children))
        self._row_at = row_at

    # ---------------------------------------------------------------- reorder

    def sort(
        self, column: int, order: Qt.SortOrder = Qt.SortOrder.AscendingOrder
    ) -> None:
        """Sort each level by the column's ``sort_key``; column ``-1`` clears it."""
        self._sort = (column, order) if 0 <= column < len(self._columns) else None
        self._reorder(force=True)
        self._rebuild_row_at()

    def _reorder(self, force: bool) -> None:
        """Re-establish snapshot order or the active sort; keep persistent indexes.

        Without ``force``, nothing is signalled when every level already has
        its target order.
        """
        targets: dict[_Node, list[_Node]] = {}
        self._targets(self._root, targets)
        if not force and all(order == n.children for n, order in targets.items()):
            return
        # pylint: disable-next=no-member  # inherited Qt signal
        self.layoutAboutToBeChanged.emit()
        old = self.persistentIndexList()
        # captured before any order changes: _location reads the current children
        locations = [self._location(index) for index in old]
        for mnode, order in targets.items():
            mnode.set_children(order)
        self.changePersistentIndexList(old, [self._index_at(loc) for loc in locations])
        self.layoutChanged.emit()  # pylint: disable=no-member  # inherited Qt signal

    def _targets(self, mnode: _Node, targets: dict[_Node, list[_Node]]) -> Any | None:
        """Fill ``targets`` with the display order of every node below ``mnode``.

        Leaves ``children`` untouched. Without a sort, the order is the
        snapshot order; with one, children sort by the extreme sort key over
        their subtree, those without rows last. The top level keeps pinned
        groups first and the PR group last.

        Returns:
            The extreme sort key over ``mnode``'s row and subtree; ``None``
            without a sort or without rows.
        """
        extremes: dict[_Node, Any] = {
            child: self._targets(child, targets) for child in mnode.children
        }
        base = [mnode.children[mnode.pos[node.key]] for node in mnode.node.children]
        if self._sort is None:
            if mnode.children:
                targets[mnode] = base
            return None
        spec = self._columns[self._sort[0]]
        desc = self._sort[1] == Qt.SortOrder.DescendingOrder
        top = mnode is self._root
        # snapshot order: Pinned & starred, then label groups in view.extra_labels order
        pinned = [c for c in base if top and is_pinned_group(c.key)]
        last = [c for c in base if top and c.key == PR_GROUP_KEY]
        rest = [c for c in base if c not in pinned and c not in last]
        keyed = [c for c in rest if extremes[c] is not None]
        keyless = [c for c in rest if extremes[c] is None]
        keyed.sort(key=extremes.__getitem__, reverse=desc)
        if mnode.children:
            targets[mnode] = pinned + keyed + keyless + last
        keys = [extremes[c] for c in keyed]
        if mnode.node.row is not None:
            keys.append(cell(mnode.node.row, spec).sort_key)
        if not keys:
            return None
        return max(keys) if desc else min(keys)

    def _location(self, index: _AnyIndex) -> _Location:
        path: list[GroupKey] = []
        mnode = self._node_of(index)
        while mnode.parent is not None:
            path.append(mnode.key)
            mnode = mnode.parent
        return tuple(reversed(path)), index.column()

    def _index_at(self, location: _Location) -> QModelIndex:
        path, column = location
        mnode = self._root
        for key in path:
            row = mnode.pos.get(key)
            if row is None:
                return QModelIndex()
            mnode = mnode.children[row]
        return self._index_of_node(mnode, column)

    def _node_of(self, index: _AnyIndex) -> _Node:
        """Return the node of a valid index: its parent's child at ``row``."""
        return self._by_id[index.internalId()].children[index.row()]

    def _index_of_node(self, mnode: _Node, column: int = 0) -> QModelIndex:
        """Return the index of ``mnode``; invalid for the root or a detached node."""
        parent = mnode.parent
        if parent is None:
            return QModelIndex()
        row = parent.pos.get(mnode.key)
        if row is None:
            return QModelIndex()
        return self.createIndex(row, column, parent.id)

    # ----------------------------------------------------------------- lookup

    def row_view(self, index: _AnyIndex) -> RowView | None:
        """Return the row of ``index``; ``None`` for a label-only group or invalid."""
        if not index.isValid():
            return None
        return self._node_of(index).node.row

    def index_of(self, key: IssueKey) -> QModelIndex:
        """Return the column-0 index of row ``key`` (or of a top-level label-only group).

        Rows at any depth first, then top-level node keys: a group's key may
        equal a member's row key when another issue heads the group.
        """
        mnode = self._row_at.get(key)
        if mnode is not None:
            return self._index_of_node(mnode)
        row = self._root.pos.get(key)
        if row is not None:
            return self.createIndex(row, 0, self._root.id)
        return QModelIndex()

    def expansion_key(self, index: _AnyIndex) -> GroupKey | None:
        """Return the key under which the node's collapse is remembered; ``None`` without children.

        A top-level group is remembered by its header issue
        (``snapshot.links.headers``), which stays stable while the group key
        (sole epic, else smallest member) shifts as members come and go.
        Top-level groups without a header, inner nodes and sentinel groups use
        their node key.
        """
        if not index.isValid():
            return None
        return self._expansion_key(self._node_of(index))

    def parent_nodes(self) -> Iterator[tuple[GroupKey, QModelIndex]]:
        """Yield ``(expansion key, column-0 index)`` of every node with children, any depth."""
        stack = list(reversed(self._root.children))
        while stack:
            mnode = stack.pop()
            key = self._expansion_key(mnode)
            if key is not None:
                yield key, self._index_of_node(mnode)
            stack.extend(reversed(mnode.children))

    def _expansion_key(self, mnode: _Node) -> GroupKey | None:
        """Return ``mnode``'s expansion key; see ``expansion_key``."""
        if not mnode.children:
            return None
        if mnode.parent is self._root and self._snapshot is not None:
            header = self._snapshot.links.headers.get(mnode.key)
            if header is not None:
                return header
        return mnode.key

    # ------------------------------------------------------------ Qt overrides

    def index(self, row: int, column: int, parent: _AnyIndex = _ROOT) -> QModelIndex:
        """Return the index of a top-level node or of a child of ``parent``.

        Bounds are checked here, not with ``hasIndex``: that would call
        ``rowCount`` and ``columnCount`` back through Python.
        """
        if parent.isValid():
            if parent.column() != 0:
                return QModelIndex()
            mnode = self._node_of(parent)
        else:
            mnode = self._root
        if not (0 <= row < len(mnode.children) and 0 <= column < len(self._columns)):
            return QModelIndex()
        return self.createIndex(row, column, mnode.id)

    @overload
    def parent(self) -> QObject | None: ...

    @overload
    def parent(self, child: _AnyIndex) -> QModelIndex: ...

    def parent(self, child: _AnyIndex | None = None) -> QObject | QModelIndex | None:
        """Return the parent node's index; ``QObject.parent()`` without args."""
        if child is None:
            return super().parent()
        if not child.isValid():
            return QModelIndex()
        mnode = self._by_id.get(child.internalId())
        if mnode is None:
            return QModelIndex()
        return self._index_of_node(mnode)

    def rowCount(self, parent: _AnyIndex = _ROOT) -> int:
        """Return the number of top-level nodes, or a node's number of children."""
        if not parent.isValid():
            return len(self._root.children)
        if parent.column() != 0:
            return 0
        return len(self._node_of(parent).children)

    def columnCount(self, parent: _AnyIndex = _ROOT) -> int:
        """Return the number of columns."""
        del parent
        return len(self._columns)

    def data(self, index: _AnyIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        """Return the node key, cell text, colours, font, tooltip, chip, link, "!" or paint.

        Nodes with children and label-only nodes are bold. Label-only nodes
        (any depth) and top-level rows with children sit on ``header_band``,
        unless the cell has its own colour or the node an attention tint.
        """
        if not index.isValid():
            return None
        return self._value(self._node_of(index), index.column(), role)

    def multiData(
        self, index: _AnyIndex, roleDataSpan: QModelRoleDataSpan | QModelRoleData
    ) -> None:
        """Fill every requested role of one cell, as ``data()`` answers it.

        Qt's ``initStyleOption`` asks several roles per painted cell; answering
        them in one call saves a Python crossing per role.
        """
        if not index.isValid():
            return
        mnode = self._node_of(index)
        column = index.column()
        for role_data in cast(Iterable[QModelRoleData], roleDataSpan):
            value = self._value(mnode, column, role_data.role())
            if value is None:
                role_data.clearData()
            else:
                role_data.setData(value)

    def _value(self, mnode: _Node, column: int, role: int) -> Any:
        """Return the value of ``role`` for the cell of ``mnode`` at ``column``."""
        node = mnode.node
        row = node.row
        if role == KEY_ROLE:
            return row.key if row is not None else node.key
        if role not in _SERVED_ROLES:
            return None
        if role == Qt.ItemDataRole.FontRole:
            return _bold() if mnode.children or row is None else None
        spec = self._columns[column]
        if row is None:
            return self._label_data(spec, node, role)
        if role == MARKER_ROLE:
            # answered here: _row_data gets the row without its node
            return _row_marker(row, node) if spec.id == NEXT_ACTION_COLUMN else None
        if role == PAINT_ROLE:
            return _row_paint(spec, row, node)
        band = mnode.parent is self._root and bool(mnode.children)
        return self._row_data(spec, row, role, band)

    def _label_data(self, spec: ColumnSpec, node: GroupNode, role: int) -> Any:
        """Return a label-only group's header text, tooltip, or attention tint / band."""
        if role == Qt.ItemDataRole.DisplayRole:
            return header_text(node) if spec.id == _TITLE else ""
        if role == Qt.ItemDataRole.ToolTipRole and spec.id == _TITLE:
            return header_tooltip(node)
        if role == MARKER_ROLE:
            return _label_marker(node) if spec.id == NEXT_ACTION_COLUMN else None
        if role == PAINT_ROLE:
            marker = _label_marker(node) if spec.id == NEXT_ACTION_COLUMN else None
            return CellPaint(None, None, marker, False)
        if role == Qt.ItemDataRole.BackgroundRole:
            tint = ATTENTION_COLOURS.get(node.attention)
            if tint is not None:
                return background(tint, self._is_dark())
            return self._header_band()
        return None

    def _row_data(self, spec: ColumnSpec, row: RowView, role: int, band: bool) -> Any:
        """Return a row cell's role value from its precomputed render values.

        A parent row's ``(done/total)`` comes from its Title render value, not
        from ``GroupNode.summary``, so a header row shows it once.
        """
        if role == Qt.ItemDataRole.ToolTipRole:
            return spec.tooltip(row)
        values = cell(row, spec)
        if role == Qt.ItemDataRole.DisplayRole:
            return values.text
        if role == Qt.ItemDataRole.BackgroundRole:
            if values.colour:
                return background(_qcolor(values.colour), self._is_dark())
            tint = ATTENTION_COLOURS.get(row.attention)
            if tint is not None:
                return background(tint, self._is_dark())
            return self._header_band() if band else None
        if role == Qt.ItemDataRole.ForegroundRole:
            return GREY if values.grey else None
        if role == LINK_ROLE:
            return values.link
        return None

    def _header_band(self) -> QColor:
        """Return the header band, read from the palette once per snapshot."""
        if self._band is None:
            self._band = header_band(QGuiApplication.palette())
        return self._band

    def _is_dark(self) -> bool:
        """Return whether the app palette is dark, read once per snapshot."""
        if self._dark is None:
            self._dark = is_dark(QGuiApplication.palette())
        return self._dark

    def reset_palette_cache(self) -> None:
        """Forget the palette-derived values; the next ``data()`` reads them anew."""
        self._band = None
        self._dark = None

    def headerData(
        self,
        section: int,
        orientation: Qt.Orientation,
        role: int = Qt.ItemDataRole.DisplayRole,
    ) -> Any:
        """Return header text, Next Action tooltip, first-click sort order."""
        if orientation != Qt.Orientation.Horizontal or not (
            0 <= section < len(self._columns)
        ):
            return None
        spec = self._columns[section]
        if role == Qt.ItemDataRole.DisplayRole:
            return spec.header
        if role == Qt.ItemDataRole.InitialSortOrderRole:
            return (
                Qt.SortOrder.DescendingOrder
                if spec.first_order == "desc"
                else Qt.SortOrder.AscendingOrder
            )
        if role == Qt.ItemDataRole.ToolTipRole and spec.id == NEXT_ACTION_COLUMN:
            return NEXT_ACTION_HEADER_TIP
        return None
