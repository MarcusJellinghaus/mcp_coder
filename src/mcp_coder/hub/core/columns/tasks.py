"""Tasks column: open / total checkbox tasks of the issue body.

Every render function is a pure function of one ``RowView`` and reads only
the ``TASKS`` cell the ``tasks`` contributor sets. The column is hidden by
default (R-14, D-21) and shown from the header's column chooser.

Rows without tasks sort as ``(0, 0, 0)``, like PR / Jenkins: first ascending,
last descending, since the tree sorts with ``reverse=desc``. The tooltip lists
task text written by possibly untrusted authors, so every line is escaped.
"""

from __future__ import annotations

import html

from ..assess.tasks import TASKS
from ..model import ISSUE, RowView
from .base import ColumnSpec

_MAX_LINES = 5
_MAX_CHARS = 80


def _text(row: RowView) -> str:
    """Return ``<open> open / <total>``, ``done / <total>``, or ``""``."""
    cell = row.cells.get(TASKS)
    if cell is None:
        return ""
    if cell.open == 0:
        return f"done / {cell.total}"
    return f"{cell.open} open / {cell.total}"


def _sort_key(row: RowView) -> tuple[int, int, int]:
    """Return ``(1, open, total)``; rows without tasks ``(0, 0, 0)``."""
    cell = row.cells.get(TASKS)
    if cell is None:
        return (0, 0, 0)
    return (1, cell.open, cell.total)


def _cut(text: str) -> str:
    """Return ``text`` cut to ``_MAX_CHARS`` characters, ending in ``…`` if cut."""
    if len(text) <= _MAX_CHARS:
        return text
    return text[: _MAX_CHARS - 1] + "…"


def _tooltip(row: RowView) -> str | None:
    """Return up to ``_MAX_LINES`` open tasks as rich text; ``None`` if none open."""
    cell = row.cells.get(TASKS)
    if cell is None or not cell.open_items:
        return None
    lines = [_cut(item) for item in cell.open_items[:_MAX_LINES]]
    if (more := len(cell.open_items) - _MAX_LINES) > 0:
        lines.append(f"… {more} more")
    return "<qt>" + "<br>".join(html.escape(line) for line in lines)


def _none(row: RowView) -> str | None:
    """Return no background, so the row's attention tint shows."""
    del row
    return None


TASKS_COLUMN = ColumnSpec(
    id="tasks",
    header="Tasks",
    order=60,
    width=100,
    default_visible=False,
    parts=frozenset({ISSUE}),
    text=_text,
    sort_key=_sort_key,
    background=_none,
    tooltip=_tooltip,
)
