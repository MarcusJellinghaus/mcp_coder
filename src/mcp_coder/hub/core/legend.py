"""The ordered table of row symbols behind Help → Legend's Symbols section.

Entries are in row reading order: column ``order``, then position in the
cell. The legend numbers them by list position; those numbers are not stable
identifiers across versions. Glyphs come from the constants and formatters
the cell code uses, so the legend and the cells cannot drift apart. The
Statuses section reads the label catalogue through ``statuses_in_flow_order``
and ``actor_text``, so a label added to ``labels.json`` shows without code
changes.
"""

from __future__ import annotations

from dataclasses import dataclass

from mcp_coder.config.label_config import LabelCatalogue, StatusInfo

from .assess.epic import progress_text
from .assess.interactive_session import SESSION_OPEN, SESSION_UNKNOWN
from .assess.next_action import NO_ACTION
from .columns.base import ColumnSpec
from .columns.basic import (
    BLOCKER_MARKER,
    LABEL_FAVOURITE_TIP,
    LOCAL_FAVOURITE_MARKER,
    LOCAL_FAVOURITE_TIP,
    NEXT_ACTION_COLUMN,
    PINNED_MARKER,
    STATUS_COLUMN,
    STATUS_UNKNOWN,
    TITLE_COLUMN,
)
from .columns.jenkins import FAILURE_MARK, JENKINS_COLUMN, SUCCESS_MARK
from .columns.session import SESSION_COLUMN
from .columns.turn import TURN_COLUMN, TURN_MEANINGS, TURN_ORDER
from .columns.work_order import WORK_ORDER_COLUMN, order_text
from .notify import ATTENTION_MARKER

ACTORS: dict[str, str] = {
    "human_action": "human",
    "bot_pickup": "bot (queued)",
    "bot_busy": "bot (running)",
}
"""Who acts on a status, in words, by ``StatusInfo.category``."""


def statuses_in_flow_order(catalogue: LabelCatalogue) -> tuple[StatusInfo, ...]:
    """Return every workflow label sorted by ``flow``.

    The sort is stable, so ties keep ``labels.json`` order; labels without a
    ``flow`` come last.
    """
    return tuple(
        sorted(
            catalogue.statuses.values(),
            key=lambda info: (info.flow is None, info.flow or 0),
        )
    )


def actor_text(info: StatusInfo) -> str:
    """Return who acts on the status, e.g. ``"human, bots follow up"``.

    Empty for a label without a category.
    """
    if info.category is None:
        return ""
    words = ACTORS[info.category]
    if info.bots_follow_up:
        words += ", bots follow up"
    return words


@dataclass(frozen=True)
class SymbolEntry:
    """One row symbol: its glyph, the column it appears in and its meaning."""

    glyph: str
    """The symbol or an example of it, without trailing space."""
    column: ColumnSpec
    """The column whose header the legend shows; its order gives the reading order."""
    meaning: str


SYMBOLS: tuple[SymbolEntry, ...] = (
    SymbolEntry(
        BLOCKER_MARKER.strip(),
        TITLE_COLUMN,
        "has an open blocker; the Blocked by column names it",
    ),
    SymbolEntry(PINNED_MARKER.strip(), TITLE_COLUMN, LABEL_FAVOURITE_TIP),
    SymbolEntry(LOCAL_FAVOURITE_MARKER.strip(), TITLE_COLUMN, LOCAL_FAVOURITE_TIP),
    SymbolEntry(
        progress_text(2, 5),
        TITLE_COLUMN,
        "epic progress: done / total sub-issues of the epic, at the end of every"
        " parent row's title and of group headers",
    ),
    SymbolEntry(
        STATUS_UNKNOWN,
        STATUS_COLUMN,
        "status unknown, or two or more status labels",
    ),
    SymbolEntry(
        order_text(1),
        WORK_ORDER_COLUMN,
        "work order in the group; the tooltip lists what it blocks (and how many"
        " transitively), the critical path, its blockers and a dependency cycle."
        " Parents, lone children and PR rows show nothing",
    ),
    SymbolEntry(SUCCESS_MARK, JENKINS_COLUMN, "newest build succeeded"),
    SymbolEntry(
        FAILURE_MARK,
        JENKINS_COLUMN,
        "newest finished build did not succeed; its result follows (failure,"
        " aborted, unstable …)",
    ),
    SymbolEntry(SESSION_OPEN, SESSION_COLUMN, "the issue's VS Code session is open"),
    SymbolEntry(SESSION_UNKNOWN, SESSION_COLUMN, "sessions unknown"),
    *(SymbolEntry(glyph, TURN_COLUMN, TURN_MEANINGS[glyph]) for glyph in TURN_ORDER),
    SymbolEntry(
        ATTENTION_MARKER,
        NEXT_ACTION_COLUMN,
        "attention marker on rows at yellow or above and on group headers with a"
        " red child; hover it for the reason",
    ),
    SymbolEntry(
        NO_ACTION,
        NEXT_ACTION_COLUMN,
        "an ignore_status parent with open sub-issues",
    ),
)
"""Every row symbol in row reading order; list position = legend number."""
