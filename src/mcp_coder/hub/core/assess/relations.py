"""``relations`` contributor: how a row relates to the other rows of its group.

Writes ``RELATIONS`` (``↳`` sub-issue of, ``⇢`` blocked by, ``⇠`` blocks) only
for edges whose other end has the same ``LinkIndex.components`` group key, so
every symbol points at a row of the same work group. Rows outside any group
and rows without such edges get no cell.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..model import AssessContext, CellKey, IssueKey, RowFacts
from .base import RowDraft
from .hold import issue_ref_text

SUB_ISSUE_OF = "↳"
BLOCKED_BY = "⇢"
BLOCKS = "⇠"


@dataclass(frozen=True)
class Relation:
    """One relation of a row to another row of its group."""

    symbol: str
    other: IssueKey
    text: str
    """Symbol and meaning, e.g. ``↳ sub-issue of #1647``."""


RELATIONS: CellKey[tuple[Relation, ...]] = CellKey("relations")


def _ref(key: IssueKey, other: IssueKey) -> str:
    """Return ``#N`` for an issue of the same repo, else ``#N (owner/repo)``."""
    return f"#{other[1]}" if other[0] == key[0] else issue_ref_text(other)


class RelationsContributor:
    """Sets ``RELATIONS`` from the sub-issue and blocker edges inside the group."""

    name = "relations"
    order = 160

    def contribute(self, facts: RowFacts, ctx: AssessContext, draft: RowDraft) -> None:
        """Collect parents, then open blockers, then blocked issues of the group."""
        links = ctx.links
        key = facts.key
        group = links.components.get(key)
        if group is None:
            return

        def same(other: IssueKey) -> bool:
            return links.components.get(other) == group

        parents = [p for p, kids in links.epics.items() if key in kids and same(p)]
        blockers = [b for b in links.open_blockers.get(key, ()) if same(b)]
        blocked = [b for b in links.blocking.get(key, ()) if same(b)]
        relations = (
            *(
                Relation(SUB_ISSUE_OF, p, f"{SUB_ISSUE_OF} sub-issue of {_ref(key, p)}")
                for p in parents
            ),
            *(
                Relation(BLOCKED_BY, b, f"{BLOCKED_BY} blocked by {_ref(key, b)}")
                for b in blockers
            ),
            *(Relation(BLOCKS, b, f"{BLOCKS} blocks {_ref(key, b)}") for b in blocked),
        )
        if relations:
            draft.set_cell(RELATIONS, relations)
