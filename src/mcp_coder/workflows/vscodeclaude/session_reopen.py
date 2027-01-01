"""Reopen a closed vscodeclaude session on request.

:func:`reopen_refusal` is pure: it decides whether a closed session may be
reopened from its :class:`SessionAssessment` alone. :func:`reopen_copy` builds
the session the caller re-assesses, and :func:`reopen_closed_session` runs the
reopen: the restart flow for a RESTART decision, or for a dirty folder only the
restart flow's window launch (:func:`launch_session_window`).
"""

import logging
from collections.abc import Sequence
from typing import NamedTuple

from ...mcp_workspace_github import IssueData
from .config import _get_configured_repos
from .session_restart import launch_session_window, restart_closed_sessions
from .status import DIRTY_REASON_TEXT
from .types import (
    DirtyReason,
    SessionAction,
    SessionAssessment,
    VSCodeClaudeSession,
)

logger = logging.getLogger(__name__)


def dirty_reopen_message(reason: DirtyReason | None) -> str:
    """Result of reopening a dirty folder: VS Code starts, nothing is regenerated.

    Args:
        reason: The assessment's ``dirty_reason``; None reads as uncommitted.

    Returns:
        ``opened as is (<reason text>) — session files not updated``.
    """
    text = DIRTY_REASON_TEXT[reason or "uncommitted"]
    return f"opened as is ({text}) — session files not updated"


class ReopenResult(NamedTuple):
    """Outcome of :func:`reopen_closed_session`."""

    ok: bool
    message: str


def reopen_refusal(
    assessment: SessionAssessment, issue_number: int, blockers: Sequence[str] = ()
) -> str | None:
    """Why a closed session cannot be reopened, or None when it can.

    Reads only ``verdict``, ``git_status``, ``issue_state`` and
    ``signals.windows_uncheckable`` (an unassigned session there is not removed
    automatically, so the refusal names the manual removal). The
    ``decision`` is ignored on purpose: its time guard turns every DELETE /
    RESTART into a SKIP until the session has been inactive for
    ``INACTIVE_CONFIRM_SECONDS``, and a reopen must not wait. Staleness does not
    refuse (a stale session is reopenable), and neither does a dirty folder:
    the caller picks the dirty path after this returns None, so refusals
    always come first.

    Args:
        assessment: The session's current assessment.
        issue_number: The session's issue number; 0 means unknown.
        blockers: References (e.g. ``#1588``) of the issue's known open
            blockers, named in the refusal of a natively blocked issue.

    Returns:
        A short refusal reason, or None when the session is reopenable.
    """
    if assessment.verdict.active:
        return "session is already open"
    if issue_number == 0:
        return "issue unknown"
    if assessment.git_status == "Missing":
        return "folder missing"
    state = assessment.issue_state
    if state.unknown:
        return "issue facts unknown"
    if not state.is_open:
        return "issue closed"
    if state.is_ineligible:
        if state.stale_target:
            return f"status {state.stale_target} needs no session"
        return "status needs no session"
    if state.is_unassigned:
        if assessment.signals.windows_uncheckable:
            return "unassigned — remove folder (right-click)"
        return "unassigned — session will be removed"
    if state.is_blocked:
        return f"on hold: label {state.blocked_label}"
    if state.dependency_blocked:
        if blockers:
            return f"on hold: blocked by {', '.join(blockers)}"
        return "on hold: blocked by an open issue"
    if state.no_status_label:
        return "no status label"
    return None


def reopen_copy(
    session: VSCodeClaudeSession, status: str | None
) -> VSCodeClaudeSession:
    """Return a copy of the session to re-assess for a reopen.

    The issue's current status keeps a stale session from deciding DELETE, so
    an eligible closed session decides RESTART; the caller skips the time
    guard with ``user_requested=True``. ``restart_closed_sessions`` reads the
    stored session and writes the new status itself.

    Args:
        session: The stored session; left unchanged.
        status: The issue's current status label; ``None`` keeps the stored one.

    Returns:
        A shallow copy with the given status.
    """
    copy = session.copy()
    if status is not None:
        copy["status"] = status
    return copy


def reopen_closed_session(
    session: VSCodeClaudeSession,
    assessment: SessionAssessment,
    cached_issues_by_repo: dict[str, dict[int, IssueData]],
    blockers: Sequence[str] = (),
) -> ReopenResult:
    """Reopen a closed session: restart it, or open a dirty folder as is.

    Refusals come first (:func:`reopen_refusal`). A dirty folder only gets the
    restart flow's window launch (:func:`launch_session_window`: workspace
    file check, VS Code start, PID store): no git work, no regenerated session
    files, no session reload; like the restart flow it refuses a repo that is
    no longer configured and reports a launch or PID-store error as a failed
    result. Otherwise the
    session must decide RESTART and goes through ``restart_closed_sessions``.
    Either way a started session gets its restart time (``restarted_at``)
    stored, which resets its inactivity timer, so a waiting launch cycle does
    not start it a second time.

    Args:
        session: The stored session.
        assessment: The session's fresh assessment (from :func:`reopen_copy`).
        cached_issues_by_repo: Issues by repo full name, passed to the restart.
        blockers: References of the issue's known open blockers, passed to
            :func:`reopen_refusal`.

    Returns:
        ``ok`` and a short message: the refusal or skip reason on failure.
    """
    issue_number = session["issue_number"]
    refusal = reopen_refusal(assessment, issue_number, blockers)
    if refusal is not None:
        return ReopenResult(False, refusal)
    folder = session["folder"]
    if assessment.git_status == "Dirty":
        repo_full_name = session["repo"]
        if repo_full_name not in _get_configured_repos():
            return ReopenResult(False, f"repo {repo_full_name} not in config")
        reason = launch_session_window(session)
        if reason is not None:
            return ReopenResult(False, reason)
        logger.info("Reopened dirty session for issue #%d as is", issue_number)
        return ReopenResult(True, dirty_reopen_message(assessment.dirty_reason))
    if assessment.decision.action != SessionAction.RESTART:
        return ReopenResult(False, assessment.decision.reason)
    results = restart_closed_sessions({folder: assessment}, cached_issues_by_repo)
    result = next(iter(results), None)
    if result is not None and result.session is not None:
        return ReopenResult(True, f"reopened session for #{issue_number}")
    return ReopenResult(
        False, result.skip_reason if result else "not reopened — see hub.log"
    )
