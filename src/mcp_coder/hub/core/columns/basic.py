"""H1a columns: Repo, Issue, Title, Status and Next Action.

Every render function is a pure function of one ``RowView``.
"""

from __future__ import annotations

from ..actions.open_issue import OPEN_ISSUE
from ..actions.open_pr import OPEN_PR
from ..actions.refresh_issue import REFRESH_ISSUE
from ..assess.epic import PROGRESS, progress_text
from ..assess.hold import BlockerHold, LabelHold
from ..assess.status import IGNORED_STATUS, is_status_reason
from ..assess.work_order import WORK_ORDER
from ..model import ISSUE, HoldReason, RowView
from ..pr_rows import FOR_ISSUES
from ..publish import STATUS_ROWS
from ..rows.favourites import FAVOURITES, is_local_favourite
from ..sources.issue_cache import LAUNCH_PREVIEW, ME
from ..sources.sessions import SESSIONS
from .base import ColumnSpec

NEXT_ACTION_PARTS: frozenset[str] = frozenset(
    {ISSUE, SESSIONS.name, LAUNCH_PREVIEW.name, STATUS_ROWS.name, ME.name}
)
"""Parts the Next Action column reads, global parts included."""

BLOCKER_MARKER = "🛑 "
"""Title cell prefix of a row with an open blocker (``BlockerHold``)."""

LABEL_MARKER = "⏸"
"""Issue cell marker of a row held by an ignore label (any non-blocker hold)."""

HELD_TIP = "Held — the bot will not start work on this issue."
"""First line of the Issue tooltip of a held row."""

PINNED_MARKER = "📌 "
"""Title cell prefix of a row pinned by GitHub label."""

LOCAL_FAVOURITE_MARKER = "★ "
"""Title cell prefix of a row starred on this machine."""

LOCAL_FAVOURITE_TIP = "starred on this machine"
"""Title tooltip line of a starred row."""

LABEL_FAVOURITE_TIP = "pinned by GitHub label"
"""Title tooltip line of a pinned row."""

STATUS_UNKNOWN = "?"
"""Status cell text of an unknown status or two or more status labels."""

FOR_ISSUES_TIP = "for"
"""Prefix of the Title tooltip line naming the issues a PR row's PR is for."""


def _none(row: RowView) -> str | None:
    """Return no background."""
    del row
    return None


def _label_holds(row: RowView) -> list[HoldReason]:
    """Return the row's non-blocker hold reasons (a plain ``HoldReason`` counts)."""
    return [r for r in row.hold_reasons if not isinstance(r, BlockerHold)]


def hold_markers(row: RowView) -> str:
    """Return ``⏸ `` for a row with an ignore-label hold, else ``""``.

    A plain ``HoldReason`` counts as a label hold. Open blockers are not
    marked here: the Title cell shows them (``BLOCKER_MARKER``).
    """
    return f"{LABEL_MARKER} " if _label_holds(row) else ""


def _issue_text(row: RowView) -> str:
    """Return ``#<number>``, prefixed with ``⏸ `` for a label hold.

    The sort key stays ``row.key``, so the marker does not change the sort.
    """
    return f"{hold_markers(row)}#{row.key[1]}"


def _hold_line(reason: HoldReason) -> str:
    """Return the indented tooltip line of one label hold reason."""
    if isinstance(reason, LabelHold) and reason.description:
        return f'  {LABEL_MARKER} label "{reason.text}" — {reason.description}'
    return f'  {LABEL_MARKER} label "{reason.text}"'


def _issue_tip(row: RowView) -> str:
    """Return ``HELD_TIP`` and one line per label hold, then the issue URL.

    Open blockers get no line: the Blocked by column names them.
    """
    labels = _label_holds(row)
    lines = [HELD_TIP, *map(_hold_line, labels)] if labels else []
    return "\n".join([*lines, row.url])


def _title_text(row: RowView) -> str:
    """Return ``🛑 `` (blocked), ``📌 `` (pinned), ``★ `` (starred), title, `` (done/total)``.

    A row with all three markers shows ``🛑 📌 ★ title``. The counter comes
    from the ``progress`` cell, so every parent row shows it exactly once.
    The sort key stays the casefolded title, so neither the markers nor the
    counter change the sort.
    """
    blocked = (
        BLOCKER_MARKER
        if any(isinstance(r, BlockerHold) for r in row.hold_reasons)
        else ""
    )
    pinned = PINNED_MARKER if FAVOURITES in row.selected_by else ""
    starred = LOCAL_FAVOURITE_MARKER if is_local_favourite(row) else ""
    text = f"{blocked}{pinned}{starred}{row.title}"
    if (progress := row.cells.get(PROGRESS)) is not None:
        text += f" {progress_text(*progress)}"
    return text


def _title_tip(row: RowView) -> str:
    """Return the title, a starred and a pinned line when they apply, then ``for #N, #M``.

    The ``for`` line names the cached issues a PR row's branch or closing
    references point to; rows without such issues have no ``for`` line.
    """
    lines = [row.title]
    if is_local_favourite(row):
        lines.append(LOCAL_FAVOURITE_TIP)
    if FAVOURITES in row.selected_by:
        lines.append(LABEL_FAVOURITE_TIP)
    if numbers := row.cells.get(FOR_ISSUES):
        lines.append(f"{FOR_ISSUES_TIP} " + ", ".join(f"#{n}" for n in numbers))
    return "\n".join(lines)


def _status_text(row: RowView) -> str:
    """Return the status name without ``status-``, else the ignore_status label.

    ``?`` only for unknown or 2+ status labels; other attention reasons on a
    row without a status leave the cell empty.
    """
    if row.status is not None:
        return row.status.name.removeprefix("status-")
    if (ignored := row.cells.get(IGNORED_STATUS)) is not None:
        return ignored.name
    return STATUS_UNKNOWN if any(map(is_status_reason, row.attention_reasons)) else ""


def _status_sort(row: RowView) -> tuple[int, int, str, float]:
    """Return the workflow-order key: no status first, then ``flow``, then labels without it.

    One tuple type for every row, so rows with and without a status compare.
    Labels sharing a ``flow`` (a failure family) sort by their prefix. The
    last element is ``-position`` of the work order, negated because the
    Status column sorts descending first (``first_order="desc"``); every row
    without a position (PR rows included) gets ``float("-inf")``, so it
    follows the positioned rows of the same status.
    """
    cell = row.cells.get(WORK_ORDER)
    last = -cell.order.position if cell is not None else float("-inf")
    status = row.status
    if status is None:
        return (0, 0, "", last)
    if status.flow is None:
        return (2, 0, status.short, last)
    return (1, status.flow, status.short, last)


def _status_chip(row: RowView) -> str | None:
    """Return the status (else ignore_status) label colour as ``#rrggbb``.

    ``None`` without either. Drawn as a chip, so the attention tint stays
    visible across the cell.
    """
    if row.status is not None:
        return f"#{row.status.color}"
    if (ignored := row.cells.get(IGNORED_STATUS)) is not None:
        return f"#{ignored.color}"
    return None


def _status_tip(row: RowView) -> str | None:
    """Return the status, else ignore_status, label description; else the reasons."""
    if row.status is not None:
        return row.status.description
    if (ignored := row.cells.get(IGNORED_STATUS)) is not None:
        return ignored.description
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
    tooltip=_issue_tip,
    double_click=(OPEN_ISSUE.id, OPEN_PR.id),
    link=lambda row: f"#{row.key[1]}",
)
TITLE_COLUMN = ColumnSpec(
    id="title",
    header="Title",
    order=30,
    width=360,
    default_visible=True,
    parts=frozenset({ISSUE}),
    text=_title_text,
    sort_key=lambda row: row.title.casefold(),
    background=_none,
    tooltip=_title_tip,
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
    background=_none,
    tooltip=_status_tip,
    double_click=(REFRESH_ISSUE.id,),
    filter_values=lambda row: (_status_text(row),),
    chip=_status_chip,
    first_order="desc",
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
