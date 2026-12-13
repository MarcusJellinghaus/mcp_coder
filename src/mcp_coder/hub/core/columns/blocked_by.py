"""Blocked by column: a row's open blockers as short refs (``#111, #42 (owner/x)``).

Every render function is a pure function of one ``RowView`` and reads only
``row.hold_reasons`` (the ``BlockerHold``s the ``hold`` contributor sets), so
blockers in any work group and in unshown repos are listed. A blocker of the
row's own repo shows as ``#N``, one of another repo as ``#N (owner/repo)``;
open blockers without a known ref add their ``+K more`` line, and a row whose
blockers are only counted shows ``N open``. Rows without a blocker hold (PR
rows included) are blank and filter as "(Blanks)".
"""

from __future__ import annotations

from ..assess.hold import BlockerHold, blocker_refs
from ..model import ISSUE, IssueKey, RowView
from .base import ColumnSpec
from .pr import _none


def _holds(row: RowView) -> list[BlockerHold]:
    """Return the row's blocker holds in order."""
    return [r for r in row.hold_reasons if isinstance(r, BlockerHold)]


def _text(row: RowView) -> str:
    """Return the short refs plus ``+K more``, ``N open`` (count only) or ``""``."""
    holds = _holds(row)
    refs = blocker_refs(row.key, holds)
    if refs:
        return ", ".join([*refs, *(h.text for h in holds if h.ref is None)])
    total = sum(h.more for h in holds)
    return f"{total} open" if total else ""


def _sort_key(row: RowView) -> tuple[int, tuple[IssueKey, ...]]:
    """Return ``(open blocker count, blocker keys)``; keys sort numerically."""
    holds = _holds(row)
    keys = tuple(h.ref.key for h in holds if h.ref is not None)
    return (len(keys) + sum(h.more for h in holds), keys)


def _filter_values(row: RowView) -> tuple[str, ...]:
    """Return one value per known blocker, else the cell text (``""``: Blanks)."""
    return blocker_refs(row.key, _holds(row)) or (_text(row),)


def _tooltip(row: RowView) -> str | None:
    """Return each blocker hold's own text, one per line; ``None`` without one."""
    return "\n".join(h.text for h in _holds(row)) or None


BLOCKED_BY_COLUMN = ColumnSpec(
    id="blocked_by",
    header="Blocked by",
    order=42,
    width=110,
    default_visible=True,
    parts=frozenset({ISSUE}),
    text=_text,
    sort_key=_sort_key,
    background=_none,
    tooltip=_tooltip,
    filter_values=_filter_values,
)
