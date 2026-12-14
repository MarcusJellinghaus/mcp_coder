"""``epic`` contributor: the ``progress`` cell and epic why-lines.

Sets ``PROGRESS`` on every row with listed sub-issues; the Title column
shows it as `` (done/total)``. Label-only nodes, at any depth, show progress through
the grouper's ``GroupNode.summary`` instead. Rank 4 comes from ``priority``,
which reads ``links.next_in_epic`` itself. Dict and set lookups only, no
per-row scans.
"""

from __future__ import annotations

from ..model import AssessContext, CellKey, RowFacts
from .base import RowDraft

PROGRESS: CellKey[tuple[int, int]] = CellKey("progress")
"""``(done, total)`` sub-issues of a parent row; unset without listed sub-issues."""


def progress_text(done: int, total: int) -> str:
    """Return the epic progress counter ``(done/total)``."""
    return f"({done}/{total})"


class EpicContributor:
    """Sets ``progress``; adds ``epic: done/total done`` and ``next in epic``."""

    name = "epic"
    order = 200

    def contribute(self, facts: RowFacts, ctx: AssessContext, draft: RowDraft) -> None:
        """Set the progress cell; append the progress and next-in-epic why-lines."""
        if progress := ctx.links.progress.get(facts.key):
            draft.set_cell(PROGRESS, progress)
            draft.why.append(f"epic: {progress[0]}/{progress[1]} done")
        if facts.key in ctx.links.next_in_epic:
            draft.why.append("next in epic")
