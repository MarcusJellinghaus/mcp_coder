"""Reopen a closed vscodeclaude session on request.

:func:`reopen_refusal` is pure: it decides whether a closed session may be
reopened from its :class:`SessionAssessment` alone.
"""

from .types import SessionAssessment


def reopen_refusal(assessment: SessionAssessment, issue_number: int) -> str | None:
    """Why a closed session cannot be reopened, or None when it can.

    Reads only ``verdict``, ``git_status`` and ``issue_state``. The
    ``decision`` is ignored on purpose: its confirmation guard turns every
    DELETE / RESTART into a SKIP on the first inactive run. Staleness does not
    refuse (a stale session is reopenable), and neither does a dirty folder:
    the caller picks the dirty path after this returns None, so refusals
    always come first.

    Args:
        assessment: The session's current assessment.
        issue_number: The session's issue number; 0 means unknown.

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
        return "unassigned — session will be removed"
    if state.is_blocked:
        return f"on hold: label {state.blocked_label}"
    if state.dependency_blocked:
        return "on hold: blocked by an open issue"
    return None
