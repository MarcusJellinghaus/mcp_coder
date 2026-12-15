"""Tests for create-pr workflow failure handling paths."""

from collections.abc import Iterator
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.llm.interface import LLMTimeoutError
from mcp_coder.llm.providers.claude.claude_code_cli import McpServersUnavailableError
from mcp_coder.workflows.create_pr.core import run_create_pr_workflow

_STEPS = "mcp_coder.workflows.create_pr.steps"
_PR_OPS = "mcp_coder.workflows.create_pr.pr_ops"
_HANDLE_FAILURE = "mcp_coder.workflow_utils.failure_handling.handle_workflow_failure"


@pytest.fixture(autouse=True)
def _mock_branch_head() -> Iterator[MagicMock]:
    """The comment's Branch line never reads git."""
    with patch(
        "mcp_coder.workflow_utils.failure_handling._branch_head",
        return_value=("feat", "abc1234"),
    ) as mock:
        yield mock


@pytest.fixture(autouse=True)
def _mock_post_creation() -> Iterator[MagicMock]:
    """Phase B never polls GitHub; these failures all end in phase A."""
    with patch(
        "mcp_coder.workflows.create_pr.core.post_creation_checks",
        return_value=0,
    ) as mock:
        yield mock
    mock.assert_not_called()


@pytest.fixture(autouse=True)
def _mock_find_open_pr() -> Iterator[MagicMock]:
    """No open PR for the branch: the normal phase A runs."""
    with patch(f"{_STEPS}._find_open_pr", return_value=None) as mock:
        yield mock


@patch(_HANDLE_FAILURE)
@patch(f"{_STEPS}.check_prerequisites", return_value=False)
@patch(f"{_STEPS}._rebase_if_needed")
class TestFailureComment:
    """The \"Failed\" comment the runtime builds for a phase A abort."""

    def test_basic_failure_comment(
        self,
        _mock_rebase: MagicMock,
        _mock_prereqs: MagicMock,
        mock_handle: MagicMock,
    ) -> None:
        """Heading, Stage, Error and Branch; no Category / PR / note."""
        assert run_create_pr_workflow(Path("/test"), "claude") == 1

        mock_handle.assert_called_once()
        comment: str = mock_handle.call_args.args[1]
        assert comment.splitlines()[0] == "## ❌ PR Creation Failed"
        assert "**Stage:** prerequisites" in comment
        assert "**Error:** Prerequisites check failed" in comment
        assert "**Branch:** feat @ abc1234" in comment
        assert "**Category:**" not in comment
        assert "**PR:**" not in comment
        assert "pr_info/ directory may still exist" not in comment

    def test_comment_with_elapsed_time(
        self,
        _mock_rebase: MagicMock,
        _mock_prereqs: MagicMock,
        mock_handle: MagicMock,
    ) -> None:
        """Elapsed is measured from the workflow start."""
        with (
            patch("mcp_coder.workflows.create_pr.core.time") as core_time,
            patch("mcp_coder.workflow_utils.runtime.time") as runtime_time,
        ):
            core_time.time.return_value = 1000.0
            runtime_time.time.return_value = 1125.0
            assert run_create_pr_workflow(Path("/test"), "claude") == 1

        comment: str = mock_handle.call_args.args[1]
        assert "**Elapsed:** 2m 5s" in comment
        assert mock_handle.call_args.args[0].elapsed_time == 125.0


class TestCreatePrFailureHandling:
    """Tests for failure handling in run_create_pr_workflow."""

    @patch(_HANDLE_FAILURE)
    @patch(f"{_STEPS}.check_prerequisites")
    @patch(f"{_STEPS}._rebase_if_needed")
    def test_prerequisites_failure_sets_label_and_posts_comment(
        self,
        _mock_rebase: MagicMock,
        mock_prereqs: MagicMock,
        mock_handle_failure: MagicMock,
    ) -> None:
        """Test prerequisites failure calls failure handler."""
        mock_prereqs.return_value = False

        result = run_create_pr_workflow(
            Path("/test"), "claude", update_issue_labels=True
        )

        assert result == 1
        mock_handle_failure.assert_called_once()
        failure = mock_handle_failure.call_args.args[0]
        assert failure.stage == "prerequisites"
        assert failure.category == "pr_creating_failed"
        assert mock_handle_failure.call_args.kwargs["update_issue_labels"] is True
        assert mock_handle_failure.call_args.kwargs["from_label_id"] == "pr_creating"

    @patch(_HANDLE_FAILURE)
    @patch(f"{_STEPS}.check_prerequisites")
    @patch(f"{_STEPS}.generate_pr_summary")
    @patch(f"{_STEPS}._rebase_if_needed")
    def test_summary_generation_failure(
        self,
        _mock_rebase: MagicMock,
        mock_generate: MagicMock,
        mock_prereqs: MagicMock,
        mock_handle_failure: MagicMock,
    ) -> None:
        """Test summary generation failure calls failure handler."""
        mock_prereqs.return_value = True
        mock_generate.side_effect = RuntimeError("LLM connection lost")

        result = run_create_pr_workflow(Path("/test"), "claude")

        assert result == 1
        mock_handle_failure.assert_called_once()
        failure = mock_handle_failure.call_args.args[0]
        assert failure.stage == "summary_generation"
        assert "LLM connection lost" in failure.message
        # Generic exception → general label
        assert failure.category == "pr_creating_failed"

    @patch(_HANDLE_FAILURE)
    @patch(f"{_STEPS}.check_prerequisites")
    @patch(f"{_STEPS}.generate_pr_summary")
    @patch(f"{_STEPS}._rebase_if_needed")
    def test_summary_generation_mcp_unavailable_routes_to_mcp_label(
        self,
        _mock_rebase: MagicMock,
        mock_generate: MagicMock,
        mock_prereqs: MagicMock,
        mock_handle_failure: MagicMock,
    ) -> None:
        """MCP-unavailable during summary generation routes to pr_creating_mcp."""
        mock_prereqs.return_value = True
        mock_generate.side_effect = McpServersUnavailableError(
            "boom", unavailable_servers={"mcp-tools-py": "failed"}
        )

        result = run_create_pr_workflow(Path("/test"), "claude")

        assert result == 1
        mock_handle_failure.assert_called_once()
        failure = mock_handle_failure.call_args.args[0]
        assert failure.stage == "summary_generation"
        assert failure.category == "pr_creating_mcp"
        # Message is built via the server-naming formatter.
        assert "mcp-tools-py" in failure.message

    @patch(_HANDLE_FAILURE)
    @patch(f"{_STEPS}.check_prerequisites")
    @patch(f"{_STEPS}.generate_pr_summary")
    @patch(f"{_STEPS}._rebase_if_needed")
    def test_summary_generation_timeout_routes_to_timeout_label(
        self,
        _mock_rebase: MagicMock,
        mock_generate: MagicMock,
        mock_prereqs: MagicMock,
        mock_handle_failure: MagicMock,
    ) -> None:
        """LLM timeout during summary generation routes to pr_creating_timeout."""
        mock_prereqs.return_value = True
        mock_generate.side_effect = LLMTimeoutError("timed out")

        result = run_create_pr_workflow(Path("/test"), "claude")

        assert result == 1
        mock_handle_failure.assert_called_once()
        failure = mock_handle_failure.call_args.args[0]
        assert failure.stage == "summary_generation"
        assert failure.category == "pr_creating_timeout"
        assert "timed out" in failure.message

    @patch(_HANDLE_FAILURE)
    @patch(f"{_STEPS}.check_prerequisites")
    @patch(f"{_STEPS}.generate_pr_summary")
    @patch(f"{_PR_OPS}.cleanup_repository")
    @patch(f"{_PR_OPS}.is_working_directory_clean")
    @patch(f"{_PR_OPS}.git_push")
    @patch(f"{_STEPS}._rebase_if_needed")
    def test_push_failure_is_fatal(
        self,
        _mock_rebase: MagicMock,
        mock_push: MagicMock,
        mock_clean: MagicMock,
        mock_cleanup: MagicMock,
        mock_generate: MagicMock,
        mock_prereqs: MagicMock,
        mock_handle_failure: MagicMock,
    ) -> None:
        """Test pre-PR push failure is now fatal (returns 1)."""
        mock_prereqs.return_value = True
        mock_generate.return_value = ("Title", "Body")
        mock_cleanup.return_value = True
        mock_clean.return_value = True
        mock_push.return_value = {"success": False, "error": "remote rejected"}

        result = run_create_pr_workflow(Path("/test"), "claude")

        assert result == 1
        mock_handle_failure.assert_called_once()
        failure = mock_handle_failure.call_args.args[0]
        assert failure.stage == "push"
        assert "remote rejected" in failure.message

    @patch(_HANDLE_FAILURE)
    @patch(f"{_STEPS}.check_prerequisites")
    @patch(f"{_STEPS}.generate_pr_summary")
    @patch(f"{_PR_OPS}.cleanup_repository")
    @patch(f"{_PR_OPS}.is_working_directory_clean")
    @patch(f"{_PR_OPS}.git_push")
    @patch(f"{_STEPS}.create_pull_request")
    @patch(f"{_STEPS}._rebase_if_needed")
    def test_pr_creation_failure(
        self,
        _mock_rebase: MagicMock,
        mock_create_pr: MagicMock,
        mock_push: MagicMock,
        mock_clean: MagicMock,
        mock_cleanup: MagicMock,
        mock_generate: MagicMock,
        mock_prereqs: MagicMock,
        mock_handle_failure: MagicMock,
    ) -> None:
        """Test PR creation failure calls failure handler."""
        mock_prereqs.return_value = True
        mock_generate.return_value = ("Title", "Body")
        mock_cleanup.return_value = True
        mock_clean.return_value = True
        mock_push.return_value = {"success": True}
        mock_create_pr.return_value = (
            None,
            "422 Validation Failed: head branch not found",
        )

        result = run_create_pr_workflow(Path("/test"), "claude")

        assert result == 1
        mock_handle_failure.assert_called_once()
        failure = mock_handle_failure.call_args.args[0]
        assert failure.stage == "pr_creation"
        assert "422 Validation Failed" in failure.message

    @patch(_HANDLE_FAILURE)
    @patch(f"{_STEPS}.check_prerequisites")
    @patch(f"{_STEPS}.generate_pr_summary")
    @patch(f"{_PR_OPS}.cleanup_repository")
    @patch(f"{_STEPS}._rebase_if_needed")
    def test_cleanup_failure_is_fatal(
        self,
        _mock_rebase: MagicMock,
        mock_cleanup: MagicMock,
        mock_generate: MagicMock,
        mock_prereqs: MagicMock,
        mock_handle_failure: MagicMock,
    ) -> None:
        """Test cleanup failure before push/PR is fatal (no PR field)."""
        mock_prereqs.return_value = True
        mock_generate.return_value = ("Title", "Body")
        mock_cleanup.return_value = False

        result = run_create_pr_workflow(Path("/test"), "claude")

        assert result == 1
        mock_handle_failure.assert_called_once()
        assert mock_handle_failure.call_args.args[0].stage == "cleanup"
        assert "**PR:**" not in mock_handle_failure.call_args.args[1]

    @patch(_HANDLE_FAILURE)
    @patch(f"{_STEPS}.check_prerequisites")
    @patch(f"{_STEPS}.generate_pr_summary")
    @patch(f"{_PR_OPS}.cleanup_repository")
    @patch(f"{_PR_OPS}.is_working_directory_clean")
    @patch(f"{_PR_OPS}.commit_all_changes")
    @patch(f"{_STEPS}._rebase_if_needed")
    def test_cleanup_commit_failure(
        self,
        _mock_rebase: MagicMock,
        mock_commit: MagicMock,
        mock_clean: MagicMock,
        mock_cleanup: MagicMock,
        mock_generate: MagicMock,
        mock_prereqs: MagicMock,
        mock_handle_failure: MagicMock,
    ) -> None:
        """Test commit failure during cleanup calls failure handler."""
        mock_prereqs.return_value = True
        mock_generate.return_value = ("Title", "Body")
        mock_cleanup.return_value = True
        mock_clean.return_value = False  # Has changes
        mock_commit.return_value = {"success": False, "error": "commit hook failed"}

        result = run_create_pr_workflow(Path("/test"), "claude")

        assert result == 1
        mock_handle_failure.assert_called_once()
        failure = mock_handle_failure.call_args.args[0]
        assert failure.stage == "cleanup"
        assert "commit hook failed" in failure.message
        assert "**PR:**" not in mock_handle_failure.call_args.args[1]

    @patch(_HANDLE_FAILURE)
    @patch(f"{_STEPS}.check_prerequisites")
    @patch(f"{_STEPS}._rebase_if_needed")
    def test_unexpected_exception_netted_by_guard(
        self,
        _mock_rebase: MagicMock,
        mock_prereqs: MagicMock,
        mock_workflow_failure: MagicMock,
    ) -> None:
        """An unexpected escape is netted as a crash with the general label."""
        mock_prereqs.side_effect = RuntimeError("Unexpected crash")

        result = run_create_pr_workflow(Path("/test"), "claude")

        assert result == 1
        mock_workflow_failure.assert_called_once()
        failure = mock_workflow_failure.call_args.args[0]
        assert failure.category == "pr_creating_failed"
        comment = mock_workflow_failure.call_args.args[1]
        assert comment.splitlines()[0] == "## ❌ PR Creation Crashed"

    @patch(_HANDLE_FAILURE)
    @patch(f"{_STEPS}.check_prerequisites")
    @patch(f"{_STEPS}._rebase_if_needed")
    def test_safety_net_skipped_on_normal_failure(
        self,
        _mock_rebase: MagicMock,
        mock_prereqs: MagicMock,
        mock_handle_failure: MagicMock,
    ) -> None:
        """A deliberate failure is reported as Failed, not as a crash."""
        mock_prereqs.return_value = False

        result = run_create_pr_workflow(Path("/test"), "claude")

        assert result == 1
        mock_handle_failure.assert_called_once()
        failure = mock_handle_failure.call_args.args[0]
        assert failure.stage == "prerequisites"
        assert failure.category == "pr_creating_failed"
        comment = mock_handle_failure.call_args.args[1]
        assert comment.splitlines()[0] == "## ❌ PR Creation Failed"

    @patch(_HANDLE_FAILURE)
    @patch(f"{_STEPS}.validate_branch_issue_linkage")
    @patch(f"{_STEPS}.check_prerequisites")
    @patch(f"{_STEPS}._rebase_if_needed")
    def test_comment_posted_even_when_update_issue_labels_false(
        self,
        _mock_rebase: MagicMock,
        mock_prereqs: MagicMock,
        _mock_validate: MagicMock,
        mock_handle_failure: MagicMock,
    ) -> None:
        """Test failure handler is called even when update_issue_labels=False."""
        mock_prereqs.return_value = False

        result = run_create_pr_workflow(
            Path("/test"), "claude", update_issue_labels=False
        )

        assert result == 1
        mock_handle_failure.assert_called_once()
        assert mock_handle_failure.call_args.kwargs["update_issue_labels"] is False

    @patch(_HANDLE_FAILURE)
    @patch(f"{_STEPS}.validate_branch_issue_linkage")
    @patch(f"{_STEPS}.check_prerequisites")
    @patch(f"{_STEPS}._rebase_if_needed")
    def test_label_not_set_when_update_issue_labels_false(
        self,
        _mock_rebase: MagicMock,
        mock_prereqs: MagicMock,
        mock_validate: MagicMock,
        mock_handle_failure: MagicMock,
    ) -> None:
        """Test update_issue_labels=False is passed through to handler."""
        mock_validate.return_value = 123
        mock_prereqs.return_value = False

        result = run_create_pr_workflow(
            Path("/test"), "claude", update_issue_labels=False
        )

        assert result == 1
        mock_handle_failure.assert_called_once()
        assert mock_handle_failure.call_args.kwargs["update_issue_labels"] is False
        assert mock_handle_failure.call_args.kwargs["issue_number"] == 123
