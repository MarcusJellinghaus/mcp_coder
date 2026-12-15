"""Tests for the run_guarded safety net around the create_plan orchestrator."""

from pathlib import Path
from unittest.mock import patch

import pytest

from mcp_coder.mcp_workspace_github import IssueData
from mcp_coder.workflows.create_plan import run_create_plan_workflow
from tests.github_factories import make_issue_data

# Common patch prefix
_STEPS = "mcp_coder.workflows.create_plan.steps"

# Shared handler run_guarded invokes on a netted escape.
_SHARED_HANDLER = "mcp_coder.workflow_utils.failure_handling.handle_workflow_failure"
_BRANCH_HEAD = "mcp_coder.workflow_utils.failure_handling._branch_head"


class TestGuardNet:
    """Tests for the run_guarded safety net around the orchestrator body."""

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

    def test_system_exit_netted_to_planning_failed(
        self, mock_issue_data: IssueData, tmp_path: Path
    ) -> None:
        """A body escape via sys.exit(1) is netted to the general label.

        Mirrors ``_load_prompt_or_exit -> sys.exit(1)``: the guard nets the
        escape into ``planning_failed`` (posting a comment) and re-raises the
        ``SystemExit``.
        """
        (tmp_path / ".git").mkdir()

        with (
            patch(f"{_STEPS}.is_working_directory_clean", return_value=True),
            patch(
                f"{_STEPS}.check_prerequisites", return_value=(True, mock_issue_data)
            ),
            patch(f"{_STEPS}.manage_branch", return_value="feature-branch"),
            patch(f"{_STEPS}.check_pr_info_not_exists", return_value=True),
            patch(f"{_STEPS}.create_pr_info_structure", return_value=True),
            patch(f"{_STEPS}.run_planning_prompts", side_effect=SystemExit(1)),
            patch(_SHARED_HANDLER) as mock_shared,
        ):
            with pytest.raises(SystemExit):
                run_create_plan_workflow(
                    123,
                    tmp_path,
                    "claude",
                    update_issue_labels=True,
                    post_issue_comments=True,
                )

        mock_shared.assert_called_once()
        netted_failure = mock_shared.call_args[0][0]
        assert netted_failure.category == "planning_failed"

    def test_unexpected_exception_netted_to_planning_failed(
        self, mock_issue_data: IssueData, tmp_path: Path
    ) -> None:
        """An unexpected exception escaping the body is netted and returns 1."""
        (tmp_path / ".git").mkdir()

        with (
            patch(f"{_STEPS}.is_working_directory_clean", return_value=True),
            patch(
                f"{_STEPS}.check_prerequisites", return_value=(True, mock_issue_data)
            ),
            patch(f"{_STEPS}.manage_branch", return_value="feature-branch"),
            patch(f"{_STEPS}.check_pr_info_not_exists", return_value=True),
            patch(f"{_STEPS}.create_pr_info_structure", return_value=True),
            patch(
                f"{_STEPS}.run_planning_prompts",
                side_effect=RuntimeError("unexpected boom"),
            ),
            patch(_SHARED_HANDLER) as mock_shared,
            patch(_BRANCH_HEAD, return_value=("feat", "abc1234")),
        ):
            result = run_create_plan_workflow(
                123,
                tmp_path,
                "claude",
                update_issue_labels=True,
                post_issue_comments=True,
            )

        assert result == 1
        mock_shared.assert_called_once()
        netted_failure = mock_shared.call_args[0][0]
        assert netted_failure.category == "planning_failed"
        comment = mock_shared.call_args[0][1]
        assert comment.splitlines()[0] == "## ❌ Planning Crashed"
