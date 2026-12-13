"""Pure notification rules: which rows turned red, the tray count, the start-up gate.

Notifications are computed by diffing delivered snapshots in the UI (the
bridge is latest-wins, so the UI compares the snapshots it actually received);
they are not a snapshot field. Context rows are never compared or counted.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from .model import Attention, HubSnapshot, IssueKey, RowView

GATE_TIMEOUT = timedelta(minutes=10)
"""Notifications start at the latest this long after the first snapshot."""

ATTENTION_MARKER = "!"
"""Glyph drawn in the Next Action cell of a row at yellow or above."""


@dataclass(frozen=True)
class Notification:
    """One row that rose to red or dark red between two snapshots."""

    issue: IssueKey
    level: Attention
    reason: str


def needs_attention(row: RowView) -> bool:
    """Return whether a row counts for the tray and group headers: non-context, red or dark red."""
    return not row.context and row.attention >= Attention.RED


def compared_rows(snapshot: HubSnapshot) -> dict[IssueKey, RowView]:
    """Return the non-context rows the window lists, by key, in ``rows`` order.

    ``rows`` is the scope after Show toggles and column filters, so the tray
    counts what the window shows and a filter change never notifies.
    """
    return {row.key: row for row in snapshot.rows if not row.context}


def attention_counts(snapshot: HubSnapshot) -> tuple[int, int]:
    """Return ``(issues, prs)``: compared rows needing attention, split by ``kind``."""
    issues = prs = 0
    for row in compared_rows(snapshot).values():
        if needs_attention(row):
            if row.kind == "pr":
                prs += 1
            else:
                issues += 1
    return issues, prs


def top_reasons(snapshot: HubSnapshot) -> tuple[str, ...]:
    """Return the attention reasons of the rows needing attention.

    Rows order, each reason once (first occurrence wins).
    """
    reasons: dict[str, None] = {}
    for row in compared_rows(snapshot).values():
        if needs_attention(row):
            reasons.update(dict.fromkeys(row.attention_reasons))
    return tuple(reasons)


def worst_level(snapshot: HubSnapshot) -> Attention:
    """Return the highest attention over compared rows; ``NONE`` without rows."""
    return max(
        (row.attention for row in compared_rows(snapshot).values()),
        default=Attention.NONE,
    )


def diff(prev: HubSnapshot, new: HubSnapshot) -> list[Notification]:
    """Return the rows of ``new`` that rose to red or dark red since ``prev``.

    Rows compared in both snapshots only: added, removed and context rows never
    notify, so a row entering the scope or a filter already red stays silent.

    Returns:
        One notification per risen row, in ``new.rows`` order;
        its reason joins all of the row's attention reasons with ``"; "``.
    """
    old = compared_rows(prev)
    notes: list[Notification] = []
    for key, row in compared_rows(new).items():
        before = old.get(key)
        if (
            before is not None
            and needs_attention(row)
            and row.attention > before.attention
        ):
            # Reasons are in contributor order without their level, so all
            # are kept: the one that raised the row may be any of them.
            reason = "; ".join(row.attention_reasons)
            notes.append(Notification(key, row.attention, reason))
    return notes


def gate_open(snapshot: HubSnapshot, first_taken_at: datetime) -> bool:
    """Return whether start-up is over and notifications may be shown.

    Returns:
        ``True`` once every source has finished a run (successfully or not),
        or once ``GATE_TIMEOUT`` has passed since ``first_taken_at``.
    """
    every_source_ran = all(
        state.last_ok is not None or state.last_error is not None
        for state in snapshot.sources.values()
    )
    return every_source_ran or snapshot.taken_at - first_taken_at >= GATE_TIMEOUT


def format_notification(note: Notification) -> str:
    """Return ``"<repo>#<number> <level>: <reason>"``; no ``": "`` without reason."""
    full_name, number = note.issue
    repo = full_name.split("/")[-1]
    level = note.level.name.lower().replace("_", " ")
    text = f"{repo}#{number} {level}"
    return f"{text}: {note.reason}" if note.reason else text
