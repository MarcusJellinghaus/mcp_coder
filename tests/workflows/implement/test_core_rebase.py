"""Tests for the rebase-and-push step inside run_implement_workflow."""

from collections.abc import Iterator
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.workflows.implement.core import run_implement_workflow
from mcp_coder.workflows.implement.task_tracker_prep import TrackerPrepError

_PREP_FAILED = TrackerPrepError("task_tracker_prep_failed", "prep failed")

_MODULE = "mcp_coder.workflow_steps.rebase.git_only"
_FULL_SHA = "abc1234def5678abc1234def5678abc1234def56"


def _probe(status: str, files: list[str] | None = None) -> dict[str, object]:
    """Build a RebaseProbe-shaped dict for the mocked ``probe_rebase_conflicts``."""
    return {
        "success": status == "clean",
        "error": None if status in ("clean", "conflict") else status,
        "status": status,
        "files": files or [],
    }


@pytest.fixture(autouse=True)
def mock_check_base_on_origin() -> Iterator[MagicMock]:
    """Treat every base branch as present on origin unless a test overrides it."""
    with patch(
        f"{_MODULE}.check_base_branch_on_origin",
        return_value=None,
    ) as mock_check:
        yield mock_check


@pytest.fixture(autouse=True)
def mock_probe() -> Iterator[MagicMock]:
    """Keep the rebase conflict probe off real git."""
    with patch(
        f"{_MODULE}.probe_rebase_conflicts", return_value=_probe("error")
    ) as mock_probe_fn:
        yield mock_probe_fn


@pytest.fixture(autouse=True)
def mock_remote_sha() -> Iterator[MagicMock]:
    """Keep the origin/<base> sha lookup off real git; it finds nothing."""
    with patch(
        f"{_MODULE}.get_remote_branch_commit_sha", return_value=None
    ) as mock_sha:
        yield mock_sha


@pytest.fixture(autouse=True)
def mock_rebase_in_progress() -> Iterator[MagicMock]:
    """Report a rebase still in progress, so failed outcomes keep branch_unchanged False."""
    with patch(
        f"{_MODULE}.is_rebase_in_progress", return_value=True
    ) as mock_in_progress:
        yield mock_in_progress


@pytest.fixture(autouse=True)
def mock_branch_check() -> Iterator[None]:
    """Keep the branch-moved check off real git; it passes."""
    with (
        patch(f"{_MODULE}.get_latest_commit_sha", return_value=_FULL_SHA),
        patch(f"{_MODULE}.get_current_branch_name", return_value="feature"),
        patch(f"{_MODULE}.git_merge_base", return_value="true"),
    ):
        yield


class TestRebaseIntegration:
    """Tests for rebase integration in workflow."""

    @patch("mcp_coder.workflow_steps.rebase.git_only.push_changes")
    @patch("mcp_coder.workflow_steps.rebase.git_only.rebase_onto_branch")
    @patch("mcp_coder.workflow_steps.rebase.git_only._get_rebase_target_branch")
    @patch("mcp_coder.workflows.implement.steps.prepare_task_tracker")
    @patch("mcp_coder.workflows.implement.steps.check_prerequisites")
    @patch("mcp_coder.workflows.implement.steps.check_main_branch")
    @patch("mcp_coder.workflows.implement.steps.check_git_clean")
    def test_rebase_and_push_called_after_prerequisites(
        self,
        mock_clean: MagicMock,
        mock_branch: MagicMock,
        mock_prereq: MagicMock,
        mock_prepare: MagicMock,
        mock_get_target: MagicMock,
        mock_rebase: MagicMock,
        mock_push: MagicMock,
    ) -> None:
        """Test rebase is attempted after prerequisites pass."""
        mock_clean.return_value = True
        mock_branch.return_value = True
        mock_prereq.return_value = True
        mock_prepare.side_effect = _PREP_FAILED  # Stop here
        mock_get_target.return_value = "main"
        mock_rebase.return_value = True  # Rebase succeeds
        mock_push.return_value = True  # Push succeeds

        run_implement_workflow(Path("/test"), "claude")

        mock_get_target.assert_called_once()
        mock_rebase.assert_called_once_with(Path("/test"), "main")

    @patch("mcp_coder.workflow_steps.rebase.git_only.push_changes")
    @patch("mcp_coder.workflow_steps.rebase.git_only.rebase_onto_branch")
    @patch("mcp_coder.workflow_steps.rebase.git_only._get_rebase_target_branch")
    @patch("mcp_coder.workflows.implement.steps.prepare_task_tracker")
    @patch("mcp_coder.workflows.implement.steps.check_prerequisites")
    @patch("mcp_coder.workflows.implement.steps.check_main_branch")
    @patch("mcp_coder.workflows.implement.steps.check_git_clean")
    def test_push_with_force_with_lease_after_successful_rebase(
        self,
        mock_clean: MagicMock,
        mock_branch: MagicMock,
        mock_prereq: MagicMock,
        mock_prepare: MagicMock,
        mock_get_target: MagicMock,
        mock_rebase: MagicMock,
        mock_push: MagicMock,
    ) -> None:
        """Test push is called with force_with_lease=True after successful rebase."""
        mock_clean.return_value = True
        mock_branch.return_value = True
        mock_prereq.return_value = True
        mock_prepare.side_effect = _PREP_FAILED  # Stop here
        mock_get_target.return_value = "main"
        mock_rebase.return_value = True  # Rebase succeeds
        mock_push.return_value = True  # Push succeeds

        run_implement_workflow(Path("/test"), "claude")

        # Verify push was called with force_with_lease=True
        mock_push.assert_called_once_with(Path("/test"), force_with_lease=True)

    @patch("mcp_coder.workflow_steps.rebase.git_only.push_changes")
    @patch("mcp_coder.workflow_steps.rebase.git_only.rebase_onto_branch")
    @patch("mcp_coder.workflow_steps.rebase.git_only._get_rebase_target_branch")
    @patch("mcp_coder.workflows.implement.steps.prepare_task_tracker")
    @patch("mcp_coder.workflows.implement.steps.check_prerequisites")
    @patch("mcp_coder.workflows.implement.steps.check_main_branch")
    @patch("mcp_coder.workflows.implement.steps.check_git_clean")
    def test_workflow_continues_when_rebase_fails(
        self,
        mock_clean: MagicMock,
        mock_branch: MagicMock,
        mock_prereq: MagicMock,
        mock_prepare: MagicMock,
        mock_get_target: MagicMock,
        mock_rebase: MagicMock,
        mock_push: MagicMock,
    ) -> None:
        """Test workflow continues even when rebase returns False."""
        mock_clean.return_value = True
        mock_branch.return_value = True
        mock_prereq.return_value = True
        mock_prepare.side_effect = _PREP_FAILED  # Stop workflow here to focus on rebase
        mock_get_target.return_value = "main"
        mock_rebase.return_value = False  # Rebase failed

        # Should not fail - workflow continues past rebase failure
        result = run_implement_workflow(Path("/test"), "claude", "cli")

        # Workflow should have continued to prepare_task_tracker
        mock_prepare.assert_called_once()
        # Push should not be called when rebase fails
        mock_push.assert_not_called()
        # Result is 1 because prepare_task_tracker raises TrackerPrepError, not because of rebase
        assert result == 1

    @patch("mcp_coder.workflow_steps.rebase.git_only.rebase_onto_branch")
    @patch("mcp_coder.workflow_steps.rebase.git_only._get_rebase_target_branch")
    @patch("mcp_coder.workflows.implement.steps.check_prerequisites")
    @patch("mcp_coder.workflows.implement.steps.check_main_branch")
    @patch("mcp_coder.workflows.implement.steps.check_git_clean")
    def test_rebase_skipped_when_no_target_branch(
        self,
        mock_clean: MagicMock,
        mock_branch: MagicMock,
        mock_prereq: MagicMock,
        mock_get_target: MagicMock,
        mock_rebase: MagicMock,
    ) -> None:
        """Test rebase is skipped when target branch cannot be detected."""
        mock_clean.return_value = True
        mock_branch.return_value = True
        mock_prereq.return_value = False  # Stop here
        mock_get_target.return_value = None  # No target detected

        run_implement_workflow(Path("/test"), "claude")

        mock_rebase.assert_not_called()

    @patch("mcp_coder.workflow_steps.rebase.git_only.push_changes")
    @patch("mcp_coder.workflow_steps.rebase.git_only.rebase_onto_branch")
    @patch("mcp_coder.workflow_steps.rebase.git_only._get_rebase_target_branch")
    @patch("mcp_coder.workflows.implement.steps.prepare_task_tracker")
    @patch("mcp_coder.workflows.implement.steps.check_prerequisites")
    @patch("mcp_coder.workflows.implement.steps.check_main_branch")
    @patch("mcp_coder.workflows.implement.steps.check_git_clean")
    def test_workflow_continues_when_push_after_rebase_fails(
        self,
        mock_clean: MagicMock,
        mock_branch: MagicMock,
        mock_prereq: MagicMock,
        mock_prepare: MagicMock,
        mock_get_target: MagicMock,
        mock_rebase: MagicMock,
        mock_push: MagicMock,
    ) -> None:
        """Test workflow continues even when push after rebase fails."""
        mock_clean.return_value = True
        mock_branch.return_value = True
        mock_prereq.return_value = True
        mock_prepare.side_effect = _PREP_FAILED  # Stop workflow here
        mock_get_target.return_value = "main"
        mock_rebase.return_value = True  # Rebase succeeds
        mock_push.return_value = False  # Push fails

        # Should not fail - workflow continues past push failure
        result = run_implement_workflow(Path("/test"), "claude", "cli")

        # Workflow should have continued to prepare_task_tracker
        mock_prepare.assert_called_once()
        # Result is 1 because prepare_task_tracker raises TrackerPrepError
        assert result == 1
