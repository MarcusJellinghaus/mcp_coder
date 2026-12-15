"""Tests for the config-gated success label transition in create_plan."""

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.mcp_workspace_github import IssueData
from mcp_coder.workflows.create_plan import run_create_plan_workflow
from tests.github_factories import make_issue_data

# Common patch prefixes
_STEPS = "mcp_coder.workflows.create_plan.steps"
_DEF = "mcp_coder.workflows.create_plan.definition"
_RT = "mcp_coder.workflow_utils.runtime"
_GUARD = "mcp_coder.workflow_utils.failure_handling"


class TestSuccessLabelGate:
    """Tests for the config-gated success label transition."""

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

    def _run_success_path(
        self,
        mock_issue_data: IssueData,
        tmp_path: Path,
        *,
        flag: bool,
        label_rc: int = 0,
    ) -> tuple[int, MagicMock, MagicMock]:
        """Drive the workflow to the label transition.

        Returns:
            (result, apply_final_label mock, run_guarded net mock).
        """
        (tmp_path / ".git").mkdir()

        with (
            patch(f"{_STEPS}.is_working_directory_clean", return_value=True),
            patch(
                f"{_STEPS}.check_prerequisites",
                return_value=(True, mock_issue_data),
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
            patch(f"{_STEPS}.git_push", return_value={"success": True}),
            patch(f"{_DEF}.get_repo_flag", return_value=flag),
            patch(f"{_RT}.apply_final_label", return_value=label_rc) as mock_apply,
            patch(f"{_GUARD}.handle_workflow_failure") as mock_net,
        ):
            result = run_create_plan_workflow(
                123, tmp_path, "claude", update_issue_labels=True
            )
        return result, mock_apply, mock_net

    def test_flag_off_uses_plan_review(
        self, mock_issue_data: IssueData, tmp_path: Path
    ) -> None:
        """Flag off → success label transitions to plan_review."""
        result, mock_apply, _ = self._run_success_path(
            mock_issue_data, tmp_path, flag=False
        )

        assert result == 0
        mock_apply.assert_called_once_with(tmp_path, "planning", "plan_review", 123)

    def test_flag_on_uses_plan_review_bot(
        self, mock_issue_data: IssueData, tmp_path: Path
    ) -> None:
        """Flag on → success label transitions to plan_review_bot."""
        result, mock_apply, _ = self._run_success_path(
            mock_issue_data, tmp_path, flag=True
        )

        assert result == 0
        mock_apply.assert_called_once_with(tmp_path, "planning", "plan_review_bot", 123)

    def test_final_label_failure_returns_1_without_net(
        self, mock_issue_data: IssueData, tmp_path: Path
    ) -> None:
        """A failed final label → exit 1, run_guarded's net stays silent."""
        result, mock_apply, mock_net = self._run_success_path(
            mock_issue_data, tmp_path, flag=False, label_rc=1
        )

        assert result == 1
        mock_apply.assert_called_once()
        mock_net.assert_not_called()
