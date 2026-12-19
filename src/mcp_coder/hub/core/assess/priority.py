"""``priority`` contributor: the rank that orders rows by what needs me first.

Runs on context rows too, so groups sort by every member. Must run after
``status`` (100) and ``hold`` (150): it reads the status, assignment and
``held`` from the draft. Ties within a rank are broken in ``assess_row`` by
``updated_at`` (oldest first), repo config order and issue number.
"""

from __future__ import annotations

from mcp_coder.workflow_utils.issue_helpers import ignore_reasons
from mcp_coder.workflows.vscodeclaude.types import ISSUE_YOUR_TURN_ID

from ..model import AssessContext, RowFacts
from .base import RowDraft


def rank_of(facts: RowFacts, ctx: AssessContext, draft: RowDraft) -> tuple[int, int]:
    """Return ``(rank, tie-break)``; the first matching rank wins.

    1. An open issue with a session-eligible, non-failure status assigned
       to me, not held and without an ignore label; also ``status-11q``
       assigned to me without an ignore label, even when blockers hold it.
    2. A failure status.
    3. An open issue blocking others; more transitively blocked issues first
       (``blocks_count`` of its ``WorkOrder``, else the direct count).
    4. The next issue to start in its epic.
    5. Everything else.
    """
    issue = facts.issue.value
    if issue is None:
        return (5, 0)
    status, key = draft.status, facts.key
    no_ignore = not ignore_reasons(issue["labels"], False, ctx.labels.ignore_labels)
    if (
        issue["state"] == "open"
        and status is not None
        and (
            (status.session_eligible and not draft.held)
            or status.internal_id == ISSUE_YOUR_TURN_ID
        )
        and not status.failure
        and draft.assignment == "me"
        and no_ignore
    ):
        return (1, 0)
    if status is not None and status.failure:
        return (2, 0)
    if issue["state"] == "open" and (blocked := ctx.links.blocking.get(key)):
        order = ctx.links.work_order.get(key)
        return (3, -(order.blocks_count if order is not None else len(blocked)))
    if key in ctx.links.next_in_epic:
        return (4, 0)
    return (5, 0)


class PriorityContributor:
    """Sets ``draft.rank``."""

    name = "priority"
    order = 250

    def contribute(self, facts: RowFacts, ctx: AssessContext, draft: RowDraft) -> None:
        """Rank the row."""
        draft.rank = rank_of(facts, ctx, draft)
