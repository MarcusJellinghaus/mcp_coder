"""Assigned to column: the issue's assignee logins, the current user as ``me``.

Every render function is a pure function of one ``RowView`` and reads only
the ``ASSIGNEES`` cell the ``status`` contributor sets. The column is hidden
by default and shown from the header's column chooser. Its filter offers one
value per login; an unassigned row filters as "(Blanks)".
"""

from __future__ import annotations

from ..assess.status import ASSIGNEES
from ..model import ISSUE, RowView
from ..sources.issue_cache import ME
from .base import ColumnSpec
from .pr import _none


def _names(row: RowView) -> tuple[str, ...]:
    """Return the assignee names; ``()`` for an unassigned row or no cell."""
    return row.cells.get(ASSIGNEES) or ()


def _text(row: RowView) -> str:
    """Return the assignee names joined by ``", "``; ``""`` when unassigned."""
    return ", ".join(_names(row))


ASSIGNED_TO_COLUMN = ColumnSpec(
    id="assigned_to",
    header="Assigned to",
    order=55,
    width=120,
    default_visible=False,
    parts=frozenset({ISSUE, ME.name}),
    text=_text,
    sort_key=lambda row: _text(row).casefold(),
    background=_none,
    tooltip=lambda row: _text(row) or None,
    filter_values=lambda row: _names(row) or ("",),
)
