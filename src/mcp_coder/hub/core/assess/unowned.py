"""``unowned`` contributor: an open human step that nobody is assigned to.

Sessions start only for issues assigned to the hub user, so an open issue at a
session-eligible human step without an assignee waits for nobody. The row is
raised to yellow with a reason; a higher level from the label or another
contributor still wins.

Must run after ``status`` (100, sets ``draft.status`` and the assignment),
``attention`` (120, so this reason follows the label reason) and ``hold``
(150, sets ``draft.held``), and before ``next_action`` (330), so rows with a
live session or unknown sessions are covered too. Skips context rows.
"""

from __future__ import annotations

from ..model import AssessContext, Attention, RowFacts
from .awaiting_blocker import AWAITING_BLOCKER_ID
from .base import RowDraft

UNOWNED_REASON = "nobody assigned — no session will start"


class UnownedContributor:
    """Raises unassigned rows at a session-eligible human step to yellow."""

    name = "unowned"
    order = 170

    def contribute(self, facts: RowFacts, ctx: AssessContext, draft: RowDraft) -> None:
        """Raise yellow for an open, unheld, non-parent row nobody is assigned to.

        The default status (01) and ``status-01b`` never count. The open check
        is needed because the ``active`` selector also picks closed issues
        with a session; the parent check because an epic-label parent is not
        held.
        """
        issue = facts.issue.value
        status = draft.status
        if (
            issue is None
            or issue["state"] != "open"
            or draft.context
            or status is None
            or not status.session_eligible
            or status.default
            or status.internal_id == AWAITING_BLOCKER_ID
            or draft.held
            or facts.key in ctx.links.is_parent
            or draft.assignment != "none"
        ):
            return
        draft.raise_attention(Attention.YELLOW, UNOWNED_REASON)
