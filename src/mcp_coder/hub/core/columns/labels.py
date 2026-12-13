"""Labels column: the issue's labels without ``status-*`` ones.

Every render function is a pure function of one ``RowView`` and reads only
the ``LABELS`` cell the ``status`` contributor sets. PR rows have no such
cell and show blank. The column is hidden by default and shown from the
header's column chooser. Its filter offers one value per label; a row
without labels filters as "(Blanks)".
"""

from __future__ import annotations

from ..assess.status import LABELS
from ..model import ISSUE, RowView
from .base import ColumnSpec
from .pr import _none


def _names(row: RowView) -> tuple[str, ...]:
    """Return the label names; ``()`` for a row without labels or no cell."""
    return row.cells.get(LABELS) or ()


def _text(row: RowView) -> str:
    """Return the label names joined by ``", "``; ``""`` without labels."""
    return ", ".join(_names(row))


LABELS_COLUMN = ColumnSpec(
    id="labels",
    header="Labels",
    order=58,
    width=140,
    default_visible=False,
    parts=frozenset({ISSUE}),
    text=_text,
    sort_key=lambda row: _text(row).casefold(),
    background=_none,
    tooltip=lambda row: _text(row) or None,
    filter_values=lambda row: _names(row) or ("",),
)
