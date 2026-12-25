"""``next_action`` contributor: one next-action text per row; first match wins.

The text step of the row: ordered after ``interactive_session`` (310) and
``awaiting_blocker`` (320), it reads the session cell, the session assessment,
the status label and the assignment. The Session column carries the session
state; Next Action says what to do or what happens next (issue #1661 §2):

- sessions unknown / error → ``retrying — see tooltip`` (yellow)
- 2+ live sessions → ``close the extra sessions`` (dark red)
- one live session → the session texts of ``_session_action``; an active
  session of a closed, merged or moved-on issue → ``merged — close VS Code``
  / ``closed — …`` / ``status moved on — …`` plus what happens to the folder;
  moved on to a failure status → ``new problem — …`` (``/check_branch_status``);
  a closed session of a moved-on issue the cycle cannot replace → ``old session
  blocks a new one — …`` (VS Code holds the folder) / ``session skipped: …``;
  a closed session whose folder is gone, with Launch interactive on, follows
  the launch preview and the free slots: ``link a branch`` (yellow),
  ``queued: no free session slot``, ``new session starts shortly``, else
  ``nothing to do — removed shortly``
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

import math
from collections.abc import Sequence
from typing import Literal

from mcp_coder.config.label_config import LabelCatalogue, status_labels
from mcp_coder.mcp_workspace_github import IssueData
from mcp_coder.workflows.vscodeclaude.assessment_layers import (
    INACTIVE_CONFIRM_SECONDS,
    NO_WINDOW_REASON,
    decision_after_wait,
    would_delete,
)
from mcp_coder.workflows.vscodeclaude.types import (
    ISSUE_YOUR_TURN_ID,
    IssueState,
    SessionAction,
    SessionAssessment,
    StatusRow,
)

from ..cycles.base import cycle_repos
from ..cycles.interactive_launch import InteractiveLaunchCycle
from ..memory import RowMemory
from ..model import (
    AssessContext,
    Attention,
    CellKey,
    Fact,
    HoldReason,
    IssueKey,
    RowFacts,
)
from ..sources.issue_cache import LAUNCH_PREVIEW, LaunchPreview
from ..sources.pr_health import PR
from ..sources.sessions import SESSIONS, SESSIONS_SUMMARY, SessionPart
from .awaiting_blocker import AWAITING_BLOCKER_ID
from .base import RowDraft
from .hold import BlockerHold, LabelHold, blocker_refs, only_blocker_holds
from .interactive_session import NO_LAUNCH_REFUSAL, SESSION_CELL, SessionCell
from .jenkins_mismatch import LAUNCH_BOT_OFF
from .pr_cell import PR_CELL, PrCell
from .status import IGNORED_STATUS, NO_STATUS_REASON

TURN_CELL: CellKey[str] = CellKey("turn")
"""The row's Turn glyph; absent when no turn applies."""

TURN_ME = "👤"
"""Your turn (assigned to you, or to nobody)."""

TURN_OTHERS = "👥"
"""Someone else's turn."""

TURN_BOT_WAIT = "⏳"
"""Waiting for the bot."""

TURN_BOT = "🤖"
"""Bot working."""

TURN_HOLD = "⏸"
"""On hold."""

TURN_DONE = "✓"
"""Nothing to do."""

Next = tuple[str, str]
"""``(next action text, turn glyph)``; ``""`` = no turn."""

MERGED_ID = "merged"
"""``internal_id`` of the ``status-99`` label."""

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

GONE_OFF = "nothing to do — removed when Launch interactive is on"
"""Next action of a closed session whose folder is gone, Launch interactive off."""

GONE_RESTART = "new session starts shortly"
"""Next action of a folder-gone session (Launch interactive on) of an eligible,
unblocked issue with known facts that the launch preview lists as eligible,
while a session slot is free."""

GONE_REMOVED = "nothing to do — removed shortly"
"""Next action of a folder-gone session that no new session replaces: the issue
is ineligible, blocked or unknown, or the launch preview (or its absence) does
not list it."""

LINK_BRANCH = "link a branch"
"""Next action of an issue that needs a linked branch before a session starts."""

LINKED_BRANCH_MISSING = "linked branch missing"
"""Yellow attention reason that comes with ``LINK_BRANCH``."""

QUEUED_NO_SLOT = "queued: no free session slot"
"""Next action of a launchable issue while all session slots are taken."""

WAITS_FOR_BOT_WHY = "waits for the Launch bot"

NO_ACTION = "—"
"""Next action of an ignore_status parent with open sub-issues."""

CLOSE_EPIC = "close the epic"
"""Next action of an ignore_status parent whose sub-issues are all closed."""

NO_STATUS_ACTION = "no status label — add status-01"
"""Next action of an open issue without any status label."""

SUPERSEDED_OFF_WHY = (
    "Launch interactive is off — remove the folder by right-click after closing VS Code"
)
"""Why-line of an out-of-date active session whose folder the hub will not remove."""

NEW_PROBLEM_CLOSE = (
    "new problem — close VS Code for a new session, "
    "or type /check_branch_status {n} in this one"
)
"""Next action of an open session whose issue moved on to a failure status that a
new session would be started for (``{n}`` = issue number)."""

NEW_PROBLEM_TYPE = "new problem — type /check_branch_status {n} in the session"
"""Next action of an open session whose issue moved on to a failure status that no
new session would replace (``{n}`` = issue number)."""

OLD_SESSION_BLOCKS = "old session blocks a new one — close all VS Code windows"
"""Next action of a closed session of a moved-on issue that VS Code still holds."""

OLD_SESSION_BLOCKS_REASON = "old session blocks a new one"
"""Attention reason (yellow) of ``OLD_SESSION_BLOCKS``."""

_SHOWN_BLOCKERS = 3
"""Blockers named in the hold text; the rest are counted as ``+K``."""


def _hold_text(key: IssueKey, reasons: Sequence[HoldReason]) -> str:
    """Return ``on hold: blocked by #N[, #M]``, ``on hold: label <name>`` or the reason.

    At most ``_SHOWN_BLOCKERS`` refs are named; ``+K`` counts the other open
    blockers, known refs and a ``+K more`` remainder alike.
    """
    refs = blocker_refs(key, reasons)
    if refs:
        more = sum(r.more for r in reasons if isinstance(r, BlockerHold))
        extra = max(len(refs) - _SHOWN_BLOCKERS, 0) + more
        text = "on hold: blocked by " + ", ".join(refs[:_SHOWN_BLOCKERS])
        return text + (f" +{extra}" if extra > 0 else "")
    first = reasons[0] if reasons else None
    if isinstance(first, LabelHold):
        return f"on hold: label {first.text}"
    if first is not None:
        return f"on hold: {first.text}"
    return "on hold"


def _your_turn(step: str | None) -> str:
    """Return ``your turn: <step>``, or ``your turn`` without a step."""
    return f"your turn: {step}" if step else "your turn"


def is_merged_issue(
    issue: IssueData, memory: RowMemory | None, catalogue: LabelCatalogue
) -> bool:
    """Return whether the issue counts as merged; its state is not checked.

    Merged: a PR number is remembered for it, or its single status label is
    the catalogue's ``merged`` status. The status label of an issue with an
    ``ignore_status`` label is not counted.
    """
    if memory is not None and memory.last_pr_number is not None:
        return True
    if catalogue.ignore_status_label(issue["labels"]) is not None:
        return False
    labels = status_labels(issue["labels"])
    info = catalogue.status(labels[0]) if len(labels) == 1 else None
    return info is not None and info.internal_id == MERGED_ID


def _new_problem_action(
    part: SessionPart,
    cell: SessionCell | None,
    draft: RowDraft,
    facts: RowFacts,
    ctx: AssessContext,
) -> Next:
    """Return the text of an open session whose issue moved on to a failure status.

    ``NEW_PROBLEM_CLOSE`` only when closing VS Code lets the hub start a new
    session: stale (the status needs a session and the issue is assigned),
    Launch interactive on, folder clean or empty, no open native blocker and
    no missing linked branch (``LAUNCH_PREVIEW``; a missing fact counts as not
    missing). Else ``NEW_PROBLEM_TYPE``. Both are 👤 and add a why line equal
    to the text; the failure status already colours the row.
    """
    a = part.assessment
    st = a.issue_state
    on = cell is not None and cell.launch_interactive
    branch_missing = _preview_kind(ctx, facts.key) == "needs_branch"
    new_session = (
        st.is_stale
        and on
        and (a.git_status == "Clean" or a.signals.directory_empty)
        and not st.dependency_blocked
        and not branch_missing
    )
    template = NEW_PROBLEM_CLOSE if new_session else NEW_PROBLEM_TYPE
    text = template.format(n=facts.key[1])
    draft.why.append(text)
    return text, TURN_ME


def _superseded_action(
    part: SessionPart,
    cell: SessionCell | None,
    draft: RowDraft,
    facts: RowFacts,
    ctx: AssessContext,
) -> Next | None:
    """Return the text of an active session whose issue closed, merged or moved on.

    The tail says what happens to the folder once VS Code is closed: kept
    (dirty), removed (Launch interactive on and clean or empty), else nothing
    plus ``SUPERSEDED_OFF_WHY`` when Launch interactive is off. An open issue
    that moved on to a failure status reads ``_new_problem_action`` instead.

    Returns:
        ``None`` when the issue facts are unknown or the session is up to date.
    """
    a = part.assessment
    st = a.issue_state
    issue = facts.issue.value
    if st.unknown:
        return None
    if not st.is_open:
        merged = issue is not None and is_merged_issue(
            issue, ctx.memory.get(facts.key), ctx.labels
        )
        what = "merged" if merged else "closed"
    elif st.is_stale or st.is_ineligible:
        if draft.status is not None and draft.status.failure:
            return _new_problem_action(part, cell, draft, facts, ctx)
        what = "status moved on"
    else:
        return None
    on = cell is not None and cell.launch_interactive
    if a.git_status == "Dirty":
        tail = "; folder kept (local work)"
    elif on and (a.git_status == "Clean" or a.signals.directory_empty):
        tail = "; folder is then removed"
    else:
        tail = ""
        if not on:
            draft.why.append(SUPERSEDED_OFF_WHY)
    return f"{what} — close VS Code{tail}", TURN_ME


def _active_session_action(
    part: SessionPart,
    cell: SessionCell | None,
    draft: RowDraft,
    facts: RowFacts,
    ctx: AssessContext,
) -> Next:
    """Return the text of the sole live, active session.

    The out-of-date text when the issue closed, merged or moved on, else
    ``continue in VS Code`` (👤).
    """
    superseded = _superseded_action(part, cell, draft, facts, ctx)
    return superseded if superseded is not None else ("continue in VS Code", TURN_ME)


def _preview_kind(
    ctx: AssessContext, key: IssueKey
) -> Literal["needs_branch", "eligible"] | None:
    """Return where the launch preview lists the issue.

    The repo full name is compared ignoring case.

    Returns:
        ``"needs_branch"`` or ``"eligible"``; ``None`` when the issue is not
        listed or there is no ``LaunchPreview``.
    """
    fact = ctx.global_facts.get(LAUNCH_PREVIEW)
    preview = fact.value if fact is not None else None
    if not isinstance(preview, LaunchPreview):
        return None
    wanted = (key[0].casefold(), key[1])
    if any(
        (repo.casefold(), number) == wanted for repo, number in preview.needs_branch
    ):
        return "needs_branch"
    if any(
        (repo.casefold(), issue["number"]) == wanted for repo, issue in preview.eligible
    ):
        return "eligible"
    return None


def _folder_gone_action(
    st: IssueState,
    cell: SessionCell | None,
    key: IssueKey,
    ctx: AssessContext,
    draft: RowDraft,
) -> Next:
    """Return the text of a closed session whose folder no longer exists.

    The cycle removes the entry. With Launch interactive on, a new session is
    promised only for an eligible, unblocked issue with known facts that the
    launch preview lists as eligible while a session slot is free; one the
    preview lists as needing a branch reads ``LINK_BRANCH`` (yellow). Without
    a preview no launch is promised. Only ``LINK_BRANCH`` raises attention
    here; label problems keep the attention the status contributor raised.

    Returns:
        ``GONE_OFF`` (✓) while Launch interactive is off, else ``LINK_BRANCH``
        (👤), ``QUEUED_NO_SLOT`` (⏳), ``GONE_RESTART`` (⏳) or
        ``GONE_REMOVED`` (✓).
    """
    if cell is None or not cell.launch_interactive:
        return GONE_OFF, TURN_DONE
    if not st.is_eligible or st.dependency_blocked or st.unknown:
        return GONE_REMOVED, TURN_DONE
    kind = _preview_kind(ctx, key)
    if kind == "needs_branch":
        draft.raise_attention(Attention.YELLOW, LINKED_BRANCH_MISSING)
        return LINK_BRANCH, TURN_ME
    if kind is None:
        return GONE_REMOVED, TURN_DONE
    cap = cell.capacity
    if cap is not None and cap.current >= cap.max_sessions:
        return QUEUED_NO_SLOT, TURN_BOT_WAIT
    return GONE_RESTART, TURN_BOT_WAIT


def _removal_text(seconds: float | None) -> str:
    """Return when the Launch interactive cycle removes a closed, clean folder.

    The cycle deletes once the session has been inactive for
    ``INACTIVE_CONFIRM_SECONDS``, on its next run, so the estimate adds one
    cycle interval to the remaining wait.

    Returns:
        ``folder removed after 5 min closed`` without an inactive stamp,
        ``folder removed on the next run`` once the wait is over, else
        ``folder removed within ~N min``.
    """
    if seconds is None:
        return "folder removed after 5 min closed"
    if seconds >= INACTIVE_CONFIRM_SECONDS:
        return "folder removed on the next run"
    cycle = InteractiveLaunchCycle.interval.total_seconds()
    minutes = math.ceil((INACTIVE_CONFIRM_SECONDS - seconds + cycle) / 60)
    return f"folder removed within ~{minutes} min"


def _closed_stale_action(
    a: SessionAssessment, on: bool, reopenable: bool, draft: RowDraft
) -> Next | None:
    """Return the text of a closed stale session the cycle will not reopen.

    Applies to a closed, reopenable session of an open issue whose status
    moved on, Launch interactive on; ``None`` otherwise. The cycle replaces
    such a session only by deleting its folder: VS Code still holding the
    folder (``NO_WINDOW``) reads ``OLD_SESSION_BLOCKS``; an unverified git
    status (``Error`` / ``No Git``) reads ``session skipped``. Both are 👤 and
    yellow.
    """
    st = a.issue_state
    if not (on and reopenable and st.is_open and st.is_stale and not st.unknown):
        return None
    if decision_after_wait(a).reason == NO_WINDOW_REASON:
        draft.raise_attention(Attention.YELLOW, OLD_SESSION_BLOCKS_REASON)
        draft.why.append(OLD_SESSION_BLOCKS)
        return OLD_SESSION_BLOCKS, TURN_ME
    if a.git_status in ("Error", "No Git"):
        draft.raise_attention(Attention.YELLOW, "session skipped")
        return f"session skipped: {a.decision.reason}", TURN_ME
    return None


def _session_action(  # pylint: disable=too-many-return-statements
    part: SessionPart,
    cell: SessionCell | None,
    draft: RowDraft,
    facts: RowFacts,
    ctx: AssessContext,
) -> Next:
    """Return the text and turn of a row with exactly one live session.

    A stale clean closed session is both reopenable and no longer needed:
    with Launch interactive on, ``folder removed …`` (``_removal_text``) wins
    (the cycle deletes it); off, it reads ``double-click Session to reopen``.
    """
    a = part.assessment
    st = a.issue_state
    on = cell is not None and cell.launch_interactive
    reopenable = cell is not None and cell.refusal in (None, NO_LAUNCH_REFUSAL)
    if a.decision.action == SessionAction.INVESTIGATE_ZOMBIE:
        draft.raise_attention(Attention.RED, "stray VS Code window")
        return "close the stray VS Code window", TURN_ME
    if a.verdict.active:
        return _active_session_action(part, cell, draft, facts, ctx)
    if a.git_status == "Missing":
        return _folder_gone_action(st, cell, facts.key, ctx, draft)
    if st.dependency_blocked and st.is_eligible:
        return _hold_text(facts.key, draft.hold_reasons), TURN_HOLD
    if a.git_status == "Dirty":
        if reopenable:
            return "double-click Session to reopen", TURN_ME
        if not st.unknown and not st.is_eligible:
            draft.raise_attention(Attention.YELLOW, "session folder has local work")
            if a.dirty_reason in (None, "uncommitted"):
                return "commit/push or discard changes", TURN_ME
            return "push or drop local commits/stash", TURN_ME
    if would_delete(a):
        if on:
            return _removal_text(a.transition.inactive_seconds), TURN_DONE
        if not reopenable:
            return "remove folder (right-click)", TURN_ME
    if (closed := _closed_stale_action(a, on, reopenable, draft)) is not None:
        return closed
    if reopenable:
        return (
            ("reopens automatically", TURN_BOT_WAIT)
            if on
            else ("double-click Session to reopen", TURN_ME)
        )
    if a.decision.action == SessionAction.SKIP:
        draft.raise_attention(Attention.YELLOW, "session skipped")
        return f"session skipped: {a.decision.reason}", TURN_ME
    return f"session: {a.decision.reason}", TURN_ME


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
        return _session_action(parts[0], cell, draft, facts, ctx)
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
        return _hold_text(facts.key, draft.hold_reasons), TURN_HOLD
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
