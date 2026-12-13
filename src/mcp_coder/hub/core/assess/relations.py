"""``relations`` contributor: how a row relates to the other rows of its group.

Writes ``RELATIONS`` with ``↳`` (sub-issue of) only, for a parent with the same
``LinkIndex.components`` group key, so the symbol points at a row of the same
work group. Blockers are not relations: the Blocked by column and the Title
marker show them. Rows outside any group and rows without such a parent get no
cell.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..model import AssessContext, CellKey, IssueKey, RowFacts
from .base import RowDraft
from .hold import short_ref

SUB_ISSUE_OF = "↳"


@dataclass(frozen=True)
class Relation:
    """One relation of a row to another row of its group."""

    symbol: str
    other: IssueKey
    text: str
    """Symbol and meaning, e.g. ``↳ sub-issue of #1647``."""


RELATIONS: CellKey[tuple[Relation, ...]] = CellKey("relations")


class RelationsContributor:
    """Sets ``RELATIONS`` from the sub-issue edges inside the group."""

    name = "relations"
    order = 160

    def contribute(self, facts: RowFacts, ctx: AssessContext, draft: RowDraft) -> None:
        """Collect the parents of the row that share its group."""
        links = ctx.links
        key = facts.key
        group = links.components.get(key)
        if group is None:
            return
        relations = tuple(
            Relation(
                SUB_ISSUE_OF, p, f"{SUB_ISSUE_OF} sub-issue of {short_ref(key, p)}"
            )
            for p, kids in links.epics.items()
            if key in kids and links.components.get(p) == group
        )
        if relations:
            draft.set_cell(RELATIONS, relations)
