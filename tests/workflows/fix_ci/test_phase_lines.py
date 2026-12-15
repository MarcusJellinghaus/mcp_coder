"""Phase start/end lines of the fix-ci workflow."""

from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from mcp_coder.llm.interface import LLMTimeoutError
from mcp_coder.workflows.fix_ci import run_fix_ci_workflow

BRANCH_STEPS = "mcp_coder.workflow_steps.branch"
CHECK_AND_FIX = "mcp_coder.workflows.fix_ci.steps.check_and_fix_ci"
APPLY_FINAL_LABEL = "mcp_coder.workflow_utils.runtime.apply_final_label"
HANDLE_FAILURE = "mcp_coder.workflow_utils.failure_handling.handle_workflow_failure"
PROJECT_DIR = Path("/fake/project")
BRANCH_NAME = "123-fix-something"
BRANCH_HEAD = "mcp_coder.workflow_utils.failure_handling._branch_head"

PhaseLines = Callable[[], list[dict[str, str]]]


def _of(lines: list[dict[str, str]], phase: str) -> list[dict[str, str]]:
    """Return the lines of one phase."""
    return [line for line in lines if line["phase"] == phase]


def _assert_one_pair(lines: list[dict[str, str]], phase: str, status: str) -> None:
    """Assert exactly one start and one end line with the given status."""
    selected = _of(lines, phase)
    assert [line["event"] for line in selected] == ["start", "end"]
    assert selected[1]["status"] == status


def test_no_branch_logs_branch_lookup_error(phase_lines: PhaseLines) -> None:
    """No current branch → branch_lookup error, return 1, no ci_fix_flow."""
    with (
        patch(f"{BRANCH_STEPS}.get_current_branch_name", return_value=None),
        patch(CHECK_AND_FIX) as mock_check,
    ):
        result = run_fix_ci_workflow(PROJECT_DIR, "claude")

    assert result == 1
    mock_check.assert_not_called()
    lines = phase_lines()
    _assert_one_pair(lines, "branch_lookup", "error")
    assert not _of(lines, "ci_fix_flow")


@pytest.mark.parametrize(
    ("check_kwargs", "expected_rc", "status"),
    [
        pytest.param({"return_value": True}, 0, "ok", id="ci_ok"),
        pytest.param({"return_value": False}, 1, "error", id="ci_exhausted"),
        pytest.param(
            {"side_effect": LLMTimeoutError("timed out")}, 1, "error", id="timeout"
        ),
    ],
)
def test_ci_fix_flow_status(
    phase_lines: PhaseLines,
    check_kwargs: dict[str, Any],
    expected_rc: int,
    status: str,
) -> None:
    """The ci_fix_flow status follows check_and_fix_ci; failures still return 1."""
    with (
        patch(f"{BRANCH_STEPS}.get_current_branch_name", return_value=BRANCH_NAME),
        patch(f"{BRANCH_STEPS}.get_latest_commit_sha", return_value="same"),
        patch(CHECK_AND_FIX, **check_kwargs),
        patch(APPLY_FINAL_LABEL, return_value=0),
        patch(HANDLE_FAILURE) as mock_handle,
        patch(BRANCH_HEAD, return_value=("feat", "abc1234")),
    ):
        result = run_fix_ci_workflow(PROJECT_DIR, "claude", update_issue_labels=True)

    assert result == expected_rc
    assert mock_handle.called is (expected_rc == 1)
    lines = phase_lines()
    _assert_one_pair(lines, "branch_lookup", "ok")
    _assert_one_pair(lines, "ci_fix_flow", status)
