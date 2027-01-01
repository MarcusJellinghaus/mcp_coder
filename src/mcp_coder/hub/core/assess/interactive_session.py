"""``interactive_session`` contributor: the session cell the session row actions read.

Precomputes the Show / Open session mode and whether the folder may be force-deleted,
so the actions' ``applies`` / ``confirm`` are cell reads, plus the Session
column's text, Folder / Git / VS Code tooltip lines, ``Decision:`` line and
reopen refusal. Adds the
"launches shortly" (or "queued: …" when the free slots do not cover every
eligible issue or none is free) and "skipped: <reason>" why-lines while Launch
interactive is on for the row's repo. Runs for context rows too; never changes
the next action or the attention.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from mcp_coder.workflows.vscodeclaude.assessment_layers import (
    decision_after_wait,
    only_remembered_window,
)
from mcp_coder.workflows.vscodeclaude.session_reopen import reopen_refusal
from mcp_coder.workflows.vscodeclaude.status import DIRTY_REASON_TEXT
from mcp_coder.workflows.vscodeclaude.types import (
    DirtyReason,
    IssueState,
    SessionAction,
    SessionAssessment,
    StatusRow,
)

from ..cycles.base import cycle_repos
from ..cycles.interactive_launch import (
    LAUNCH_CAPACITY,
    LAUNCH_OUTCOMES,
    LaunchCapacity,
)
from ..model import AssessContext, CellKey, RepoName, RowFacts
from ..sources.sessions import SESSIONS, SESSIONS_SUMMARY, SessionPart
from .base import RowDraft
from .hold import blocker_refs

OpenMode = Literal["show", "reopen", "launch", "intervention"]

NO_LAUNCH_REFUSAL = "launch disabled (--no-launch)"
"""Refusal of an otherwise reopenable closed session under ``--no-launch``."""

_LAUNCH_KINDS = ("create", "create_untrusted")

LAUNCHES_NEXT_CYCLE = "launches shortly"

SESSION_OPEN = "▶ open"
"""Session cell text of the issue's single live, active session."""

SESSION_UNKNOWN = "?"
"""Session cell text while the issue's sessions are unknown."""

SESSION_FOLDER_GONE = "folder gone"
"""Session cell text of a closed session whose folder no longer exists."""

SESSION_REMOVE_BY_HAND = "remove by hand"
"""Session cell text while a queued folder is never deleted automatically."""

FIVE_MINUTE_RULE = (
    "Closed sessions are removed after 5 min closed, on the next Launch interactive run"
)
"""Session tooltip line under a ``Decision: delete`` line."""

_ACTION_WORDS: dict[SessionAction, str] = {
    SessionAction.DELETE: "delete",
    SessionAction.RESTART: "restart",
    SessionAction.REMOVE_MISSING: "remove record",
    SessionAction.KEEP_ACTIVE: "keep",
    SessionAction.HOLD: "keep",
    SessionAction.SKIP: "keep",
    SessionAction.INVESTIGATE_ZOMBIE: "investigate",
}
"""The ``Decision:`` word of each session action."""


def _delete_reason(state: IssueState) -> str:
    """Return why a session is deleted, e.g. ``issue closed, unassigned``.

    ``status moved on`` stands for an open issue that is stale or ineligible, so
    a closed issue (whose ``status-99`` label also makes it ineligible) reads
    ``issue closed`` only.

    Returns:
        ``issue closed``, ``status moved on``, ``on hold (label: x)`` and
        ``unassigned``, joined by ``, ``; ``ineligible`` when none applies.
    """
    reasons: list[str] = []
    if not state.is_open:
        reasons.append("issue closed")
    elif state.is_stale or state.is_ineligible:
        reasons.append("status moved on")
    if state.is_blocked:
        reasons.append(f"on hold (label: {state.blocked_label})")
    if state.is_unassigned:
        reasons.append("unassigned")
    return ", ".join(reasons) or "ineligible"


def decision_lines(assessment: SessionAssessment) -> tuple[str, ...]:
    """Return the Session tooltip's ``Decision: <action> — <reason>`` line.

    The decision is the one after the 5-minute wait (``decision_after_wait``),
    so a closed session reads what will happen, not ``waiting before acting``.

    Returns:
        The decision line, plus ``FIVE_MINUTE_RULE`` for a delete.
    """
    a = assessment
    decision = decision_after_wait(a)
    if decision.action == SessionAction.DELETE:
        reason = _delete_reason(a.issue_state)
    elif decision.action == SessionAction.REMOVE_MISSING:
        reason = "folder no longer exists"
    elif decision.action == SessionAction.SKIP and a.git_status == "Dirty":
        reason = (
            f"local work ({DIRTY_REASON_TEXT[a.dirty_reason]})"
            if a.dirty_reason
            else "local work"
        )
    else:
        reason = decision.reason
    line = f"Decision: {_ACTION_WORDS[decision.action]} — {reason}"
    if decision.action == SessionAction.DELETE:
        return line, FIVE_MINUTE_RULE
    return (line,)


@dataclass(frozen=True)
class SessionCell:  # pylint: disable=too-many-instance-attributes
    """What the session row actions read; the decisions are precomputed here."""

    folder: str | None
    """The single live session's folder (a ``.to_be_deleted`` sibling is ignored)."""
    git: str | None
    """The single live session's git status."""
    active: bool | None
    """Whether the single session is active."""
    to_be_deleted: bool
    """Any session of the issue is in ``.to_be_deleted``."""
    session_count: int
    """Sessions of the issue, ``.to_be_deleted`` ones included."""
    kind: str | None
    """The status row's kind (``SessionAction`` value or ``StatusRowKind``)."""
    no_launch: bool
    capacity: LaunchCapacity | None
    open_mode: OpenMode | None
    can_delete: bool
    known: bool = True
    """The sessions of the issue are known (summary and row fact without error)."""
    text: str = ""
    """Session column text: ``▶ open``, ``closed``, ``dirty``, ``folder gone``,
    ``N sessions``, ``deleting``, ``remove by hand``, ``?`` or ``""``."""
    lines: tuple[str, ...] = ()
    """Folder / Git / VS Code tooltip lines, three per session."""
    refusal: str | None = None
    """Why the single live, closed session cannot be reopened; ``None`` otherwise."""
    dirty_reason: DirtyReason | None = None
    """The single live session's dirty reason; ``None`` when not dirty or not a
    sole session."""
    launch_interactive: bool = False
    """D-28: Launch interactive runs for the row's repo
    (``cycle_repos("interactive", …)``)."""
    queued: bool = False
    """A launchable row whose why-line is a ``queued: …`` text
    (not ``launches shortly``)."""
    decision_lines: tuple[str, ...] = ()
    """The sole live session's decision line(s) for the Session tooltip."""


SESSION_CELL: CellKey[SessionCell] = CellKey("interactive_session")


def _open_mode(  # pylint: disable=too-many-arguments,too-many-return-statements
    *,
    known: bool,
    blocked: bool,
    sole: SessionPart | None,
    refusal: str | None,
    issue_open: bool,
    kind: str | None,
    bot_busy: bool,
) -> OpenMode | None:
    """Return what the session actions do for the row, or ``None`` for nothing.

    ``"show"`` needs only a known, single live, active session (a
    ``.to_be_deleted`` sibling is ignored): neither ``--no-launch`` nor a
    closed issue blocks it. ``"reopen"`` needs the same single live session,
    closed, without a reopen refusal (``--no-launch`` is one). ``blocked``
    covers ``--no-launch``, unknown sessions, a ``.to_be_deleted`` session and
    duplicate sessions, and stops the launch / intervention modes.
    """
    if known and sole is not None:
        if sole.assessment.verdict.active:
            return "show"
        if refusal is None:
            return "reopen"
        return None
    if blocked or not issue_open:
        return None
    if sole is not None:
        return None
    if kind in _LAUNCH_KINDS:
        return "launch"
    if bot_busy:
        return None
    return "intervention"


def _never_retried(part: SessionPart) -> bool:
    """Return whether a ``.to_be_deleted`` folder stays until removed by hand.

    True where windows can't be checked at all (Linux, broken pywin32). On macOS
    (``window_check`` set) the retry only waits; an entry whose folder is gone is
    dropped everywhere.
    """
    signals = part.assessment.signals
    return (
        part.to_be_deleted
        and signals.windows_uncheckable
        and signals.window_check is None
        and part.assessment.git_status != "Missing"
    )


def _session_text(known: bool, parts: Sequence[SessionPart]) -> str:
    """Return the Session column text of the issue's sessions."""
    if not known:
        return SESSION_UNKNOWN
    if not parts:
        return ""
    live = [part for part in parts if not part.to_be_deleted]
    if not live:
        if any(_never_retried(part) for part in parts):
            return SESSION_REMOVE_BY_HAND
        return "deleting"
    if len(live) >= 2:
        return f"{len(live)} sessions"
    assessment = live[0].assessment
    if assessment.verdict.active:
        return SESSION_OPEN
    if assessment.git_status == "Missing":
        return SESSION_FOLDER_GONE
    if assessment.git_status == "Dirty":
        return "dirty"
    return "closed"


def _session_lines(
    parts: Sequence[SessionPart], status_row: StatusRow | None
) -> tuple[str, ...]:
    """Return Folder / Git / VS Code lines for every session of the issue.

    A dirty session's Git line names the reason, e.g. ``Dirty (unpushed commits)``.
    The VS Code line of the sole live session reads the status row when one
    exists for its folder; otherwise it is ``open`` / ``closed`` from the verdict.
    """
    live = [part for part in parts if not part.to_be_deleted]
    lines: list[str] = []
    for part in parts:
        folder = part.session["folder"]
        suffix = " (to be deleted)" if part.to_be_deleted else ""
        if _never_retried(part):
            suffix = f" ({SESSION_REMOVE_BY_HAND})"
        vscode = "open" if part.assessment.verdict.active else "closed"
        if (
            len(live) == 1
            and part is live[0]
            and status_row is not None
            and status_row.folder == folder
        ):
            vscode = status_row.vscode
        git = part.assessment.git_status
        reason = part.assessment.dirty_reason
        if reason is not None:
            git = f"{git} ({DIRTY_REASON_TEXT[reason]})"
        lines.extend(
            [
                f"Folder: {folder}{suffix}",
                f"Git: {git}",
                f"VS Code: {vscode}",
            ]
        )
    return tuple(lines)


def _launch_candidates(ctx: AssessContext, enabled: tuple[RepoName, ...]) -> int:
    """Return the ``create`` / ``create_untrusted`` status rows of the enabled repos."""
    count = 0
    for status_row in ctx.status_rows.values():
        if str(status_row.kind) not in _LAUNCH_KINDS:
            continue
        ref = ctx.repos.by_full_name(status_row.repo_full_name)
        if ref is not None and ref.name in enabled:
            count += 1
    return count


def _launch_why(capacity: LaunchCapacity | None, candidates: int) -> str:
    """Return the why-line of a launchable row.

    The cycle's launch order is not known here, so a launch is promised only
    while every candidate fits into the free slots (or the capacity is unknown).
    """
    if capacity is None:
        return LAUNCHES_NEXT_CYCLE
    free = capacity.max_sessions - capacity.current
    if free <= 0:
        return (
            "queued: no free session slot "
            f"({capacity.current}/{capacity.max_sessions} sessions)"
        )
    if candidates <= free:
        return LAUNCHES_NEXT_CYCLE
    return f"queued: {free} free session slot(s) for {candidates} eligible issues"


class InteractiveSessionContributor:
    """Sets ``SESSION_CELL`` and the launch why-lines on every row."""

    name = "interactive_session"
    order = 310

    def contribute(self, facts: RowFacts, ctx: AssessContext, draft: RowDraft) -> None:
        """Write the session cell; add the why-lines while the toggle is on."""
        fact = facts.get(SESSIONS)
        parts: tuple[SessionPart, ...] = (fact.value or ()) if fact else ()
        summary = ctx.global_facts.get(SESSIONS_SUMMARY)
        known = (
            summary is not None
            and summary.error is None
            and (fact is None or fact.error is None)
        )
        tbd = any(part.to_be_deleted for part in parts)
        single = parts[0] if len(parts) == 1 and not tbd else None
        live = [part for part in parts if not part.to_be_deleted]
        sole = live[0] if len(live) == 1 else None
        no_launch = ctx.options.no_launch
        refusal: str | None = None
        if sole is not None and not sole.assessment.verdict.active:
            refusal = reopen_refusal(
                sole.assessment,
                facts.key[1],
                blocker_refs(facts.key, draft.hold_reasons),
            )
            if refusal is None and no_launch:
                refusal = NO_LAUNCH_REFUSAL
        row = ctx.status_rows.get(facts.key)
        kind = str(row.kind) if row is not None else None
        issue = facts.issue.value
        issue_open = issue is not None and issue["state"] == "open"
        capacity_fact = ctx.global_facts.get(LAUNCH_CAPACITY)
        capacity: LaunchCapacity | None = (
            capacity_fact.value if capacity_fact is not None else None
        )
        open_mode = _open_mode(
            known=known,
            blocked=no_launch or not known or tbd or len(parts) >= 2,
            sole=sole,
            refusal=refusal,
            issue_open=issue_open,
            kind=kind,
            bot_busy=draft.category == "bot_busy",
        )
        can_delete = (
            not no_launch
            and known
            and single is not None
            and (
                not single.assessment.verdict.active
                or only_remembered_window(single.assessment.signals)
            )
        )
        enabled = cycle_repos("interactive", ctx.repos, ctx.settings, ctx.options)
        launch_interactive = facts.repo.name in enabled
        launch_why = (
            _launch_why(capacity, _launch_candidates(ctx, enabled))
            if launch_interactive and open_mode == "launch"
            else None
        )
        queued = launch_why is not None and launch_why != LAUNCHES_NEXT_CYCLE
        draft.set_cell(
            SESSION_CELL,
            SessionCell(
                folder=sole.session["folder"] if sole else None,
                git=sole.assessment.git_status if sole else None,
                active=single.assessment.verdict.active if single else None,
                to_be_deleted=tbd,
                session_count=len(parts),
                kind=kind,
                no_launch=no_launch,
                capacity=capacity,
                open_mode=open_mode,
                can_delete=can_delete,
                known=known,
                text=_session_text(known, parts),
                lines=_session_lines(parts, row),
                refusal=refusal,
                dirty_reason=sole.assessment.dirty_reason if sole else None,
                launch_interactive=launch_interactive,
                queued=queued,
                decision_lines=decision_lines(sole.assessment) if sole else (),
            ),
        )
        if not launch_interactive:
            return
        if launch_why is not None:
            draft.why.append(launch_why)
        outcomes = facts.get(LAUNCH_OUTCOMES)
        for outcome in (outcomes.value or ()) if outcomes is not None else ():
            if outcome.kind == "skipped":
                draft.why.append(f"skipped: {outcome.reason}")
