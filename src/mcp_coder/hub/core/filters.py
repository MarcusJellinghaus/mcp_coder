"""Filter stage: Show bot / human / unassigned hide rows; they never grey them."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import asdict, dataclass

from .model import RowView
from .rows.favourites import is_favourite
from .settings import Settings


@dataclass(frozen=True)
class Filters:
    """The three Show toggles; independent predicates, a row must pass each."""

    show_bot: bool = True
    show_human: bool = True
    show_unassigned: bool = True

    @classmethod
    def from_settings(cls, settings: Settings) -> Filters:
        """Read ``filters.show_*`` from the settings (defaults: all on).

        Returns:
            The saved toggles.
        """
        return cls(
            show_bot=bool(settings.get("filters.show_bot", True)),
            show_human=bool(settings.get("filters.show_human", True)),
            show_unassigned=bool(settings.get("filters.show_unassigned", True)),
        )

    def to_dict(self) -> dict[str, bool]:
        """Return the toggles keyed as under ``filters`` in ``hub.json``."""
        return asdict(self)


def _passes(row: RowView, filters: Filters) -> bool:
    """Return whether the row passes every Show toggle.

    Favourites pass every Show toggle. A row without a known category is never
    hidden; status 01 (the ``default`` status) is not affected by Show
    unassigned.
    """
    if is_favourite(row):
        return True
    if row.category is None:
        return True
    if row.category in ("bot_pickup", "bot_busy") and not filters.show_bot:
        return False
    if row.category == "human_action" and not filters.show_human:
        return False
    past_01 = row.status is not None and not row.status.default
    return not (past_01 and row.assignment == "none" and not filters.show_unassigned)


def apply_filters(rows: Sequence[RowView], filters: Filters) -> tuple[RowView, ...]:
    """Drop the rows failing a Show toggle.

    Returns:
        The passing rows in the same order.
    """
    return tuple(row for row in rows if _passes(row, filters))
