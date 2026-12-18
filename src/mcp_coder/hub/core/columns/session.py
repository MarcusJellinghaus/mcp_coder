"""Session column: the issue's vscodeclaude session, from ``SESSION_CELL``.

Every render function is a pure function of one ``RowView`` and reads only
the cell the ``interactive_session`` contributor sets.
"""

from __future__ import annotations

from ..actions.sessions import REOPEN_SESSION, SHOW_SESSION
from ..assess.interactive_session import SESSION_CELL
from ..model import RowView
from ..sources.sessions import SESSIONS
from .base import ColumnSpec
from .basic import _none

NOT_REOPENABLE = "Not reopenable: "
"""Prefix of the tooltip line that explains a refused reopen."""


def session_text(row: RowView) -> str:
    """Return the cell text (``▶ open``, ``closed``, …); ``""`` without a cell."""
    cell = row.cells.get(SESSION_CELL)
    return cell.text if cell is not None else ""


def session_tooltip(row: RowView) -> str | None:
    """Return the Folder / Git / VS Code lines, the decision and the reopen refusal."""
    cell = row.cells.get(SESSION_CELL)
    if cell is None:
        return None
    lines = [*cell.lines, *cell.decision_lines]
    if cell.refusal is not None:
        lines.append(f"{NOT_REOPENABLE}{cell.refusal}")
    return "\n".join(lines) or None


def session_refusal(row: RowView) -> str | None:
    """Return why the row's closed session cannot be reopened; ``None`` otherwise."""
    cell = row.cells.get(SESSION_CELL)
    return cell.refusal if cell is not None else None


SESSION_COLUMN = ColumnSpec(
    id="session",
    header="Session",
    order=47,
    width=90,
    default_visible=True,
    parts=frozenset({SESSIONS.name}),
    text=session_text,
    sort_key=session_text,
    background=_none,
    tooltip=session_tooltip,
    double_click=(SHOW_SESSION.id, REOPEN_SESSION.id),
    filter_values=lambda row: (session_text(row),),
    refusal=session_refusal,
)
