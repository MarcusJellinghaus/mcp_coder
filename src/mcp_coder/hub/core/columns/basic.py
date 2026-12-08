"""H1a columns: Repo, Issue, Title, Status and Next Action.

Every render function is a pure function of one ``RowView``.
"""

from __future__ import annotations

from ..actions.open_issue import OPEN_ISSUE
from ..actions.refresh_issue import REFRESH_ISSUE
from ..assess.status import is_status_reason
from ..model import ISSUE, RowView
from ..publish import STATUS_ROWS
from ..sources.issue_cache import LAUNCH_PREVIEW, ME
from ..sources.sessions import SESSIONS
from .base import ColumnSpec

NEXT_ACTION_PARTS: frozenset[str] = frozenset(
    {ISSUE, SESSIONS.name, LAUNCH_PREVIEW.name, STATUS_ROWS.name, ME.name}
)
"""Parts the Next Action column reads, global parts included."""

HELD_MARKER = "⏸ "
"""Prefix of the Issue cell of a held row; the only place ``RowView.held`` shows."""


def _none(row: RowView) -> str | None:
    """Return no background."""
    del row
    return None


def _issue_text(row: RowView) -> str:
    """Return ``#<number>``, prefixed with the held marker for a held row.

    The sort key stays ``row.key``, so the marker does not change the sort.
    """
    return f"{HELD_MARKER if row.held else ''}#{row.key[1]}"


def _status_text(row: RowView) -> str:
    """Return the status name without ``status-``.

    ``?`` only for unknown or 2+ status labels; other attention reasons on a
    row without a status leave the cell empty.
    """
    if row.status is not None:
        return row.status.name.removeprefix("status-")
    return "?" if any(map(is_status_reason, row.attention_reasons)) else ""


def _status_sort(row: RowView) -> str:
    """Return the status prefix (e.g. ``01b``); rows without a status sort first."""
    return row.status.short if row.status is not None else ""


def _status_bg(row: RowView) -> str | None:
    """Return the label colour as ``#rrggbb``; ``None`` without a status."""
    return f"#{row.status.color}" if row.status is not None else None


def _status_tip(row: RowView) -> str | None:
    """Return the label description, else the attention reasons."""
    if row.status is not None:
        return row.status.description
    return "\n".join(row.attention_reasons) or None


def _next_text(row: RowView) -> str:
    """Return the busy label while an action runs, else the next action."""
    return row.busy or row.next_action


def _next_tip(row: RowView) -> str | None:
    """Return the why lines, the attention reasons and the selectors."""
    return "\n".join(
        [
            *row.why,
            *row.attention_reasons,
            f"listed because: {', '.join(row.selected_by)}",
        ]
    )


REPO_COLUMN = ColumnSpec(
    id="repo",
    header="Repo",
    order=10,
    width=120,
    default_visible=True,
    parts=frozenset(),
    text=lambda row: row.repo_name,
    sort_key=lambda row: row.repo_name,
    background=_none,
    tooltip=lambda row: row.key[0],
    filter_values=lambda row: (row.repo_name,),
)
ISSUE_COLUMN = ColumnSpec(
    id="issue",
    header="Issue",
    order=20,
    width=70,
    default_visible=True,
    parts=frozenset({ISSUE}),
    text=_issue_text,
    sort_key=lambda row: row.key,
    background=_none,
    tooltip=lambda row: row.url,
    double_click=(OPEN_ISSUE.id,),
)
TITLE_COLUMN = ColumnSpec(
    id="title",
    header="Title",
    order=30,
    width=360,
    default_visible=True,
    parts=frozenset({ISSUE}),
    text=lambda row: row.title,
    sort_key=lambda row: row.title.casefold(),
    background=_none,
    tooltip=lambda row: row.title,
)
STATUS_COLUMN = ColumnSpec(
    id="status",
    header="Status",
    order=40,
    width=180,
    default_visible=True,
    parts=frozenset({ISSUE}),
    text=_status_text,
    sort_key=_status_sort,
    background=_status_bg,
    tooltip=_status_tip,
    double_click=(REFRESH_ISSUE.id,),
    filter_values=lambda row: (_status_text(row),),
)
NEXT_ACTION_COLUMN = ColumnSpec(
    id="next_action",
    header="Next Action",
    order=50,
    width=260,
    default_visible=True,
    parts=NEXT_ACTION_PARTS,
    text=_next_text,
    sort_key=lambda row: row.next_action,
    background=_none,
    tooltip=_next_tip,
)
