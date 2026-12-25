"""``next_action`` contributor: one next-action text per row; first match wins.

The text step of the row: ordered after ``interactive_session`` (310) and
``awaiting_blocker`` (320), it reads the session cell, the session assessment,
the status label and the assignment. The Session column carries the session
state; Next Action says what to do or what happens next (issue #1661 §2):

- sessions unknown / error → ``retrying — see tooltip`` (yellow)
- 2+ live sessions → ``close the extra sessions`` (dark red)
- one live session → the session texts of ``session_action`` (module
  ``session_action``)
- unknown or 2+ status labels → ``fix status labels``; no status label →
  ``no status label — add status-01``
- ``status-11q`` not held or held only by blockers → ``your turn: answer or
  approve`` (assigned to me or nobody) / ``waiting for @x``
- held → ``on hold: blocked by #N`` / ``on hold: label <name>``
- ``ignore_status`` parent → ``—`` / ``close the epic`` (yellow, all
  sub-issues closed)
- ``status-10`` → from ``PrCell.escalation_target``: ``bot will resolve merge
  conflict`` / ``bot will fix failing CI`` (Launch bot on), ``resolve merge
  conflict — Launch bot is off`` / ``fix failing CI — Launch bot is off``,
  ``review follow-up needed``; else ``behind base — update branch`` (red),
  ``ready to merge`` or ``waiting for merge``
- ``status-99f`` → ``ready to merge`` when the PR is merge-ready
- ``status-99`` → ``merged``; bot statuses → ``bot: <step> running`` /
  ``bot: queued``; a status that needs no session → ``waiting for merge``
- launch rows → ``link a branch``, ``your turn: review only (untrusted body)``,
  ``your turn: <step> — session starts``, ``queued: no free session slot``,
  ``your turn: <step>``
- assignment → ``assign to a human``, ``your turn: <step>``, ``waiting for @x``

Each text comes with a turn glyph (``TURN_CELL``) saying who acts next.
Context rows get no next action; a held context row still gets ``TURN_HOLD``.
"""

from __future__ import annotations

from mcp_coder.workflows.vscodeclaude.types import ISSUE_YOUR_TURN_ID, StatusRow

from ..cycles.base import cycle_repos
from ..model import AssessContext, Attention, Fact, RowFacts
from ..sources.pr_health import PR
from ..sources.sessions import SESSIONS, SESSIONS_SUMMARY, SessionPart
from .awaiting_blocker import AWAITING_BLOCKER_ID
from .base import RowDraft
from .hold import BlockerHold, only_blocker_holds
from .interactive_session import SESSION_CELL, SessionCell
from .jenkins_mismatch import LAUNCH_BOT_OFF
from .pr_cell import PR_CELL, PrCell
from .session_action import (
    LINK_BRANCH,
    LINKED_BRANCH_MISSING,
    MERGED_ID,
    QUEUED_NO_SLOT,
    session_action,
)
from .status import IGNORED_STATUS, NO_STATUS_REASON
from .turn import (
    TURN_BOT,
    TURN_BOT_WAIT,
    TURN_CELL,
    TURN_DONE,
    TURN_HOLD,
    TURN_ME,
    TURN_OTHERS,
    Next,
    hold_text,
)

PR_CREATED_ID = "pr_created"
"""``internal_id`` of the ``status-10`` label."""

MERGE_FAILED_ID = "merge_failed"
"""``internal_id`` of the ``status-99f`` label."""

READY_TO_MERGE = "ready to merge"
"""Next action of a row whose PR is merge-ready (status-10 and status-99f)."""

MERGE_FAILED_READY_WHY = "last merge failed; the PR is merge-ready now"
"""Why-line of a ``status-99f`` row whose PR is merge-ready."""

ANSWER_OR_APPROVE = "your turn: answer or approve"
"""Next action of a ``status-11q`` row assigned to me or nobody."""

REVIEW_FOLLOW_UP = "review follow-up needed"
"""Next action of a ``status-10`` row the coordinator escalates to review comments."""

BOT_OFF_SUFFIX = " — Launch bot is off"

PR_NOT_CHECKED_WHY = "PR not checked yet"
"""Why-line of a ``status-10`` row ``pr_health`` has not assessed."""

_BOT_FIX = {
    "merge_conflict": "resolve merge conflict",
    "failing_ci": "fix failing CI",
}
"""What the bot does for an escalation target it handles, by internal label id."""

REANALYSIS_WHY = "re-analysis once it closes"
"""Why-line of a ``status-01b`` row held by an open blocker."""

WAITS_FOR_BOT_WHY = "waits for the Launch bot"

NO_ACTION = "—"
"""Next action of an ignore_status parent with open sub-issues."""

CLOSE_EPIC = "close the epic"
"""Next action of an ignore_status parent whose sub-issues are all closed."""

NO_STATUS_ACTION = "no status label — add status-01"
"""Next action of an open issue without any status label."""


def _your_turn(step: str | None) -> str:
    """Return ``your turn: <step>``, or ``your turn`` without a step."""
    return f"your turn: {step}" if step else "your turn"


def _bot_queued_why(facts: RowFacts, ctx: AssessContext, draft: RowDraft) -> None:
    """Append what a ``bot_pickup`` row waits for; ``LAUNCH_BOT_OFF`` only once."""
    if facts.repo.name not in cycle_repos("bot", ctx.repos, ctx.settings, ctx.options):
        if LAUNCH_BOT_OFF not in draft.why:
            draft.why.append(LAUNCH_BOT_OFF)
    else:
        draft.why.append(WAITS_FOR_BOT_WHY)


def _label_name(ctx: AssessContext, internal_id: str) -> str:
    """Return the name of the status label with ``internal_id``; the id if none."""
    for info in ctx.labels.statuses.values():
        if info.internal_id == internal_id:
            return info.name
    return internal_id


def _waiting_why(cell: PrCell | None, checked: bool) -> str:
    """Return why a ``status-10`` row with nothing to escalate is not merge-ready.

    ``checked``: ``pr_health`` has assessed the row (a ``PR`` fact with a
    value). Without it no PR state is known, so the row does not claim there
    is no PR (not assessed yet, or a parent issue the source never assesses).
    """
    if cell is None or cell.number is None:
        return "no open PR" if checked else PR_NOT_CHECKED_WHY
    if any(flag.text == "CI running" for flag in cell.flags):
        return "CI running"
    if cell.mergeable_state == "unknown":
        return "GitHub is still computing mergeability"
    if cell.draft:
        return "PR is a draft"
    return f"PR not merge-ready (mergeable state: {cell.mergeable_state or 'unknown'})"


def _pr_created_action(
    cell: PrCell | None, checked: bool, ctx: AssessContext, draft: RowDraft
) -> Next:
    """Return the text and turn of a ``status-10`` row from the escalation target.

    Merge conflict and failing CI are bot work: ``bot will …`` while Launch bot
    runs for the repo, else the fix itself plus ``BOT_OFF_SUFFIX``. ``checked``
    as for ``_waiting_why``.
    """
    target = cell.escalation_target if cell is not None else None
    if cell is not None and target is not None and target in _BOT_FIX:
        fix = _BOT_FIX[target]
        if cell.bot_on:
            return f"bot will {fix}", TURN_BOT_WAIT
        draft.why.append(
            f"{LAUNCH_BOT_OFF} — the scheduled job may escalate to "
            f"{_label_name(ctx, target)}"
        )
        return fix + BOT_OFF_SUFFIX, TURN_ME
    if target:
        return REVIEW_FOLLOW_UP, TURN_ME
    if (
        cell is not None
        and cell.number is not None
        and cell.mergeable_state == "behind"
    ):
        draft.raise_attention(Attention.RED, f"PR #{cell.number}: behind base")
        return "behind base — update branch", TURN_ME
    if cell is not None and cell.merge_ready:
        return READY_TO_MERGE, TURN_ME
    draft.why.append(_waiting_why(cell, checked))
    return "waiting for merge", TURN_DONE


def _merge_failed_action(cell: PrCell | None, draft: RowDraft) -> Next | None:
    """Return ``READY_TO_MERGE`` for a status-99f row whose PR is merge-ready.

    Returns:
        ``None`` when the PR is not merge-ready, so ``_action`` falls through.
    """
    if cell is None or not cell.merge_ready:
        return None
    draft.why.append(MERGE_FAILED_READY_WHY)
    return READY_TO_MERGE, TURN_ME


def _waiting_for(facts: RowFacts) -> str:
    """Return ``waiting for @a, @b`` from the issue's assignees."""
    issue = facts.issue.value
    assignees = issue["assignees"] if issue is not None else []
    return "waiting for " + ", ".join(f"@{login}" for login in assignees)


def _issue_your_turn_action(facts: RowFacts, draft: RowDraft) -> Next | None:
    """Return the text and turn of a ``status-11q`` row held by blockers or not at all.

    ``status-11q`` starts no session: the answer is given on GitHub, and open
    blockers do not stop it (approval then promotes to ``status-01b``).

    Returns:
        ``None`` for any other status or hold, so ``_action`` falls through.
    """
    status = draft.status
    if status is None or status.internal_id != ISSUE_YOUR_TURN_ID:
        return None
    if not only_blocker_holds(draft.hold_reasons):
        return None
    if draft.assignment == "other":
        return _waiting_for(facts), TURN_OTHERS
    return ANSWER_OR_APPROVE, TURN_ME


def _label_problem(draft: RowDraft) -> Next | None:
    """Return ``fix status labels`` or ``NO_STATUS_ACTION`` (both 👤); else None."""
    if draft.status is None and draft.status_labels:
        return "fix status labels", TURN_ME
    if NO_STATUS_REASON in draft.attention_reasons:
        return NO_STATUS_ACTION, TURN_ME
    return None


def _launch_action(
    kind: str, step: str | None, cell: SessionCell | None, draft: RowDraft
) -> Next | None:
    """Return the text and turn of a launch row kind; ``None`` for any other kind."""
    if kind == "needs_branch":
        draft.raise_attention(Attention.YELLOW, LINKED_BRANCH_MISSING)
        return LINK_BRANCH, TURN_ME
    if kind == "create_untrusted":
        draft.raise_attention(Attention.YELLOW, "untrusted issue body")
        return "your turn: review only (untrusted body)", TURN_ME
    if kind == "create":
        if cell is None or not cell.launch_interactive:
            return _your_turn(step), TURN_ME
        if cell.queued:
            return QUEUED_NO_SLOT, TURN_BOT_WAIT
        return f"{_your_turn(step)} — session starts", TURN_ME
    return None


def _action(  # pylint: disable=too-many-arguments,too-many-positional-arguments,too-many-return-statements  # noqa: C901  # complexity baseline, #1893
    facts: RowFacts,
    ctx: AssessContext,
    draft: RowDraft,
    fact: Fact[tuple[SessionPart, ...]] | None,
    parts: list[SessionPart],
    row: StatusRow | None,
    cell: SessionCell | None,
) -> Next:
    """Return the first matching next-action text and turn; raise its attention."""
    summary = ctx.global_facts.get(SESSIONS_SUMMARY)
    sessions_unknown = summary is None or summary.error is not None
    fact_error = fact.error if fact is not None else None
    if fact_error is not None or (
        row is not None and row.folder is None and sessions_unknown
    ):
        draft.raise_attention(Attention.YELLOW, "sessions unknown")
        draft.why.append(
            f"sessions error: {fact_error}"
            if fact_error is not None
            else "sessions unknown"
        )
        return "retrying — see tooltip", ""
    if len(parts) >= 2:
        draft.raise_attention(Attention.DARK_RED, "2+ sessions for this issue")
        return "close the extra sessions", TURN_ME
    if len(parts) == 1:
        return session_action(parts[0], cell, draft, facts, ctx)
    if (problem := _label_problem(draft)) is not None:
        return problem
    if (your_turn := _issue_your_turn_action(facts, draft)) is not None:
        return your_turn
    status = draft.status
    if draft.held:
        if (
            status is not None
            and status.internal_id == AWAITING_BLOCKER_ID
            and any(isinstance(reason, BlockerHold) for reason in draft.hold_reasons)
        ):
            draft.why.append(REANALYSIS_WHY)
        return hold_text(facts.key, draft.hold_reasons), TURN_HOLD
    # Not held → a parent: an epic label holds an issue without sub-issues.
    if draft.cells.get(IGNORED_STATUS.name) is not None:
        progress = ctx.links.progress.get(facts.key)
        if progress is not None and progress[0] == progress[1]:
            draft.raise_attention(Attention.YELLOW, "all sub-issues closed")
            return CLOSE_EPIC, TURN_ME
        return NO_ACTION, TURN_DONE
    if status is not None and status.internal_id == PR_CREATED_ID:
        found = draft.cells.get(PR_CELL.name)
        pr_fact = facts.get(PR)
        return _pr_created_action(
            found if isinstance(found, PrCell) else None,
            pr_fact is not None and pr_fact.value is not None,
            ctx,
            draft,
        )
    if status is not None and status.internal_id == MERGE_FAILED_ID:
        found = draft.cells.get(PR_CELL.name)
        found_next = _merge_failed_action(
            found if isinstance(found, PrCell) else None, draft
        )
        if found_next is not None:
            return found_next
    step = status.step if status is not None else None
    if status is not None and status.internal_id == MERGED_ID:
        return "merged", TURN_DONE
    if draft.category == "bot_busy":
        return (f"bot: {step} running" if step else "bot: running"), TURN_BOT
    if draft.category == "bot_pickup":
        _bot_queued_why(facts, ctx, draft)
        return "bot: queued", TURN_BOT_WAIT
    if status is not None and not status.session_eligible:
        return "waiting for merge", TURN_DONE
    if row is not None:
        launch_next = _launch_action(str(row.kind), step, cell, draft)
        if launch_next is not None:
            return launch_next
    if draft.assignment == "none":
        return "assign to a human", TURN_ME
    if draft.assignment == "me":
        return _your_turn(step), TURN_ME
    return _waiting_for(facts), TURN_OTHERS


class NextActionContributor:
    """Sets ``next_action``, its attention and the assessment why-lines.

    Folder / Git / VS Code live in the Session column tooltip, not here.
    """

    name = "next_action"
    order = 330

    def contribute(self, facts: RowFacts, ctx: AssessContext, draft: RowDraft) -> None:
        """Set the next action, its turn and the why-lines.

        Context rows get no next action; a held one still gets the hold turn.
        """
        if draft.context:
            if draft.held:
                draft.set_cell(TURN_CELL, TURN_HOLD)
            return
        fact = facts.get(SESSIONS)
        parts = (
            [part for part in (fact.value or ()) if not part.to_be_deleted]
            if fact is not None
            else []
        )
        row = ctx.status_rows.get(facts.key)
        found = draft.cells.get(SESSION_CELL.name)
        cell = found if isinstance(found, SessionCell) else None
        text, turn = _action(facts, ctx, draft, fact, parts, row, cell)
        draft.next_action = text
        if turn:
            draft.set_cell(TURN_CELL, turn)
        for part in parts:
            draft.why.extend(part.assessment.to_explain().splitlines())
