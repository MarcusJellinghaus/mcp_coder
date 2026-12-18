"""Turn column: one glyph per row saying who acts next.

Every render function is a pure function of one ``RowView`` and reads only
the ``TURN_CELL`` the Next Action contributor (or the PR-row builder) sets.
Rows without the cell show an empty cell and sort last.
"""

from __future__ import annotations

from ..assess.next_action import (
    TURN_BOT,
    TURN_BOT_WAIT,
    TURN_CELL,
    TURN_DONE,
    TURN_HOLD,
    TURN_ME,
    TURN_OTHERS,
)
from ..model import RowView
from .base import ColumnSpec
from .basic import NEXT_ACTION_PARTS, _none

TURN_ORDER: tuple[str, ...] = (
    TURN_ME,
    TURN_OTHERS,
    TURN_BOT_WAIT,
    TURN_BOT,
    TURN_HOLD,
    TURN_DONE,
)
"""Sort order of the Turn glyphs; rows without a turn sort last."""

TURN_MEANINGS: dict[str, str] = {
    TURN_ME: "your turn: a human step assigned to you or to nobody",
    TURN_OTHERS: "someone else's turn: a human step assigned to others only",
    TURN_BOT_WAIT: "waiting for the bot to pick it up",
    TURN_BOT: "the bot is working on it",
    TURN_HOLD: "on hold: ignore label or open blocker",
    TURN_DONE: "nothing to do: waiting for merge, merged or cleaned up automatically",
}
"""Meaning of each glyph: the column tooltip and the legend text.

The legend counts glyphs in its texts, so a meaning holds no glyph, ``—``,
``!``, ``?``, ``✓``, ``✗`` or ``#<digit>``.
"""


def turn_text(row: RowView) -> str:
    """Return the row's Turn glyph; ``""`` without one."""
    return row.cells.get(TURN_CELL) or ""


def _turn_sort(row: RowView) -> int:
    """Return the glyph's index in ``TURN_ORDER``; rows without a turn sort last."""
    glyph = turn_text(row)
    return TURN_ORDER.index(glyph) if glyph in TURN_ORDER else len(TURN_ORDER)


def _turn_tip(row: RowView) -> str | None:
    """Return the meaning of the row's glyph; ``None`` without one."""
    return TURN_MEANINGS.get(turn_text(row))


TURN_COLUMN = ColumnSpec(
    id="turn",
    header="Turn",
    order=48,
    width=50,
    default_visible=True,
    parts=NEXT_ACTION_PARTS,
    text=turn_text,
    sort_key=_turn_sort,
    background=_none,
    tooltip=_turn_tip,
    filter_values=lambda row: (turn_text(row),),
)
