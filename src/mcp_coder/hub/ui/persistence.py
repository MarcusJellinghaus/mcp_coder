"""Save and restore the window's table and window state in ``hub.json``.

Table state is a plain dict keyed by ``ColumnSpec.id`` so added or removed
columns never break a restore: unknown ids are ignored, columns missing from
the state keep their spec defaults. Window geometry and dock / toolbar state
are Qt's opaque byte arrays, stored as base64 text. The tree nodes the user
collapsed are stored under ``COLLAPSED_KEY`` as ``[repo, number]`` pairs.
"""

from __future__ import annotations

import base64
import binascii
from collections.abc import Mapping, Sequence
from typing import Any

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtWidgets import QMainWindow, QTreeView

from ..core.columns.base import ColumnSpec
from ..core.model import GroupKey

__all__ = [
    "COLLAPSED_KEY",
    "FLEX_COLUMN",
    "SAVE_DELAY_MS",
    "TABLE_KEY",
    "WINDOW_KEY",
    "ZOOM_KEY",
    "load_collapsed",
    "restore_table",
    "restore_window",
    "table_state",
    "window_state",
]

TABLE_KEY = "table"
WINDOW_KEY = "window"
ZOOM_KEY = "zoom"
"""Zoom level (float), saved together with the table state."""
COLLAPSED_KEY = "collapsed"
"""Tree nodes the user collapsed: a sorted list of ``[repo, number]`` pairs."""
SAVE_DELAY_MS = 500
"""Debounce of the table save after a header change."""
FLEX_COLUMN = "title"
"""Column sized from the viewport: its width is never saved nor restored."""

_GEOMETRY = "geometry"
_STATE = "state"
_DESC = "desc"
_ASC = "asc"


def table_state(tree: QTreeView, columns: Sequence[ColumnSpec]) -> dict[str, Any]:
    """Return the visibility, width and sort of ``tree``'s columns.

    A hidden column has no ``width``: Qt reports 0 for it, and the restore
    keeps its spec width (or the width it had before it was hidden). Neither
    has ``FLEX_COLUMN``: its width follows the viewport.
    """
    saved: dict[str, dict[str, Any]] = {}
    for column, spec in enumerate(columns):
        hidden = tree.isColumnHidden(column)
        entry: dict[str, Any] = {"visible": not hidden}
        if not hidden and spec.id != FLEX_COLUMN:
            entry["width"] = tree.columnWidth(column)
        saved[spec.id] = entry
    header = tree.header()
    section = header.sortIndicatorSection()
    sort_column = columns[section].id if 0 <= section < len(columns) else None
    descending = header.sortIndicatorOrder() == Qt.SortOrder.DescendingOrder
    return {
        "columns": saved,
        "sort": {"column": sort_column, "order": _DESC if descending else _ASC},
    }


def restore_table(
    tree: QTreeView, columns: Sequence[ColumnSpec], state: Mapping[str, Any]
) -> None:
    """Apply a ``table_state`` dict to ``tree``; malformed parts are skipped.

    A saved ``FLEX_COLUMN`` width is ignored.
    """
    saved = state.get("columns")
    if isinstance(saved, Mapping):
        for column, spec in enumerate(columns):
            entry = saved.get(spec.id)
            if not isinstance(entry, Mapping):
                continue
            width = entry.get("width")
            if (
                spec.id != FLEX_COLUMN
                and isinstance(width, int)
                and not isinstance(width, bool)
                and width > 0
            ):
                tree.setColumnWidth(column, width)
            visible = entry.get("visible")
            if isinstance(visible, bool):
                tree.setColumnHidden(column, not visible)

    sort = state.get("sort")
    if not isinstance(sort, Mapping):
        return
    ids = [spec.id for spec in columns]
    sort_column = sort.get("column")
    if sort_column not in ids:
        return
    order = (
        Qt.SortOrder.DescendingOrder
        if sort.get("order") == _DESC
        else Qt.SortOrder.AscendingOrder
    )
    tree.sortByColumn(ids.index(sort_column), order)


def load_collapsed(value: Any) -> set[GroupKey]:
    """Return the collapsed keys saved under ``COLLAPSED_KEY``.

    Malformed parts are skipped. Sentinel keys (empty repo, numbers 0 / -1,
    ``label:`` repos) are valid.
    """
    keys: set[GroupKey] = set()
    if not isinstance(value, (list, tuple)):
        return keys
    for entry in value:
        if not isinstance(entry, (list, tuple)) or len(entry) != 2:
            continue
        repo, number = entry
        if (
            isinstance(repo, str)
            and isinstance(number, int)
            and not isinstance(number, bool)
        ):
            keys.add((repo, number))
    return keys


def _encode(data: QByteArray) -> str:
    return base64.b64encode(data.data()).decode("ascii")


def _decode(value: Any) -> QByteArray | None:
    if not isinstance(value, str):
        return None
    try:
        return QByteArray(base64.b64decode(value, validate=True))
    except (binascii.Error, ValueError):
        return None


def window_state(window: QMainWindow) -> dict[str, str]:
    """Return the window's geometry and toolbar / dock state as base64 text."""
    return {
        _GEOMETRY: _encode(window.saveGeometry()),
        _STATE: _encode(window.saveState()),
    }


def restore_window(window: QMainWindow, state: Mapping[str, Any]) -> None:
    """Apply a ``window_state`` dict; missing or invalid entries are skipped."""
    geometry = _decode(state.get(_GEOMETRY))
    if geometry is not None:
        window.restoreGeometry(geometry)
    dock_state = _decode(state.get(_STATE))
    if dock_state is not None:
        window.restoreState(dock_state)
