"""Tests for create_plan failure routing and the failure comment it posts."""

from pathlib import Path
from unittest.mock import patch

import pytest
from github import GithubException

from mcp_coder.mcp_workspace_github import IssueData, create_empty_issue_data
from mcp_coder.workflow_utils.failure_handling import WorkflowAbort
from mcp_coder.workflows.create_plan import run_create_plan_workflow
from mcp_coder.workflows.create_plan.prerequisites import BaseBranchMissingError
from tests.github_factories import make_issue_data

# Common patch prefixes
_STEPS = "mcp_coder.workflows.create_plan.steps"
_FH = "mcp_coder.workflow_utils.failure_handling"
_PREREQ = "mcp_coder.workflows.create_plan.prerequisites"


def test_failed_comment_uses_the_create_plan_definition(tmp_path: Path) -> None:
    """A deliberate failure posts the "Planning Failed" comment from the planning label."""
    (tmp_path / ".git").mkdir()
    issue = make_issue_data(number=123, title="Test Issue")

    with (
        patch(f"{_STEPS}.is_working_directory_clean", return_value=True),
        patch(f"{_STEPS}.check_prerequisites", return_value=(True, issue)),
        patch(f"{_STEPS}.manage_branch", return_value="feature-branch"),
        patch(f"{_STEPS}.check_pr_info_not_exists", return_value=True),
        patch(f"{_STEPS}.create_pr_info_structure", return_value=True),
        patch(f"{_STEPS}.run_planning_prompts", return_value=None),
        patch(f"{_STEPS}.validate_output_files", return_value=False),
        patch(f"{_FH}.handle_workflow_failure") as mock_handler,
    ):
        result = run_create_plan_workflow(123, tmp_path, "claude")

    assert result == 1
    mock_handler.assert_called_once()
    comment = mock_handler.call_args.args[1]
    assert comment.startswith("## ❌ Planning Failed\n")
    assert "**Stage:** Output validation" in comment
    assert "**Error:** Required output files not found" in comment
    assert "**Branch:** feature-branch @ abc1234" in comment
    assert "Category" not in comment
    assert mock_handler.call_args.kwargs["from_label_id"] == "planning"


class TestFailureHandling:
    """Integration tests for failure handling in run_create_plan_workflow."""

    @pytest.fixture
    def mock_issue_data(self) -> IssueData:
        """Create mock issue data for testing."""
        return make_issue_data(
            number=123,
            title="Test Issue",
            body="Test issue body",
            labels=["enhancement"],
            assignees=["testuser"],
            user="author",
            created_at="2024-01-01T00:00:00",
            updated_at="2024-01-02T00:00:00",
            url="https://github.com/test/repo/issues/123",
        )

    def test_prerequisites_dirty_git_failure(self, tmp_path: Path) -> None:
        """Test failure handling when git working directory is dirty."""
        (tmp_path / ".git").mkdir()

        with (
            patch(f"{_STEPS}.is_working_directory_clean", return_value=False),
            patch(f"{_FH}.handle_workflow_failure") as mock_handler,
        ):
            result = run_create_plan_workflow(123, tmp_path, "claude")

        assert result == 1
        mock_handler.assert_called_once()
        failure = mock_handler.call_args[0][0]
        assert failure.category == "planning_prereq_failed"
        assert failure.stage == "Prerequisites (git working directory not clean)"
        assert mock_handler.call_args.kwargs["issue_number"] == 123

    def test_prerequisites_issue_not_found_failure(
        self, mock_issue_data: IssueData, tmp_path: Path
    ) -> None:
        """Test failure handling when issue is not found."""
        (tmp_path / ".git").mkdir()
        empty_issue = create_empty_issue_data()

        with (
            patch(f"{_STEPS}.is_working_directory_clean", return_value=True),
            patch(f"{_STEPS}.check_prerequisites", return_value=(False, empty_issue)),
            patch(f"{_FH}.handle_workflow_failure") as mock_handler,
        ):
            result = run_create_plan_workflow(123, tmp_path, "claude")

        assert result == 1
        failure = mock_handler.call_args[0][0]
        assert failure.category == "planning_prereq_failed"
        assert failure.stage == "Prerequisites (issue not found)"
        assert mock_handler.call_args.kwargs["issue_number"] == 123

    def test_prerequisites_github_read_failure(self, tmp_path: Path) -> None:
        """A failed issue read is reported as such, not as "not found"."""
        (tmp_path / ".git").mkdir()

        with (
            patch(f"{_STEPS}.is_working_directory_clean", return_value=True),
            patch(f"{_PREREQ}.IssueManager") as manager_class,
            patch(f"{_FH}.handle_workflow_failure") as mock_handler,
        ):
            manager_class.return_value.find_issue.side_effect = GithubException(
                502, "Bad Gateway"
            )
            result = run_create_plan_workflow(123, tmp_path, "claude")

        assert result == 1
        mock_handler.assert_called_once()
        failure = mock_handler.call_args[0][0]
        assert failure.category == "planning_prereq_failed"
        assert failure.stage == "Prerequisites (GitHub read failed)"
        assert "502" in failure.message
        assert "not found" not in failure.message
        assert mock_handler.call_args.kwargs["issue_number"] == 123

    def test_branch_failure(self, mock_issue_data: IssueData, tmp_path: Path) -> None:
        """Test failure handling when branch creation fails."""
        (tmp_path / ".git").mkdir()

        with (
            patch(f"{_STEPS}.is_working_directory_clean", return_value=True),
            patch(
                f"{_STEPS}.check_prerequisites", return_value=(True, mock_issue_data)
            ),
            patch(f"{_STEPS}.manage_branch", return_value=None),
            patch(f"{_FH}.handle_workflow_failure") as mock_handler,
        ):
            result = run_create_plan_workflow(123, tmp_path, "claude")

        assert result == 1
        failure = mock_handler.call_args[0][0]
        assert failure.category == "planning_prereq_failed"
        assert failure.stage == "Branch management (branch creation failed)"
        assert mock_handler.call_args.kwargs["issue_number"] == 123

    def test_base_branch_missing_failure(
        self, mock_issue_data: IssueData, tmp_path: Path
    ) -> None:
        """Test failure handling when the issue's base branch is missing on origin."""
        (tmp_path / ".git").mkdir()
        error = BaseBranchMissingError("Base branch 'epic/x' not found on origin.")

        with (
            patch(f"{_STEPS}.is_working_directory_clean", return_value=True),
            patch(
                f"{_STEPS}.check_prerequisites", return_value=(True, mock_issue_data)
            ),
            patch(f"{_STEPS}.manage_branch", side_effect=error),
            patch(f"{_FH}.handle_workflow_failure") as mock_handler,
        ):
            result = run_create_plan_workflow(123, tmp_path, "claude")

        assert result == 1
        mock_handler.assert_called_once()
        failure = mock_handler.call_args[0][0]
        assert failure.category == "planning_prereq_failed"
        assert failure.stage == "Branch management (base branch missing)"
        assert "epic/x" in failure.message
        assert mock_handler.call_args.kwargs["issue_number"] == 123

    def test_pr_info_exists_failure(
        self, mock_issue_data: IssueData, tmp_path: Path
    ) -> None:
        """Test failure handling when pr_info/ already exists."""
        (tmp_path / ".git").mkdir()

        with (
            patch(f"{_STEPS}.is_working_directory_clean", return_value=True),
            patch(
                f"{_STEPS}.check_prerequisites", return_value=(True, mock_issue_data)
            ),
            patch(f"{_STEPS}.manage_branch", return_value="feature-branch"),
            patch(f"{_STEPS}.check_pr_info_not_exists", return_value=False),
            patch(f"{_FH}.handle_workflow_failure") as mock_handler,
        ):
            result = run_create_plan_workflow(123, tmp_path, "claude")

        assert result == 1
        failure = mock_handler.call_args[0][0]
        assert failure.category == "planning_prereq_failed"
        assert failure.stage == "Workspace setup (pr_info/ already exists)"
        assert mock_handler.call_args.kwargs["issue_number"] == 123

    def test_pr_info_create_failure(
        self, mock_issue_data: IssueData, tmp_path: Path
    ) -> None:
        """Test failure handling when pr_info directory creation fails."""
        (tmp_path / ".git").mkdir()

        with (
            patch(f"{_STEPS}.is_working_directory_clean", return_value=True),
            patch(
                f"{_STEPS}.check_prerequisites", return_value=(True, mock_issue_data)
            ),
            patch(f"{_STEPS}.manage_branch", return_value="feature-branch"),
            patch(f"{_STEPS}.check_pr_info_not_exists", return_value=True),
            patch(f"{_STEPS}.create_pr_info_structure", return_value=False),
            patch(f"{_FH}.handle_workflow_failure") as mock_handler,
        ):
            result = run_create_plan_workflow(123, tmp_path, "claude")

        assert result == 1
        failure = mock_handler.call_args[0][0]
        assert failure.category == "planning_prereq_failed"
        assert failure.stage == "Workspace setup (directory creation failed)"
        assert mock_handler.call_args.kwargs["issue_number"] == 123

    def test_planning_timeout_failure(
        self, mock_issue_data: IssueData, tmp_path: Path
    ) -> None:
        """Test failure handling when planning prompts timeout."""
        (tmp_path / ".git").mkdir()
        abort = WorkflowAbort(
            "timeout", "Prompt 2 (timeout)", "LLM request timed out after 600s"
        )

        with (
            patch(f"{_STEPS}.is_working_directory_clean", return_value=True),
            patch(
                f"{_STEPS}.check_prerequisites", return_value=(True, mock_issue_data)
            ),
            patch(f"{_STEPS}.manage_branch", return_value="feature-branch"),
            patch(f"{_STEPS}.check_pr_info_not_exists", return_value=True),
            patch(f"{_STEPS}.create_pr_info_structure", return_value=True),
            patch(f"{_STEPS}.run_planning_prompts", side_effect=abort),
            patch(f"{_FH}.handle_workflow_failure") as mock_handler,
        ):
            result = run_create_plan_workflow(123, tmp_path, "claude")

        assert result == 1
        failure = mock_handler.call_args[0][0]
        assert failure.category == "planning_llm_timeout"
        assert failure.stage == "Prompt 2 (timeout)"
        assert failure.message == "LLM request timed out after 600s"
        assert failure.elapsed_time is not None

    def test_validate_output_failure(
        self, mock_issue_data: IssueData, tmp_path: Path
    ) -> None:
        """Test failure handling when output validation fails."""
        (tmp_path / ".git").mkdir()

        with (
            patch(f"{_STEPS}.is_working_directory_clean", return_value=True),
            patch(
                f"{_STEPS}.check_prerequisites", return_value=(True, mock_issue_data)
            ),
            patch(f"{_STEPS}.manage_branch", return_value="feature-branch"),
            patch(f"{_STEPS}.check_pr_info_not_exists", return_value=True),
            patch(f"{_STEPS}.create_pr_info_structure", return_value=True),
            patch(f"{_STEPS}.run_planning_prompts", return_value=None),
            patch(f"{_STEPS}.validate_output_files", return_value=False),
            patch(f"{_FH}.handle_workflow_failure") as mock_handler,
        ):
            result = run_create_plan_workflow(123, tmp_path, "claude")

        assert result == 1
        failure = mock_handler.call_args[0][0]
        assert failure.category == "planning_failed"
        assert failure.stage == "Output validation"

    def test_commit_failure(self, mock_issue_data: IssueData, tmp_path: Path) -> None:
        """Test failure handling when commit fails."""
        (tmp_path / ".git").mkdir()

        with (
            patch(f"{_STEPS}.is_working_directory_clean", return_value=True),
            patch(
                f"{_STEPS}.check_prerequisites", return_value=(True, mock_issue_data)
            ),
            patch(f"{_STEPS}.manage_branch", return_value="feature-branch"),
            patch(f"{_STEPS}.check_pr_info_not_exists", return_value=True),
            patch(f"{_STEPS}.create_pr_info_structure", return_value=True),
            patch(f"{_STEPS}.run_planning_prompts", return_value=None),
            patch(f"{_STEPS}.validate_output_files", return_value=True),
            patch(
                f"{_STEPS}.commit_all_changes",
                return_value={"success": False, "error": "Commit failed"},
            ),
            patch(f"{_FH}.handle_workflow_failure") as mock_handler,
        ):
            result = run_create_plan_workflow(123, tmp_path, "claude")

        assert result == 1
        failure = mock_handler.call_args[0][0]
        assert failure.category == "planning_failed"
        assert failure.stage == "Commit & push"

    def test_push_failure(self, mock_issue_data: IssueData, tmp_path: Path) -> None:
        """Test failure handling when push fails."""
        (tmp_path / ".git").mkdir()

        with (
            patch(f"{_STEPS}.is_working_directory_clean", return_value=True),
            patch(
                f"{_STEPS}.check_prerequisites", return_value=(True, mock_issue_data)
            ),
            patch(f"{_STEPS}.manage_branch", return_value="feature-branch"),
            patch(f"{_STEPS}.check_pr_info_not_exists", return_value=True),
            patch(f"{_STEPS}.create_pr_info_structure", return_value=True),
            patch(f"{_STEPS}.run_planning_prompts", return_value=None),
            patch(f"{_STEPS}.validate_output_files", return_value=True),
            patch(
                f"{_STEPS}.commit_all_changes",
                return_value={"success": True, "commit_hash": "abc123"},
            ),
            patch(
                f"{_STEPS}.git_push",
                return_value={"success": False, "error": "Push failed"},
            ),
            patch(f"{_FH}.handle_workflow_failure") as mock_handler,
        ):
            result = run_create_plan_workflow(123, tmp_path, "claude")

        assert result == 1
        failure = mock_handler.call_args[0][0]
        assert failure.category == "planning_failed"
        assert failure.stage == "Commit & push"

    def test_handler_called_when_flags_false(
        self, mock_issue_data: IssueData, tmp_path: Path
    ) -> None:
        """The shared handler is still called when both flags are False."""
        (tmp_path / ".git").mkdir()

        with (
            patch(f"{_STEPS}.is_working_directory_clean", return_value=False),
            patch(f"{_FH}.handle_workflow_failure") as mock_handler,
        ):
            result = run_create_plan_workflow(
                123,
                tmp_path,
                "claude",
                update_issue_labels=False,
                post_issue_comments=False,
            )

        assert result == 1
        mock_handler.assert_called_once()
        assert mock_handler.call_args.kwargs["update_issue_labels"] is False
        assert mock_handler.call_args.kwargs["post_issue_comments"] is False
