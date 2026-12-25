"""``kept_merged`` contributor: kept merged rows need nothing and sort last.

A kept row is a closed issue that stays visible because it was merged during
this hub run (see ``rows.merged``). A non-context closed row whose one live
session is still open in VS Code gets the same treatment: its Next Action
says to close VS Code (``next_action``), nothing else is wrong. Runs after
every contributor that raises attention on context rows (``status`` 100,
``attention`` 120, ``jenkins_mismatch`` 200) and after ``priority`` (250), so
its reset wins.
"""

from __future__ import annotations

from mcp_coder.workflows.vscodeclaude.types import SessionAction

from ..model import AssessContext, Attention, RowFacts
from ..sources.sessions import SESSIONS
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


def has_active_session(facts: RowFacts) -> bool:
    """Return whether the row has exactly one live, active session of a closed issue.

    Live: not ``.to_be_deleted``. The session's folder exists (not the
    stray-window case), its issue facts are known and say closed: the same
    sessions ``session_action._superseded_action`` marks ``merged`` / ``closed``,
    read from the same ``issue_state``, so a row still reading ``continue in
    VS Code`` is never treated as kept.
    """
    fact = facts.get(SESSIONS)
    parts = fact.value if fact is not None else None
    live = [part for part in (parts or ()) if not part.to_be_deleted]
    if len(live) != 1:
        return False
    a = live[0].assessment
    return (
        a.verdict.active
        and a.git_status != "Missing"
        and a.decision.action != SessionAction.INVESTIGATE_ZOMBIE
        and not a.issue_state.unknown
        and not a.issue_state.is_open
    )


class KeptMergedContributor:
    """Resets attention and ranks kept merged rows last."""

    name = "kept_merged"
    order = 300

    def contribute(self, facts: RowFacts, ctx: AssessContext, draft: RowDraft) -> None:
        """Clear the attention and its reasons and set ``KEPT_RANK`` on kept rows.

        Kept rows: closed context rows, and non-context closed rows with an
        active session (``has_active_session``).
        """
        del ctx
        issue = facts.issue.value
        closed_live = (
            not draft.context
            and issue is not None
            and issue["state"] == "closed"
            and has_active_session(facts)
        )
        if not (is_kept_closed(draft, facts) or closed_live):
            return
        draft.attention = Attention.NONE
        draft.attention_reasons.clear()
        draft.rank = KEPT_RANK
