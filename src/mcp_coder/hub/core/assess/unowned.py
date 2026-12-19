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

from mcp_coder.workflows.vscodeclaude.types import ISSUE_YOUR_TURN_ID

from ..model import AssessContext, Attention, RowFacts
from .awaiting_blocker import AWAITING_BLOCKER_ID
from .base import RowDraft
from .hold import only_blocker_holds

UNOWNED_REASON = "nobody assigned — no session will start"

YOUR_TURN_UNOWNED_REASON = "nobody assigned — answer or approve on GitHub"
"""Reason of an unassigned ``status-11q`` row, which starts no session anyway."""


class UnownedContributor:
    """Raises unassigned rows at a session-eligible human step to yellow."""

    name = "unowned"
    order = 170

    def contribute(self, facts: RowFacts, ctx: AssessContext, draft: RowDraft) -> None:
        """Raise yellow for an open, unheld, non-parent row nobody is assigned to.

        The default status (01) and ``status-01b`` never count. ``status-11q``
        counts although it starts no session, also when only blockers hold
        it, with ``YOUR_TURN_UNOWNED_REASON``. The open check is needed
        because the ``active`` selector also picks closed issues with a
        session; the parent check because an epic-label parent is not held.
        """
        issue = facts.issue.value
        status = draft.status
        your_turn = status is not None and status.internal_id == ISSUE_YOUR_TURN_ID
        if (
            issue is None
            or issue["state"] != "open"
            or draft.context
            or status is None
            or (not status.session_eligible and not your_turn)
            or status.default
            or status.internal_id == AWAITING_BLOCKER_ID
            or (
                draft.held
                and not (your_turn and only_blocker_holds(draft.hold_reasons))
            )
            or facts.key in ctx.links.is_parent
            or draft.assignment != "none"
        ):
            return
        draft.raise_attention(
            Attention.YELLOW, YOUR_TURN_UNOWNED_REASON if your_turn else UNOWNED_REASON
        )
