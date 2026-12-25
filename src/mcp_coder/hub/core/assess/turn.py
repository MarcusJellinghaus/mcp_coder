"""Turn glyphs and the hold text shared by the Next Action contributor's modules.

``TURN_CELL`` carries the glyph saying who acts next; ``Next`` pairs it with
the next-action text.
"""

from __future__ import annotations

from collections.abc import Sequence

from ..model import CellKey, HoldReason, IssueKey
from .hold import BlockerHold, LabelHold, blocker_refs

TURN_CELL: CellKey[str] = CellKey("turn")
"""The row's Turn glyph; absent when no turn applies."""

TURN_ME = "👤"
"""Your turn (assigned to you, or to nobody)."""

TURN_OTHERS = "👥"
"""Someone else's turn."""

TURN_BOT_WAIT = "⏳"
"""Waiting for the bot."""

TURN_BOT = "🤖"
"""Bot working."""

TURN_HOLD = "⏸"
"""On hold."""

TURN_DONE = "✓"
"""Nothing to do."""

Next = tuple[str, str]
"""``(next action text, turn glyph)``; ``""`` = no turn."""

_SHOWN_BLOCKERS = 3
"""Blockers named in the hold text; the rest are counted as ``+K``."""


def hold_text(key: IssueKey, reasons: Sequence[HoldReason]) -> str:
    """Return ``on hold: blocked by #N[, #M]``, ``on hold: label <name>`` or the reason.

    At most ``_SHOWN_BLOCKERS`` refs are named; ``+K`` counts the other open
    blockers, known refs and a ``+K more`` remainder alike.
    """
    refs = blocker_refs(key, reasons)
    if refs:
        more = sum(r.more for r in reasons if isinstance(r, BlockerHold))
        extra = max(len(refs) - _SHOWN_BLOCKERS, 0) + more
        text = "on hold: blocked by " + ", ".join(refs[:_SHOWN_BLOCKERS])
        return text + (f" +{extra}" if extra > 0 else "")
    first = reasons[0] if reasons else None
    if isinstance(first, LabelHold):
        return f"on hold: label {first.text}"
    if first is not None:
        return f"on hold: {first.text}"
    return "on hold"
