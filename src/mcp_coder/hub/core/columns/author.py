"""Author column: the PR author of a PR row, the current user as ``me``.

Every render function is a pure function of one ``RowView`` and reads only
the ``PR_AUTHOR`` cell the PR-row builder sets. Issue rows have no such cell,
so the column is empty there and filters as "(Blanks)". Hidden by default.
"""

from __future__ import annotations

from ..model import RowView
from ..pr_rows import PR_AUTHOR
from ..sources.issue_cache import ME
from ..sources.pr_health import PR
from .base import ColumnSpec
from .pr import _none


def _text(row: RowView) -> str:
    """Return the PR author; ``""`` on an issue row."""
    return row.cells.get(PR_AUTHOR) or ""


AUTHOR_COLUMN = ColumnSpec(
    id="author",
    header="Author",
    order=57,
    width=120,
    default_visible=False,
    parts=frozenset({PR.name, ME.name}),
    text=_text,
    sort_key=lambda row: _text(row).casefold(),
    background=_none,
    tooltip=lambda row: _text(row) or None,
    filter_values=lambda row: (_text(row),),
)
