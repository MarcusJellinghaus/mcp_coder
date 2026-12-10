"""Hub test helpers for VSCodeClaude sessions and their assessments."""

from __future__ import annotations

from mcp_coder.workflows.vscodeclaude.types import (
    Decision,
    DetectionSignals,
    IssueState,
    LivenessRule,
    LivenessVerdict,
    SessionAction,
    SessionAssessment,
    Transition,
    VSCodeClaudeSession,
)
from tests.hub.conftest import DEFAULT_REPO


def make_session(
    number: int, *, repo: str = DEFAULT_REPO, folder: str | None = None
) -> VSCodeClaudeSession:
    """Return a session of ``repo`` issue ``number``; folder ``C:/w/<name>_<n>``."""
    return {
        "folder": folder or f"C:/w/{repo.split('/')[-1]}_{number}",
        "repo": repo,
        "issue_number": number,
        "status": "status-07:code-review",
        "vscode_pid": None,
        "vscode_pid_create_time": None,
        "started_at": "2026-01-01T00:00:00Z",
        "is_intervention": False,
        "last_active": None,
        "last_active_rule": None,
    }


def make_assessment(
    folder: str,
    *,
    action: SessionAction = SessionAction.KEEP_ACTIVE,
    reason: str = "",
    is_open: bool = True,
) -> SessionAssessment:
    """Return an assessment of a live session in an existing folder."""
    return SessionAssessment(
        folder=folder,
        signals=DetectionSignals(
            folder_exists=True,
            title_match=True,
            cmdline_match=False,
            pid_alive=False,
            found_pid=None,
            age_seconds=0.0,
            within_grace=False,
            directory_empty=False,
            window_count=1,
            title_authoritative=True,
        ),
        verdict=LivenessVerdict(active=True, rule=LivenessRule.TITLE),
        issue_state=IssueState(
            is_open=is_open,
            is_stale=False,
            is_blocked=False,
            is_unassigned=False,
            is_eligible=True,
        ),
        transition=Transition(flipped_to_inactive=False, prior_last_active=True),
        decision=Decision(action=action, reason=reason, destructive=False),
        git_status="Clean",
    )
