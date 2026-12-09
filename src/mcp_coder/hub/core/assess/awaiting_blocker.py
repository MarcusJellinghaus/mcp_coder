"""``awaiting_blocker`` contributor: ``status-01b`` rows released by their blockers.

An issue parked at ``status-01b:analysed-awaiting-blocker`` waits for its open
native blockers; while one is open, ``next_action`` shows the hold text. Once
the count drops to 0 and no ignore label holds it, a why-line says the issue is
up for re-analysis (assigned to me) or needs an assignee (unassigned).

Skips context rows and rows with a session or a sessions error, where the
session texts stand.
"""

from __future__ import annotations

from mcp_coder.mcp_workspace_github import IssueData
from mcp_coder.workflow_utils.issue_helpers import ignore_reasons

from ..links import resolve_ref
from ..model import AssessContext, IssueKey, RowFacts
from ..sources.sessions import SESSIONS
from .base import RowDraft
from .hold import short_ref

AWAITING_BLOCKER_ID = "analysed_awaiting_blocker"
"""``internal_id`` of the ``status-01b`` label."""


def _released(issue: IssueData, ctx: AssessContext, key: IssueKey) -> str:
    """Return the why-line of a released row: the closed blockers, all of them."""
    refs = [resolve_ref(ref, {}, ctx.repos) for ref in issue.get("blocked_by") or []]
    closed = [ref.key for ref in refs if ref.state != "open"]
    if not closed:
        return "blocker released — re-analysis"
    return (
        "blocker "
        + ", ".join(short_ref(key, other) for other in closed)
        + " closed — re-analysis"
    )


class AwaitingBlockerContributor:
    """Adds the released why-line of ``status-01b`` rows."""

    name = "awaiting_blocker"
    order = 320

    def contribute(self, facts: RowFacts, ctx: AssessContext, draft: RowDraft) -> None:
        """Add one why-line once no blocker is open and no ignore label holds."""
        issue = facts.issue.value
        if (
            draft.context
            or issue is None
            or draft.status is None
            or draft.status.internal_id != AWAITING_BLOCKER_ID
        ):
            return
        fact = facts.get(SESSIONS)
        if fact is not None and (
            fact.error is not None
            or any(not part.to_be_deleted for part in fact.value or ())
        ):
            return
        if issue.get("blocked_by_open") != 0 or ignore_reasons(
            issue["labels"], False, ctx.labels.ignore_labels
        ):
            return
        if draft.assignment == "me":
            draft.why.append(_released(issue, ctx, facts.key))
        elif draft.assignment == "none":
            draft.why.append("assign to re-analyse")
