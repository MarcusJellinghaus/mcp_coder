"""View modes and the highlight stage, the only source of row greying."""

from __future__ import annotations

import dataclasses
from collections.abc import Callable, Sequence

from .model import LinkIndex, RowView, ViewMode
from .rows.merged import is_kept_merged

Finisher = Callable[[RowView, bool], RowView]
"""Render-stage hook: returns the row with ``dimmed`` and its render values set."""

ACTIVE = ViewMode("active", "Active", 10, "active", "colours")
ACTIVE_GROUPS = ViewMode("active_groups", "Active groups", 20, "groups", "colours")
NEXT_IN_GROUPS = ViewMode(
    "next_in_groups", "Next tasks in groups", 30, "groups", "next"
)
ALL = ViewMode("all", "All", 40, "all", "colours")

VIEW_MODES: list[ViewMode] = [ACTIVE, ACTIVE_GROUPS, NEXT_IN_GROUPS, ALL]


def resolve_view_mode(modes: Sequence[ViewMode], mode_id: str | None) -> ViewMode:
    """Return the mode with ``mode_id``; an unknown or missing id falls back to Active.

    Returns:
        The matching mode, else the mode with id ``"active"`` (``ACTIVE`` when
        ``modes`` has none).
    """
    by_id = {mode.id: mode for mode in modes}
    if mode_id is not None and mode_id in by_id:
        return by_id[mode_id]
    return by_id.get(ACTIVE.id, ACTIVE)


def is_dimmed(row: RowView, mode: ViewMode, links: LinkIndex) -> bool:
    """Return whether the mode's highlight dims ``row``.

    Kept merged rows are always dimmed. Otherwise ``colours`` dims nothing,
    ``active`` dims context rows, ``next`` dims rows outside
    ``links.next_to_pick``.
    """
    if is_kept_merged(row):
        return True
    if mode.highlight == "active":
        return row.context
    if mode.highlight == "next":
        return row.key not in links.next_to_pick
    return False


def apply_highlight(
    rows: Sequence[RowView],
    mode: ViewMode,
    links: LinkIndex,
    finish: Finisher | None = None,
) -> tuple[RowView, ...]:
    """Set ``dimmed`` per the mode's highlight (see ``is_dimmed``).

    With ``finish`` (the render stage), each row is passed to it with its
    ``dimmed`` value instead, so one replace sets ``dimmed`` and the render
    values.

    Returns:
        The rows in the same order with ``dimmed`` set.
    """
    if finish is not None:
        return tuple(finish(row, is_dimmed(row, mode, links)) for row in rows)
    return tuple(
        dataclasses.replace(row, dimmed=is_dimmed(row, mode, links)) for row in rows
    )
