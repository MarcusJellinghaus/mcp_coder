"""``next_action`` contributor: one next-action text per row; first match wins.

Owns the duplicate-sessions rule (dark red). Runs after the ``status`` and the
hold contributors; context rows get no next action.
"""

from __future__ import annotations

from mcp_coder.workflows.vscodeclaude.types import StatusRow

from ..model import AssessContext, Attention, Fact, RowFacts
from ..sources.sessions import SESSIONS, SESSIONS_SUMMARY, SessionPart
from .base import RowDraft


def _action(  # pylint: disable=too-many-return-statements
    facts: RowFacts,
    ctx: AssessContext,
    draft: RowDraft,
    fact: Fact[tuple[SessionPart, ...]] | None,
    parts: list[SessionPart],
    row: StatusRow | None,
) -> str:
    """Return the first matching next-action text."""
    if fact is not None and fact.error is not None:
        return f"sessions error: {fact.error}"
    if len(parts) >= 2:
        draft.raise_attention(Attention.DARK_RED, "2+ sessions for this issue")
        return "duplicate sessions"
    summary = ctx.global_facts.get(SESSIONS_SUMMARY)
    sessions_unknown = summary is None or summary.error is not None
    if row is not None and row.folder is None and sessions_unknown:
        return "sessions unknown"
    if row is not None:
        return row.action
    if draft.held:
        reason = draft.hold_reasons[0].text if draft.hold_reasons else "held"
        return f"held: {reason}"
    if draft.status is None and draft.status_labels:
        return "check status labels"
    if draft.category == "bot_pickup":
        return "bot: waiting"
    if draft.category == "bot_busy":
        return "bot: running"
    issue = facts.issue.value
    assignees = issue["assignees"] if issue is not None else []
    if assignees:
        return "assigned to " + ", ".join(f"@{login}" for login in assignees)
    return "unassigned"


class NextActionContributor:
    """Sets ``next_action`` and the why-lines (assessments, Folder / Git / VS Code)."""

    name = "next_action"
    order = 300

    def contribute(self, facts: RowFacts, ctx: AssessContext, draft: RowDraft) -> None:
        """Set the next action and append the why-lines; skip context rows."""
        if draft.context:
            return
        fact = facts.get(SESSIONS)
        parts = (
            [part for part in (fact.value or ()) if not part.to_be_deleted]
            if fact is not None
            else []
        )
        row = ctx.status_rows.get(facts.key)
        draft.next_action = _action(facts, ctx, draft, fact, parts, row)
        for part in parts:
            draft.why.extend(part.assessment.to_explain().splitlines())
        if row is not None and row.folder:
            draft.why.extend(
                [f"Folder: {row.folder}", f"Git: {row.git}", f"VS Code: {row.vscode}"]
            )
