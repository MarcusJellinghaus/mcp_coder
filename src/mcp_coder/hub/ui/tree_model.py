"""One-level tree model over ``HubSnapshot.groups``.

Snapshots are applied incrementally by key (remove, insert, reorder,
``dataChanged``), never with a model reset, so selection, expansion and
scroll position survive a refresh. Cell roles are lookups of the render values
precomputed at publish time (``render.cell``); only tooltips call a
``ColumnSpec`` function, on demand.
"""

from __future__ import annotations

import functools
import itertools
from collections.abc import Iterable, Sequence
from typing import Any, NamedTuple, overload

from PySide6.QtCore import (
    QAbstractItemModel,
    QModelIndex,
    QObject,
    QPersistentModelIndex,
    Qt,
)
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPalette

from ..core.columns.base import ColumnSpec
from ..core.groups import (
    FAVOURITES_KEY,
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
    "CHIP_ROLE",
    "GREY",
    "KEY_ROLE",
    "LINK_ROLE",
    "MARKER_ROLE",
    "NEXT_ACTION_HEADER_TIP",
    "AttentionLevel",
    "HubTreeModel",
    "header_band",
]

KEY_ROLE: int = Qt.ItemDataRole.UserRole + 1
"""Role returning the node's key: the row key, or the key of a label-only group."""

CHIP_ROLE: int = Qt.ItemDataRole.UserRole + 3
"""Role returning the cell's chip ``QColor`` (or ``None``); columns with a ``chip``."""

LINK_ROLE: int = Qt.ItemDataRole.UserRole + 4
"""Role returning the cell's link text (e.g. ``#7``); ``None`` without a link."""

MARKER_ROLE: int = Qt.ItemDataRole.UserRole + 5
"""Role returning ``(level, hover text)`` of the cell's "!" marker, or ``None``; Next Action cells only."""

GREY = QColor(128, 128, 128)
"""Text colour of dimmed rows and of cells reading a stale part."""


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
    " Help → Legend explains the colours."
)
"""Header tooltip of the Next Action column; Help → Legend has the full text."""

_TITLE = "title"
"""Column id whose cells carry a group's label and summary."""
_NEXT_ACTION = "next_action"
"""Column id with the attention legend header tooltip."""

_SERVED_ROLES = frozenset(
    {
        int(Qt.ItemDataRole.DisplayRole),
        int(Qt.ItemDataRole.FontRole),
        int(Qt.ItemDataRole.BackgroundRole),
        int(Qt.ItemDataRole.ForegroundRole),
        int(Qt.ItemDataRole.ToolTipRole),
        CHIP_ROLE,
        LINK_ROLE,
        MARKER_ROLE,
    }
)
"""Roles ``data()`` answers besides ``KEY_ROLE``; others return ``None`` at once."""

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


def _is_header(group: _Group) -> bool:
    """Return whether a top-level node is a group header, not a standalone row.

    Headers: a node with children, a label-only node, or Pinned & starred.
    """
    return bool(group.children) or group.node.row is None or group.key == FAVOURITES_KEY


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


def _row_marker(row: RowView, node: GroupNode | None) -> tuple[Attention, str] | None:
    """Return the "!" of a row's Next Action cell: level and hover text, or ``None``.

    ``node`` is the top-level node the row heads, if any; its attention lines
    (red children) follow the row's own reasons and can raise the level.
    """
    level = row.attention
    lines = None
    if node is not None and node.row is row:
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


def _shows_relations(group: _Group | None, spec: ColumnSpec) -> bool:
    """Return whether a cell shows relations: Title cells of group children only.

    Children of a pinned group (Pinned & starred, "Label: X") are in no work
    group, so they show none.
    """
    return group is not None and not is_pinned_group(group.key) and spec.id == _TITLE


class HubTreeModel(QAbstractItemModel):  # pylint: disable=too-many-instance-attributes
    """Groups as top-level nodes, their children one level below.

    ``columns`` are in display order (the window sorts by ``ColumnSpec.order``).
    """

    def __init__(
        self, columns: Sequence[ColumnSpec], parent: QObject | None = None
    ) -> None:
        super().__init__(parent)
        self._columns = tuple(columns)
        self._groups: list[_Group] = []
        self._by_key: dict[GroupKey, _Group] = {}
        self._by_id: dict[int, _Group] = {}
        self._pos: dict[GroupKey, int] = {}
        self._parent_of: dict[IssueKey, GroupKey] = {}
        self._header_of: dict[IssueKey, GroupKey] = {}
        self._snapshot_order: list[GroupKey] = []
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
        nodes = {node.key: node for node in snapshot.groups}
        removed = self._remove_groups(nodes)
        # a list, not a generator: every group must be synced before storing
        synced = [self._sync_children(g, nodes[g.key]) for g in self._groups]
        inserted = self._insert_groups(
            [n for n in snapshot.groups if n.key not in self._by_key]
        )
        changed, values_reorder = self._store_values(nodes)
        order = [node.key for node in snapshot.groups]
        structural = removed or any(synced) or inserted
        structural = structural or order != self._snapshot_order
        self._snapshot_order = order
        if structural or values_reorder:
            self._reorder()
        last = len(self._columns) - 1
        for group_key, child_key in changed:
            first = self._index_at((group_key, child_key, 0))
            # pylint: disable-next=no-member  # inherited Qt signal
            self.dataChanged.emit(first, first.siblingAtColumn(last))

    def _remove_groups(self, nodes: dict[GroupKey, GroupNode]) -> bool:
        """Remove the groups missing from ``nodes``.

        Returns:
            Whether a group was removed.
        """
        gone = [i for i, group in enumerate(self._groups) if group.key not in nodes]
        for first, last in _runs(gone):
            self.beginRemoveRows(QModelIndex(), first, last)
            for group in self._groups[first : last + 1]:
                del self._by_key[group.key]
                del self._by_id[group.id]
            del self._groups[first : last + 1]
            self._rebuild_pos()
            self.endRemoveRows()
        return bool(gone)

    def _sync_children(self, group: _Group, node: GroupNode) -> bool:
        """Remove and append ``group``'s children by key to match ``node``.

        Returns:
            Whether a child was removed or added.
        """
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
        return bool(gone or added)

    def _insert_groups(self, nodes: list[GroupNode]) -> bool:
        """Append the groups of ``nodes``.

        Returns:
            Whether a group was inserted.
        """
        if not nodes:
            return False
        start = len(self._groups)
        self.beginInsertRows(QModelIndex(), start, start + len(nodes) - 1)
        for node in nodes:
            group = _Group(node)
            self._groups.append(group)
            self._by_key[group.key] = group
            self._by_id[group.id] = group
        self._rebuild_pos()
        self.endInsertRows()
        return True

    def _store_values(
        self, nodes: dict[GroupKey, GroupNode]
    ) -> tuple[list[tuple[GroupKey, IssueKey | None]], bool]:
        """Store the snapshot's nodes and rows in the kept structure.

        A row counts as changed when it is a new object (identity only).

        Returns:
            ``(group key, child key | None)`` of every changed node or row, and
            whether a header row key, a child order or a sort key of the active
            sort column changed (the display order needs ``_reorder``).
        """
        spec = self._columns[self._sort[0]] if self._sort is not None else None

        def resorts(old: RowView | None, new: RowView | None) -> bool:
            if spec is None or old is None or new is None or old is new:
                return False
            return bool(cell(old, spec).sort_key != cell(new, spec).sort_key)

        changed: list[tuple[GroupKey, IssueKey | None]] = []
        reorder = False
        for group in self._groups:
            node = nodes[group.key]
            old_node = group.node
            if old_node is not node:
                if _node_changed(old_node, node):
                    changed.append((group.key, None))
                old_head = old_node.row.key if old_node.row is not None else None
                new_head = node.row.key if node.row is not None else None
                reorder = (
                    reorder
                    or old_head != new_head
                    or resorts(old_node.row, node.row)
                    or [c.key for c in old_node.children]
                    != [c.key for c in node.children]
                )
            group.node = node
            fresh = {child.key: child for child in node.children}
            for i, old in enumerate(group.children):
                new = fresh[old.key]
                if new is not old:
                    changed.append((group.key, old.key))
                    reorder = reorder or resorts(old, new)
                group.children[i] = new
        return changed, reorder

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

        def row_key(row: RowView) -> Any:
            return cell(row, spec).sort_key

        for group in groups:
            group.children = sorted(group.node.children, key=row_key, reverse=desc)
        # snapshot order: Pinned & starred, then label groups in view.extra_labels order
        pinned = [g for g in groups if is_pinned_group(g.key)]
        last = [g for g in groups if g.key == PR_GROUP_KEY]
        rest = [
            g for g in groups if not is_pinned_group(g.key) and g.key != PR_GROUP_KEY
        ]
        keyed = [g for g in rest if g.node.row is not None or g.children]
        keyless = [g for g in rest if g.node.row is None and not g.children]

        def group_key(group: _Group) -> Any:
            """Return the extreme sort key over the header row and the children."""
            rows = list(group.children)
            if group.node.row is not None:
                rows.append(group.node.row)
            keys = [row_key(row) for row in rows]
            return max(keys) if desc else min(keys)

        return pinned + sorted(keyed, key=group_key, reverse=desc) + keyless + last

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
        """Return the node key, cell text, colours, font, tooltip, chip, link or "!".

        Group headers are bold on ``header_band``, unless the cell has its own
        colour or the row an attention tint.
        """
        if not index.isValid():
            return None
        parent_group = self._group_of(index)
        if parent_group is not None:
            row: RowView | None = parent_group.children[index.row()]
            node = None
            header = False
        else:
            group = self._groups[index.row()]
            node = group.node
            row = node.row
            header = _is_header(group)
        if role == KEY_ROLE:
            return row.key if row is not None else node.key if node else None
        if role not in _SERVED_ROLES:
            return None
        if role == Qt.ItemDataRole.FontRole:
            return _bold() if header else None
        spec = self._columns[index.column()]
        if role == MARKER_ROLE and row is not None:
            # answered here: issue-headed headers reach _row_data without their node
            return _row_marker(row, node) if spec.id == _NEXT_ACTION else None
        if row is None:
            return self._label_data(spec, node, role) if node is not None else None
        return self._row_data(spec, row, role, header, parent_group)

    def _label_data(self, spec: ColumnSpec, node: GroupNode, role: int) -> Any:
        """Return a label-only group's header text, tooltip, or attention tint / band."""
        if role == Qt.ItemDataRole.DisplayRole:
            return header_text(node) if spec.id == _TITLE else ""
        if role == Qt.ItemDataRole.ToolTipRole and spec.id == _TITLE:
            return header_tooltip(node)
        if role == MARKER_ROLE:
            return _label_marker(node) if spec.id == _NEXT_ACTION else None
        if role == Qt.ItemDataRole.BackgroundRole:
            tint = ATTENTION_COLOURS.get(node.attention)
            if tint is not None:
                return background(tint, self._is_dark())
            return self._header_band()
        return None

    def _row_data(  # pylint: disable=too-many-arguments,too-many-positional-arguments
        self,
        spec: ColumnSpec,
        row: RowView,
        role: int,
        header: bool,
        parent_group: _Group | None,
    ) -> Any:
        """Return a row cell's role value from its precomputed render values.

        A parent row's ``(done/total)`` comes from its Title render value, not
        from ``GroupNode.summary``, so a header row shows it once.
        """
        if role == Qt.ItemDataRole.ToolTipRole:
            tip = spec.tooltip(row)
            if row.relation_lines and _shows_relations(parent_group, spec):
                lines = row.relation_lines
                return "\n".join([*lines, tip] if tip else lines)
            return tip
        values = cell(row, spec)
        if role == Qt.ItemDataRole.DisplayRole:
            text = values.text
            if row.relation_prefix and _shows_relations(parent_group, spec):
                return f"{row.relation_prefix} {text}"
            return text
        if role == Qt.ItemDataRole.BackgroundRole:
            if values.colour:
                return background(_qcolor(values.colour), self._is_dark())
            tint = ATTENTION_COLOURS.get(row.attention)
            if tint is not None:
                return background(tint, self._is_dark())
            return self._header_band() if header else None
        if role == Qt.ItemDataRole.ForegroundRole:
            return GREY if values.grey else None
        if role == CHIP_ROLE:
            return _qcolor(values.chip) if values.chip else None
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
        if role == Qt.ItemDataRole.ToolTipRole and spec.id == _NEXT_ACTION:
            return NEXT_ACTION_HEADER_TIP
        return None

    def flags(self, index: _AnyIndex) -> Qt.ItemFlag:
        """Return enabled and selectable for every valid cell."""
        if not index.isValid():
            return Qt.ItemFlag.NoItemFlags
        return Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
