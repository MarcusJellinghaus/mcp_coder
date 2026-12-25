"""The issue rules that decide whether a session may restart, through the assessment.

Restart trusts the ``RESTART`` decision, so closed issues, statuses that need no
session, ignore labels, open native blockers and missing status labels are
settled by ``build_assessments`` -> ``decide``. Each case is a clean, inactive,
user-requested session whose issue is in the cache.
"""

from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.mcp_workspace_github import IssueData
from mcp_coder.workflows.vscodeclaude.assessment import build_assessments
from mcp_coder.workflows.vscodeclaude.assessment_layers import NO_STATUS_LABEL_REASON
from mcp_coder.workflows.vscodeclaude.types import SessionAction
from tests.github_factories import make_issue_data
from tests.workflows.vscodeclaude.conftest import make_session_at, make_signals

_SNAP = "mcp_coder.workflows.vscodeclaude.assessment.capture_detection_snapshot"
_GATHER = "mcp_coder.workflows.vscodeclaude.assessment.gather_signals"
_GIT_STATUS = "mcp_coder.workflows.vscodeclaude.assessment.get_folder_git_state"
_USERNAME = "mcp_coder.workflows.vscodeclaude.assessment.get_github_username"
_FETCH = "mcp_coder.workflows.vscodeclaude.assessment._fetch_issue_individually"
_STATUS_ISSUE_MANAGER = "mcp_coder.workflows.vscodeclaude.status.IssueManager"

STATUS = "status-04:plan-review"


def _issue(**overrides: Any) -> IssueData:
    """Issue 101, open, assigned, with the session's status unless overridden."""
    fields: dict[str, Any] = {
        "number": 101,
        "labels": [STATUS],
        "assignees": ["testuser"],
        **overrides,
    }
    return make_issue_data(**fields)


@pytest.mark.parametrize(
    ("issue", "action", "reason"),
    [
        (_issue(state="closed"), SessionAction.DELETE, None),
        (_issue(labels=["status-08:ready-pr"]), SessionAction.DELETE, None),
        (_issue(labels=["status-10:pr-created"]), SessionAction.DELETE, None),
        (_issue(labels=[STATUS, "blocked"]), SessionAction.DELETE, None),
        (_issue(blocked_by_open=1), SessionAction.HOLD, None),
        (_issue(labels=[]), SessionAction.SKIP, NO_STATUS_LABEL_REASON),
        (_issue(), SessionAction.RESTART, None),
    ],
    ids=[
        "closed",
        "bot-stage",
        "pr-created",
        "ignore-label",
        "open-native-blocker",
        "no-status-label",
        "eligible-same-status",
    ],
)
@patch(_GIT_STATUS, return_value=("Clean", None))
@patch(_GATHER, return_value=make_signals(folder_exists=True))
@patch(_SNAP)
@patch(_USERNAME, return_value="testuser")
def test_issue_rule_decides_restart(
    mock_username: object,
    mock_snap: object,
    mock_gather: object,
    mock_git: object,
    issue: IssueData,
    action: SessionAction,
    reason: str | None,
) -> None:
    """Each rule restart used to check is decided by the assessment, from the cache."""
    session = make_session_at("C:/work/a", 101)
    session["status"] = STATUS
    fetch = MagicMock()
    issue_manager = MagicMock()

    with patch(_FETCH, fetch), patch(_STATUS_ISSUE_MANAGER, issue_manager):
        result = build_assessments(
            [session], {"owner/repo": {101: issue}}, user_requested=True
        )

    decision = result["C:/work/a"].decision
    assert decision.action == action
    if reason is not None:
        assert decision.reason == reason
    fetch.assert_not_called()
    issue_manager.assert_not_called()
