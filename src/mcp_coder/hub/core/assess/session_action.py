"""Next Action texts of a row with exactly one live session (``session_action``).

Called by the ``next_action`` contributor once the sessions are known and the
row has a single live session:

- an active session of a closed, merged or moved-on issue → ``merged — close
  VS Code`` / ``closed — …`` / ``status moved on — …`` plus what happens to
  the folder; moved on to a failure status → ``new problem — …``
  (``/check_branch_status``)
- a closed session of a moved-on issue the cycle cannot replace → ``old
  session blocks a new one — …`` (VS Code holds the folder) / ``session
  skipped: …``
- a closed session whose folder is gone, with Launch interactive on, follows
  the launch preview and the free slots: ``link a branch`` (yellow),
  ``queued: no free session slot``, ``new session starts shortly``, else
  ``nothing to do — removed shortly``
"""

from __future__ import annotations

import math
from dataclasses import replace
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
    IssueState,
    SessionAction,
    SessionAssessment,
)

from ..cycles.interactive_launch import InteractiveLaunchCycle
from ..memory import RowMemory
from ..model import AssessContext, Attention, IssueKey, RowFacts
from ..sources.issue_cache import LAUNCH_PREVIEW, LaunchPreview
from ..sources.sessions import SessionPart
from .base import RowDraft
from .interactive_session import NO_LAUNCH_REFUSAL, SessionCell
from .turn import TURN_BOT_WAIT, TURN_DONE, TURN_HOLD, TURN_ME, Next, hold_text

MERGED_ID = "merged"
"""``internal_id`` of the ``status-99`` label."""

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

SUPERSEDED_OFF_WHY = (
    "Launch interactive is off — remove the folder by right-click after closing VS Code"
)
"""Why-line of an out-of-date active session whose folder the hub will not remove."""

CANT_CHECK_WHY = "can't check for an open window — no automatic delete or restart"
"""Why-line of a closed session while Launch interactive is on but held."""

CANT_CHECK_SUPERSEDED_WHY = (
    "can't check for an open window — remove the folder by right-click "
    "after closing VS Code"
)
"""Why-line of an out-of-date active session while Launch interactive is on but held."""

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
    Launch interactive on, windows checkable, folder clean or empty, no open
    native blocker and no missing linked branch (``LAUNCH_PREVIEW``; a missing fact counts as not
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
        and not a.signals.windows_uncheckable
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
    (dirty), removed (Launch interactive on, windows checkable and clean or
    empty), else nothing plus ``SUPERSEDED_OFF_WHY`` when Launch interactive is
    off, or ``CANT_CHECK_SUPERSEDED_WHY`` when it is on but held. An open issue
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
    held = a.signals.windows_uncheckable
    if a.git_status == "Dirty":
        tail = "; folder kept (local work)"
    elif on and not held and (a.git_status == "Clean" or a.signals.directory_empty):
        tail = "; folder is then removed"
    else:
        tail = ""
        if not on:
            draft.why.append(SUPERSEDED_OFF_WHY)
        elif held:
            draft.why.append(CANT_CHECK_SUPERSEDED_WHY)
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


def _dirty_action(
    a: SessionAssessment, reopenable: bool, draft: RowDraft
) -> Next | None:
    """Return the text of a closed session whose folder has local work.

    A reopenable one asks for the reopen. An ineligible one with known facts
    asks to deal with the local work and is yellow.

    Returns:
        ``None`` for a folder that is not dirty, and for a dirty one that is
        neither reopenable nor known to be ineligible.
    """
    if a.git_status != "Dirty":
        return None
    if reopenable:
        return "double-click Session to reopen", TURN_ME
    st = a.issue_state
    if st.unknown or st.is_eligible:
        return None
    draft.raise_attention(Attention.YELLOW, "session folder has local work")
    if a.dirty_reason in (None, "uncommitted"):
        return "commit/push or discard changes", TURN_ME
    return "push or drop local commits/stash", TURN_ME


def session_action(  # pylint: disable=too-many-return-statements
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

    Where windows can't be checked the cycle neither deletes nor restarts, so
    the row reads as with Launch interactive off, plus ``CANT_CHECK_WHY`` when
    it is on.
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
    held = a.signals.windows_uncheckable
    auto = on and not held
    if on and held:
        draft.why.append(CANT_CHECK_WHY)
    if st.dependency_blocked and st.is_eligible:
        return hold_text(facts.key, draft.hold_reasons), TURN_HOLD
    if (dirty := _dirty_action(a, reopenable, draft)) is not None:
        return dirty
    # Whether the folder is no longer needed, whoever ends up removing it.
    unheld = replace(a, signals=replace(a.signals, windows_uncheckable=False))
    if would_delete(unheld):
        if auto:
            return _removal_text(a.transition.inactive_seconds), TURN_DONE
        if not reopenable:
            return "remove folder (right-click)", TURN_ME
    if (closed := _closed_stale_action(a, auto, reopenable, draft)) is not None:
        return closed
    if reopenable:
        return (
            ("reopens automatically", TURN_BOT_WAIT)
            if auto
            else ("double-click Session to reopen", TURN_ME)
        )
    if a.decision.action == SessionAction.SKIP:
        draft.raise_attention(Attention.YELLOW, "session skipped")
        return f"session skipped: {a.decision.reason}", TURN_ME
    return f"session: {a.decision.reason}", TURN_ME
