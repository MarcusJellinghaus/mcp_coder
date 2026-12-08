"""``awaiting_blocker`` contributor: ``status-01b`` rows waiting on their blockers.

An issue parked at ``status-01b:analysed-awaiting-blocker`` waits for its open
native blockers. While one is open, Next Action reads "waiting on #N, …"; once
the count drops to 0 and no ignore label holds it, a why-line says the issue is
up for re-analysis (assigned to me) or needs an assignee (unassigned).

Must run after ``next_action`` (300), which would otherwise overwrite the held
text. Skips context rows and rows with a session or a sessions error, where the
vscodeclaude decision stands.
"""

from __future__ import annotations

from collections.abc import Sequence

from mcp_coder.mcp_workspace_github import IssueData
from mcp_coder.workflow_utils.issue_helpers import has_open_blocker, ignore_reasons

from ..links import resolve_ref
from ..model import AssessContext, IssueKey, RowFacts
from ..sources.sessions import SESSIONS
from .base import RowDraft

AWAITING_BLOCKER_ID = "analysed_awaiting_blocker"
"""``internal_id`` of the ``status-01b`` label."""

_SHOWN = 3
"""Blockers named in the held text; the rest are counted as ``+K``."""


def _ref_text(key: IssueKey, own_repo: str) -> str:
    """Return ``#N`` for the row's own repo, else ``owner/repo#N``."""
    return f"#{key[1]}" if key[0] == own_repo else f"{key[0]}#{key[1]}"


def _waiting(keys: Sequence[IssueKey], count: int, own_repo: str) -> str:
    """Return the held Next Action: up to three blockers, then ``+K``.

    Without known blocker keys the count alone is shown.
    """
    if not keys:
        return f"waiting on {count} blocker(s)"
    shown = keys[:_SHOWN]
    extra = max(count, len(keys)) - len(shown)
    text = "waiting on " + ", ".join(_ref_text(key, own_repo) for key in shown)
    return text + (f" +{extra}" if extra > 0 else "")


def _released(issue: IssueData, ctx: AssessContext, own_repo: str) -> str:
    """Return the why-line of a released row: the closed blockers, all of them."""
    refs = [resolve_ref(ref, {}, ctx.repos) for ref in issue.get("blocked_by") or []]
    closed = [ref.key for ref in refs if ref.state != "open"]
    if not closed:
        return "blocker released — re-analysis"
    return (
        "blocker "
        + ", ".join(_ref_text(key, own_repo) for key in closed)
        + " closed — re-analysis"
    )


class AwaitingBlockerContributor:
    """Sets the held Next Action or the released why-line of ``status-01b`` rows."""

    name = "awaiting_blocker"
    order = 320

    def contribute(self, facts: RowFacts, ctx: AssessContext, draft: RowDraft) -> None:
        """Write the waiting text while blocked; one why-line once released."""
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
        own_repo = facts.key[0]
        if has_open_blocker(issue):
            draft.next_action = _waiting(
                ctx.links.open_blockers.get(facts.key, ()),
                issue.get("blocked_by_open") or 0,
                own_repo,
            )
            return
        if issue.get("blocked_by_open") != 0 or ignore_reasons(
            issue["labels"], False, ctx.labels.ignore_labels
        ):
            return
        if draft.assignment == "me":
            draft.why.append(_released(issue, ctx, own_repo))
        elif draft.assignment == "none":
            draft.why.append("assign to re-analyse")
