"""``kept_merged`` contributor: kept merged rows need nothing and sort last.

A kept row is a closed issue that stays visible because it was merged during
this hub run (see ``rows.merged``). Runs after every contributor that raises
attention on context rows (``status`` 100, ``attention`` 120,
``jenkins_mismatch`` 200) and after ``priority`` (250), so its reset wins.
"""

from __future__ import annotations

from ..model import AssessContext, Attention, RowFacts
from .base import RowDraft

KEPT_RANK = (6, 0)
"""After every rank of ``priority.rank_of`` (1–5)."""


def is_kept_closed(draft: RowDraft, facts: RowFacts) -> bool:
    """Return whether the row is a closed context row, i.e. kept by ``kept_merged``.

    Every selector except ``active`` picks open issues only, so a closed
    context row can only come from ``kept_merged``.
    """
    issue = facts.issue.value
    return draft.context and issue is not None and issue["state"] == "closed"


class KeptMergedContributor:
    """Resets attention and ranks kept merged rows last."""

    name = "kept_merged"
    order = 300

    def contribute(self, facts: RowFacts, ctx: AssessContext, draft: RowDraft) -> None:
        """Clear the attention and its reasons and set ``KEPT_RANK`` on kept rows."""
        del ctx
        if not is_kept_closed(draft, facts):
            return
        draft.attention = Attention.NONE
        draft.attention_reasons.clear()
        draft.rank = KEPT_RANK
