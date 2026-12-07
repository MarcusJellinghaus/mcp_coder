"""``epic`` contributor: epic progress and next-in-epic why-lines.

Adds why-lines only. The tree shows progress through the grouper's
``GroupNode.summary``; rank 4 comes from ``priority``, which reads
``links.next_in_epic`` itself. Dict and set lookups only, no per-row scans.
"""

from __future__ import annotations

from ..model import AssessContext, RowFacts
from .base import RowDraft


class EpicContributor:
    """Adds ``epic: done/total done`` and ``next in epic`` why-lines."""

    name = "epic"
    order = 200

    def contribute(self, facts: RowFacts, ctx: AssessContext, draft: RowDraft) -> None:
        """Append the epic's progress and whether the row is next in its epic."""
        if progress := ctx.links.progress.get(facts.key):
            draft.why.append(f"epic: {progress[0]}/{progress[1]} done")
        if facts.key in ctx.links.next_in_epic:
            draft.why.append("next in epic")
