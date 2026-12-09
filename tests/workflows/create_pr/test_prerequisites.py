"""Tests for create_PR workflow prerequisites checking."""

from pathlib import Path
from unittest.mock import MagicMock, patch

from mcp_coder.workflow_utils.task_tracker import TaskTrackerFileNotFoundError
from mcp_coder.workflows.create_pr.prerequisites import check_prerequisites


class TestCheckPrerequisites:
    """Test check_prerequisites function."""

    @patch("mcp_coder.workflows.create_pr.prerequisites.check_git_clean")
    @patch("mcp_coder.workflows.create_pr.prerequisites.get_incomplete_tasks")
    @patch("mcp_coder.workflows.create_pr.prerequisites.get_current_branch_name")
    @patch("mcp_coder.workflows.create_pr.prerequisites.detect_base_branch")
    def test_prerequisites_all_pass(
        self,
        mock_base_branch: MagicMock,
        mock_current_branch: MagicMock,
        mock_incomplete_tasks: MagicMock,
        mock_clean: MagicMock,
    ) -> None:
        """Test prerequisites check when all conditions are met."""
        mock_clean.return_value = True
        mock_incomplete_tasks.return_value = []
        mock_current_branch.return_value = "feature-branch"
        mock_base_branch.return_value = "main"

        result = check_prerequisites(Path("/test/project"))

        assert result is True
        mock_clean.assert_called_once()
        mock_incomplete_tasks.assert_called_once()
        mock_current_branch.assert_called_once()
        mock_base_branch.assert_called_once()

    @patch("mcp_coder.workflows.create_pr.prerequisites.check_git_clean")
    def test_prerequisites_dirty_working_directory(self, mock_clean: MagicMock) -> None:
        """Test prerequisites check fails when working directory is dirty."""
        mock_clean.return_value = False

        result = check_prerequisites(Path("/test/project"))

        assert result is False
        mock_clean.assert_called_once()

    @patch("mcp_coder.workflows.create_pr.prerequisites.check_git_clean")
    @patch("mcp_coder.workflows.create_pr.prerequisites.get_incomplete_tasks")
    def test_prerequisites_incomplete_tasks(
        self, mock_incomplete_tasks: MagicMock, mock_clean: MagicMock
    ) -> None:
        """Test prerequisites check fails when incomplete tasks exist."""
        mock_clean.return_value = True
        mock_incomplete_tasks.return_value = ["Incomplete task 1", "Incomplete task 2"]

        result = check_prerequisites(Path("/test/project"))

        assert result is False
        mock_clean.assert_called_once()
        mock_incomplete_tasks.assert_called_once()

    @patch("mcp_coder.workflows.create_pr.prerequisites.check_git_clean")
    @patch("mcp_coder.workflows.create_pr.prerequisites.get_incomplete_tasks")
    @patch("mcp_coder.workflows.create_pr.prerequisites.get_current_branch_name")
    @patch("mcp_coder.workflows.create_pr.prerequisites.detect_base_branch")
    def test_prerequisites_same_branch(
        self,
        mock_base_branch: MagicMock,
        mock_current_branch: MagicMock,
        mock_incomplete_tasks: MagicMock,
        mock_clean: MagicMock,
    ) -> None:
        """Test prerequisites check fails when current branch is base branch."""
        mock_clean.return_value = True
        mock_incomplete_tasks.return_value = []
        mock_current_branch.return_value = "main"
        mock_base_branch.return_value = "main"

        result = check_prerequisites(Path("/test/project"))

        assert result is False

    @patch("mcp_coder.workflows.create_pr.prerequisites.check_git_clean")
    @patch("mcp_coder.workflows.create_pr.prerequisites.get_incomplete_tasks")
    @patch("mcp_coder.workflows.create_pr.prerequisites.get_current_branch_name")
    def test_prerequisites_no_current_branch(
        self,
        mock_current_branch: MagicMock,
        mock_incomplete_tasks: MagicMock,
        mock_clean: MagicMock,
    ) -> None:
        """Test prerequisites check fails when current branch is unknown."""
        mock_clean.return_value = True
        mock_incomplete_tasks.return_value = []
        mock_current_branch.return_value = None

        result = check_prerequisites(Path("/test/project"))

        assert result is False

    @patch("mcp_coder.workflows.create_pr.prerequisites.check_git_clean")
    @patch("mcp_coder.workflows.create_pr.prerequisites.get_incomplete_tasks")
    @patch("mcp_coder.workflows.create_pr.prerequisites.get_current_branch_name")
    @patch("mcp_coder.workflows.create_pr.prerequisites.detect_base_branch")
    def test_prerequisites_no_base_branch(
        self,
        mock_base_branch: MagicMock,
        mock_current_branch: MagicMock,
        mock_incomplete_tasks: MagicMock,
        mock_clean: MagicMock,
    ) -> None:
        """Test prerequisites check fails when base branch is unknown."""
        mock_clean.return_value = True
        mock_incomplete_tasks.return_value = []
        mock_current_branch.return_value = "feature-branch"
        mock_base_branch.return_value = None

        result = check_prerequisites(Path("/test/project"))

        assert result is False

    @patch("mcp_coder.workflow_steps.prerequisites.is_working_directory_clean")
    def test_prerequisites_git_value_error(self, mock_is_clean: MagicMock) -> None:
        """Test prerequisites check fails when git cleanliness raises ValueError.

        Exercises the real shared check_git_clean step: a ValueError from the
        underlying git call is caught and reported as a failed prerequisite.
        """
        mock_is_clean.side_effect = ValueError("Not a git repository")

        result = check_prerequisites(Path("/test/project"))

        assert result is False
        mock_is_clean.assert_called_once()

    @patch("mcp_coder.workflows.create_pr.prerequisites.check_git_clean")
    @patch("mcp_coder.workflows.create_pr.prerequisites.get_incomplete_tasks")
    def test_prerequisites_task_tracker_exception(
        self, mock_incomplete_tasks: MagicMock, mock_clean: MagicMock
    ) -> None:
        """Test prerequisites check fails when task tracker operations raise exceptions."""
        mock_clean.return_value = True
        mock_incomplete_tasks.side_effect = Exception("Task tracker error")

        result = check_prerequisites(Path("/test/project"))

        assert result is False
        mock_clean.assert_called_once()
        mock_incomplete_tasks.assert_called_once()

    @patch("mcp_coder.workflows.create_pr.prerequisites.check_git_clean")
    @patch("mcp_coder.workflows.create_pr.prerequisites.get_incomplete_tasks")
    @patch("mcp_coder.workflows.create_pr.prerequisites.get_current_branch_name")
    @patch("mcp_coder.workflows.create_pr.prerequisites.detect_base_branch")
    def test_prerequisites_missing_task_tracker(
        self,
        mock_base_branch: MagicMock,
        mock_current_branch: MagicMock,
        mock_incomplete_tasks: MagicMock,
        mock_clean: MagicMock,
    ) -> None:
        """Test prerequisites check succeeds gracefully when TASK_TRACKER.md is missing (optional file)."""
        # Arrange: Setup mocks for successful prerequisites except missing task tracker
        mock_clean.return_value = True
        mock_incomplete_tasks.side_effect = TaskTrackerFileNotFoundError(
            "TASK_TRACKER.md not found at /test/path/TASK_TRACKER.md"
        )
        mock_current_branch.return_value = "feature-branch"
        mock_base_branch.return_value = "main"

        # Act: Run prerequisites check
        result = check_prerequisites(Path("/test/project"))

        # Assert: Should pass despite missing task tracker
        assert result is True

        # Verify all prerequisite checks were executed
        mock_clean.assert_called_once()
        mock_incomplete_tasks.assert_called_once()
        mock_current_branch.assert_called_once()
        mock_base_branch.assert_called_once()

    @patch("mcp_coder.workflows.create_pr.prerequisites.check_git_clean")
    @patch("mcp_coder.workflows.create_pr.prerequisites.get_incomplete_tasks")
    @patch("mcp_coder.workflows.create_pr.prerequisites.get_current_branch_name")
    def test_prerequisites_branch_exception(
        self,
        mock_current_branch: MagicMock,
        mock_incomplete_tasks: MagicMock,
        mock_clean: MagicMock,
    ) -> None:
        """Test prerequisites check fails when branch operations raise exceptions."""
        mock_clean.return_value = True
        mock_incomplete_tasks.return_value = []
        mock_current_branch.side_effect = Exception("Branch error")

        result = check_prerequisites(Path("/test/project"))

        assert result is False
        mock_clean.assert_called_once()
        mock_incomplete_tasks.assert_called_once()
        mock_current_branch.assert_called_once()
