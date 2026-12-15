"""Phase start/end lines of the fix-conflict workflow."""

from collections.abc import Callable
from pathlib import Path
from unittest.mock import patch

from mcp_coder.workflow_steps.rebase import RebaseOutcome
from mcp_coder.workflows.fix_conflict.core import run_fix_conflict_workflow

STEPS = "mcp_coder.workflows.fix_conflict.steps"
BRANCH_LOOKUP = "mcp_coder.workflow_steps.branch.get_current_branch_name"
APPLY_FINAL_LABEL = "mcp_coder.workflow_utils.runtime.apply_final_label"
HANDLE_FAILURE = "mcp_coder.workflow_utils.failure_handling.handle_workflow_failure"
_BRANCH_HEAD = "mcp_coder.workflow_utils.failure_handling._branch_head"
PROJECT_DIR = Path("/fake/project")
BRANCH_NAME = "123-fix-something"
PROVIDER = "claude"
_OK_OUTCOME = RebaseOutcome("ok", "main", "abc1234")

PhaseLines = Callable[[], list[dict[str, str]]]


def _of(lines: list[dict[str, str]], phase: str) -> list[dict[str, str]]:
    """Return the lines of one phase."""
    return [line for line in lines if line["phase"] == phase]


def _assert_one_pair(lines: list[dict[str, str]], phase: str, status: str) -> None:
    """Assert exactly one start and one end line with the given status."""
    selected = _of(lines, phase)
    assert [line["event"] for line in selected] == ["start", "end"]
    assert selected[1]["status"] == status


def _run(state: str) -> int:
    """Run the workflow with the rebase ok and the mergeable state fixed."""
    with (
        patch(BRANCH_LOOKUP, return_value=BRANCH_NAME),
        patch(f"{STEPS}.rebase_with_llm_fallback", return_value=_OK_OUTCOME),
        patch(f"{STEPS}.poll_mergeable_state", return_value=state),
        patch(APPLY_FINAL_LABEL, return_value=0),
        patch(HANDLE_FAILURE),
        patch(_BRANCH_HEAD, return_value=(BRANCH_NAME, "abc1234")),
    ):
        return run_fix_conflict_workflow(PROJECT_DIR, PROVIDER)


def test_dirty_state_logs_merge_verdict_error(phase_lines: PhaseLines) -> None:
    """A still-conflicting PR logs merge_verdict error and returns 1."""
    assert _run("dirty") == 1

    lines = phase_lines()
    _assert_one_pair(lines, "branch_lookup", "ok")
    _assert_one_pair(lines, "merge_verdict", "error")


def test_clean_state_logs_merge_verdict_ok(phase_lines: PhaseLines) -> None:
    """A clean PR after an ok rebase logs merge_verdict ok."""
    assert _run("clean") == 0

    _assert_one_pair(phase_lines(), "merge_verdict", "ok")


def test_no_branch_logs_branch_lookup_error(phase_lines: PhaseLines) -> None:
    """No current branch → branch_lookup error, no merge_verdict."""
    with (
        patch(BRANCH_LOOKUP, return_value=None),
        patch(f"{STEPS}.rebase_with_llm_fallback") as mock_rebase,
    ):
        result = run_fix_conflict_workflow(PROJECT_DIR, PROVIDER)

    assert result == 1
    mock_rebase.assert_not_called()
    lines = phase_lines()
    _assert_one_pair(lines, "branch_lookup", "error")
    assert not _of(lines, "merge_verdict")
