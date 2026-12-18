"""PR column: the PR number and its health flags; double-click opens the PR.

Every render function is a pure function of one ``RowView`` and reads only
the ``PR_CELL`` the ``pr_cell`` contributor sets. ``parts`` names the
``pr_health`` part so the UI greys the cell while that fact is in error.
"""

from __future__ import annotations

from ..assess.pr_cell import PR_CELL, shown_flags
from ..model import ISSUE, RowView
from ..sources.pr_health import PR
from .base import ColumnSpec


def _text(row: RowView) -> str:
    """Return ``#<number> · <flags>``; either half may be missing.

    Flags show their label; good news is hidden behind any bad flag.
    """
    cell = row.cells.get(PR_CELL)
    if cell is None:
        return ""
    head = f"#{cell.number}" if cell.number else ""
    flags = ", ".join(flag.shown for flag in shown_flags(cell.flags))
    return " · ".join(part for part in (head, flags) if part)


def _tooltip(row: RowView) -> str | None:
    """Return url, branch, CI run, one ``<flag>: <source>`` line per flag, notes."""
    cell = row.cells.get(PR_CELL)
    if cell is None:
        return None
    lines = [
        *([cell.url] if cell.url else []),
        *([f"branch: {cell.branch}"] if cell.branch else []),
        *([f"CI run: {cell.ci_run_url}"] if cell.ci_run_url else []),
        *(f"{flag.text}: {flag.source}" for flag in cell.flags),
        *cell.notes,
    ]
    return "\n".join(lines) or None


def _sort_key(row: RowView) -> int:
    """Return the PR number; rows without a PR sort first."""
    cell = row.cells.get(PR_CELL)
    if cell is None:
        return 0
    return cell.number or 0


def _filter_values(row: RowView) -> tuple[str, ...]:
    """Return the text of each flag; ``""`` without a PR cell or without flags."""
    cell = row.cells.get(PR_CELL)
    return tuple(flag.text for flag in cell.flags) if cell and cell.flags else ("",)


def _link(row: RowView) -> str | None:
    """Return ``#<number>``; ``None`` without a PR number."""
    cell = row.cells.get(PR_CELL)
    return f"#{cell.number}" if cell is not None and cell.number else None


def _none(row: RowView) -> str | None:
    """Return no background, so the row's attention tint shows."""
    del row
    return None


PR_COLUMN = ColumnSpec(
    id="pr",
    header="PR",
    order=44,
    width=200,
    default_visible=True,
    parts=frozenset({PR.name, ISSUE}),
    text=_text,
    sort_key=_sort_key,
    background=_none,
    tooltip=_tooltip,
    double_click=("open_pr",),
    filter_values=_filter_values,
    link=_link,
)
