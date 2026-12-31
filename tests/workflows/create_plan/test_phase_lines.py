"""Phase start/end lines of the create-plan workflow."""

from collections.abc import Callable
from pathlib import Path
from unittest.mock import MagicMock, patch

from mcp_coder.workflows.create_plan import run_create_plan_workflow
from mcp_coder.workflows.create_plan.prerequisites import (
    check_prerequisites,
    create_pr_info_structure,
    manage_branch,
    validate_output_files,
)
from tests.github_factories import make_issue_data

_STEPS = "mcp_coder.workflows.create_plan.steps"
_FH = "mcp_coder.workflow_utils.failure_handling"
_PREREQ = "mcp_coder.workflows.create_plan.prerequisites"

PhaseLines = Callable[[], list[dict[str, str]]]


def _of(lines: list[dict[str, str]], phase: str) -> list[dict[str, str]]:
    """Return the lines of one phase."""
    return [line for line in lines if line["phase"] == phase]


def _assert_one_pair(lines: list[dict[str, str]], phase: str, status: str) -> None:
    """Assert exactly one start and one end line with the given status."""
    selected = _of(lines, phase)
    assert [line["event"] for line in selected] == ["start", "end"]
    assert selected[1]["status"] == status


def _run_workflow(
    tmp_path: Path,
    commit_rv: dict[str, object],
    push_rv: dict[str, object],
) -> int:
    """Run the workflow with every step before the commit patched to succeed."""
    (tmp_path / ".git").mkdir()
    issue = make_issue_data(number=123, title="Test Issue")
    with (
        patch(f"{_STEPS}.is_working_directory_clean", return_value=True),
        patch(f"{_STEPS}.check_prerequisites", return_value=(True, issue)),
        patch(f"{_STEPS}.manage_branch", return_value="feature-branch"),
        patch(f"{_STEPS}.check_pr_info_not_exists", return_value=True),
        patch(f"{_STEPS}.create_pr_info_structure", return_value=True),
        patch(f"{_STEPS}.run_planning_prompts", return_value=None),
        patch(f"{_STEPS}.validate_output_files", return_value=True),
        patch(f"{_STEPS}.format_best_effort"),
        patch(f"{_STEPS}.commit_all_changes", return_value=commit_rv),
        patch(f"{_STEPS}.git_push", return_value=push_rv),
        patch(f"{_FH}.handle_workflow_failure"),
    ):
        return run_create_plan_workflow(123, tmp_path, "claude")


def test_check_prerequisites_logs_one_pair(
    tmp_path: Path, phase_lines: PhaseLines
) -> None:
    """The real check_prerequisites logs one prerequisites pair."""
    issue = make_issue_data(number=123, title="Test Issue")
    with patch(f"{_PREREQ}.IssueManager") as manager_class:
        manager_class.return_value.find_issue.return_value = issue
        success, _ = check_prerequisites(tmp_path, 123)

    assert success is True
    _assert_one_pair(phase_lines(), "prerequisites", "ok")


def test_pr_info_setup_and_output_validation_pairs(
    tmp_path: Path, phase_lines: PhaseLines
) -> None:
    """pr_info setup and output validation each log one pair."""
    assert create_pr_info_structure(tmp_path) is True
    assert validate_output_files(tmp_path) is False

    lines = phase_lines()
    _assert_one_pair(lines, "pr_info_setup", "ok")
    _assert_one_pair(lines, "output_validation", "ok")


def test_commit_failure_logs_error_and_no_push(
    tmp_path: Path, phase_lines: PhaseLines
) -> None:
    """A failed plan commit logs plan_commit error and no plan_push line."""
    result = _run_workflow(
        tmp_path,
        commit_rv={"success": False, "error": "boom"},
        push_rv={"success": True},
    )

    assert result == 1
    lines = phase_lines()
    _assert_one_pair(lines, "plan_commit", "error")
    assert not _of(lines, "plan_push")


def test_push_failure_logs_error(tmp_path: Path, phase_lines: PhaseLines) -> None:
    """A failed plan push logs plan_commit ok and plan_push error."""
    result = _run_workflow(
        tmp_path,
        commit_rv={"success": True, "commit_hash": "abc123"},
        push_rv={"success": False, "error": "rejected"},
    )

    assert result == 1
    lines = phase_lines()
    _assert_one_pair(lines, "plan_commit", "ok")
    _assert_one_pair(lines, "plan_push", "error")


def test_successful_run_logs_commit_and_push_once(
    tmp_path: Path, phase_lines: PhaseLines
) -> None:
    """A successful run logs plan_commit and plan_push ok, once each."""
    result = _run_workflow(
        tmp_path,
        commit_rv={"success": True, "commit_hash": "abc123"},
        push_rv={"success": True},
    )

    assert result == 0
    lines = phase_lines()
    _assert_one_pair(lines, "plan_commit", "ok")
    _assert_one_pair(lines, "plan_push", "ok")


def test_manage_branch_logs_one_pair(tmp_path: Path, phase_lines: PhaseLines) -> None:
    """The real manage_branch logs one branch pair."""
    manager = MagicMock()
    manager.get_linked_branches.return_value = ["123-test-feature"]
    with (
        patch(f"{_PREREQ}.IssueBranchManager", return_value=manager),
        patch(f"{_PREREQ}.checkout_branch", return_value=True),
    ):
        branch_name = manage_branch(tmp_path, 123, "Test Feature")

    assert branch_name == "123-test-feature"
    _assert_one_pair(phase_lines(), "branch", "ok")
