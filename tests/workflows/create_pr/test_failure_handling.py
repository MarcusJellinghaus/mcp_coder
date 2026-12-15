"""Tests for create-pr workflow failure handling paths."""

from collections.abc import Iterator
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.llm.interface import LLMTimeoutError
from mcp_coder.llm.providers.claude.claude_code_cli import McpServersUnavailableError
from mcp_coder.workflows.create_pr.core import run_create_pr_workflow
from mcp_coder.workflows.create_pr.helpers import handle_create_pr_failure

_PR_URL = "https://github.com/test/repo/pull/42"
_CLEANUP_NOTE = "pr_info/ directory may still exist on the branch"


@patch(
    "mcp_coder.workflow_utils.failure_handling._branch_head",
    return_value=("feat", "abc1234"),
)
@patch("mcp_coder.workflows.create_pr.helpers.handle_workflow_failure")
class TestHandleCreatePrFailureComment:
    """Tests for the comment built by handle_create_pr_failure."""

    @staticmethod
    def _comment(mock_handle: MagicMock) -> str:
        mock_handle.assert_called_once()
        comment: str = mock_handle.call_args.kwargs["comment_body"]
        return comment

    def test_basic_failure_comment(
        self, mock_handle: MagicMock, _mock_branch_head: MagicMock
    ) -> None:
        """Heading, Stage, Error and Branch; no Elapsed / PR / note."""
        handle_create_pr_failure(
            stage="prerequisites",
            message="Working directory not clean",
            project_dir=Path("/test"),
            update_issue_labels=False,
        )
        comment = self._comment(mock_handle)
        assert comment.splitlines()[0] == "## ❌ PR Creation Failed"
        assert "**Stage:** prerequisites" in comment
        assert "**Error:** Working directory not clean" in comment
        assert "**Branch:** feat @ abc1234" in comment
        assert "**Elapsed:**" not in comment
        assert "**PR:**" not in comment
        assert _CLEANUP_NOTE not in comment

    def test_comment_with_elapsed_time(
        self, mock_handle: MagicMock, _mock_branch_head: MagicMock
    ) -> None:
        """Elapsed is rendered when provided."""
        handle_create_pr_failure(
            stage="push",
            message="Push failed",
            project_dir=Path("/test"),
            update_issue_labels=False,
            elapsed_time=125.0,
        )
        assert "**Elapsed:** 2m 5s" in self._comment(mock_handle)

    def test_comment_with_pr_link(
        self, mock_handle: MagicMock, _mock_branch_head: MagicMock
    ) -> None:
        """PR field is rendered when both URL and number are given."""
        handle_create_pr_failure(
            stage="cleanup",
            message="Cleanup failed",
            project_dir=Path("/test"),
            update_issue_labels=False,
            pr_url=_PR_URL,
            pr_number=42,
        )
        assert f"**PR:** [#42]({_PR_URL})" in self._comment(mock_handle)

    def test_pr_field_absent_without_number(
        self, mock_handle: MagicMock, _mock_branch_head: MagicMock
    ) -> None:
        """PR field is omitted when only the URL is given."""
        handle_create_pr_failure(
            stage="cleanup",
            message="Cleanup failed",
            project_dir=Path("/test"),
            update_issue_labels=False,
            pr_url=_PR_URL,
        )
        assert "**PR:**" not in self._comment(mock_handle)

    def test_cleanup_failure_notes_pr_info_exists(
        self, mock_handle: MagicMock, _mock_branch_head: MagicMock
    ) -> None:
        """Cleanup failure appends the pr_info note after a blank line."""
        handle_create_pr_failure(
            stage="cleanup",
            message="Cleanup failed",
            project_dir=Path("/test"),
            update_issue_labels=False,
            is_cleanup_failure=True,
        )
        comment = self._comment(mock_handle)
        assert comment.endswith(f"\n\n> **Note:** {_CLEANUP_NOTE}")


class TestCreatePrFailureHandling:
    """Tests for failure handling in run_create_pr_workflow."""

    @pytest.fixture(autouse=True)
    def _mock_post_creation(self) -> Iterator[MagicMock]:
        """Phase B never polls GitHub; these failures all end in phase A."""
        with patch(
            "mcp_coder.workflows.create_pr.core.run_post_creation",
            return_value=0,
        ) as mock:
            yield mock
        mock.assert_not_called()

    @pytest.fixture(autouse=True)
    def _mock_find_open_pr(self) -> Iterator[MagicMock]:
        """No open PR for the branch: the normal phase A runs."""
        with patch(
            "mcp_coder.workflows.create_pr.core._find_open_pr", return_value=None
        ) as mock:
            yield mock

    @patch("mcp_coder.workflows.create_pr.core._handle_create_pr_failure")
    @patch("mcp_coder.workflows.create_pr.core.check_prerequisites")
    @patch("mcp_coder.workflows.create_pr.core._rebase_if_needed")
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
        call_kwargs = mock_handle_failure.call_args.kwargs
        assert call_kwargs["stage"] == "prerequisites"
        assert call_kwargs["update_issue_labels"] is True

    @patch("mcp_coder.workflows.create_pr.core._handle_create_pr_failure")
    @patch("mcp_coder.workflows.create_pr.core.check_prerequisites")
    @patch("mcp_coder.workflows.create_pr.core.generate_pr_summary")
    @patch("mcp_coder.workflows.create_pr.core._rebase_if_needed")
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
        call_kwargs = mock_handle_failure.call_args.kwargs
        assert call_kwargs["stage"] == "summary_generation"
        assert "LLM connection lost" in call_kwargs["message"]
        # Generic exception → general label
        assert call_kwargs["category"] == "pr_creating_failed"

    @patch("mcp_coder.workflows.create_pr.core._handle_create_pr_failure")
    @patch("mcp_coder.workflows.create_pr.core.check_prerequisites")
    @patch("mcp_coder.workflows.create_pr.core.generate_pr_summary")
    @patch("mcp_coder.workflows.create_pr.core._rebase_if_needed")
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
        call_kwargs = mock_handle_failure.call_args.kwargs
        assert call_kwargs["stage"] == "summary_generation"
        assert call_kwargs["category"] == "pr_creating_mcp"
        # Message is built via the server-naming formatter.
        assert "mcp-tools-py" in call_kwargs["message"]

    @patch("mcp_coder.workflows.create_pr.core._handle_create_pr_failure")
    @patch("mcp_coder.workflows.create_pr.core.check_prerequisites")
    @patch("mcp_coder.workflows.create_pr.core.generate_pr_summary")
    @patch("mcp_coder.workflows.create_pr.core._rebase_if_needed")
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
        call_kwargs = mock_handle_failure.call_args.kwargs
        assert call_kwargs["stage"] == "summary_generation"
        assert call_kwargs["category"] == "pr_creating_timeout"
        assert "timed out" in call_kwargs["message"]

    @patch("mcp_coder.workflows.create_pr.core._handle_create_pr_failure")
    @patch("mcp_coder.workflows.create_pr.core.check_prerequisites")
    @patch("mcp_coder.workflows.create_pr.core.generate_pr_summary")
    @patch("mcp_coder.workflows.create_pr.pr_ops.cleanup_repository")
    @patch("mcp_coder.workflows.create_pr.pr_ops.is_working_directory_clean")
    @patch("mcp_coder.workflows.create_pr.pr_ops.git_push")
    @patch("mcp_coder.workflows.create_pr.core._rebase_if_needed")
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
        call_kwargs = mock_handle_failure.call_args.kwargs
        assert call_kwargs["stage"] == "push"
        assert "remote rejected" in call_kwargs["message"]

    @patch("mcp_coder.workflows.create_pr.core._handle_create_pr_failure")
    @patch("mcp_coder.workflows.create_pr.core.check_prerequisites")
    @patch("mcp_coder.workflows.create_pr.core.generate_pr_summary")
    @patch("mcp_coder.workflows.create_pr.pr_ops.cleanup_repository")
    @patch("mcp_coder.workflows.create_pr.pr_ops.is_working_directory_clean")
    @patch("mcp_coder.workflows.create_pr.pr_ops.git_push")
    @patch("mcp_coder.workflows.create_pr.core.create_pull_request")
    @patch("mcp_coder.workflows.create_pr.core._rebase_if_needed")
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
        call_kwargs = mock_handle_failure.call_args.kwargs
        assert call_kwargs["stage"] == "pr_creation"
        assert "422 Validation Failed" in call_kwargs["message"]

    @patch("mcp_coder.workflows.create_pr.core._handle_create_pr_failure")
    @patch("mcp_coder.workflows.create_pr.core.check_prerequisites")
    @patch("mcp_coder.workflows.create_pr.core.generate_pr_summary")
    @patch("mcp_coder.workflows.create_pr.pr_ops.cleanup_repository")
    @patch("mcp_coder.workflows.create_pr.core._rebase_if_needed")
    def test_cleanup_failure_is_fatal(
        self,
        _mock_rebase: MagicMock,
        mock_cleanup: MagicMock,
        mock_generate: MagicMock,
        mock_prereqs: MagicMock,
        mock_handle_failure: MagicMock,
    ) -> None:
        """Test cleanup failure before push/PR is fatal (no pr_url/pr_number)."""
        mock_prereqs.return_value = True
        mock_generate.return_value = ("Title", "Body")
        mock_cleanup.return_value = False

        result = run_create_pr_workflow(Path("/test"), "claude")

        assert result == 1
        mock_handle_failure.assert_called_once()
        call_kwargs = mock_handle_failure.call_args.kwargs
        assert call_kwargs["stage"] == "cleanup"
        assert "pr_url" not in call_kwargs
        assert "pr_number" not in call_kwargs
        assert "is_cleanup_failure" not in call_kwargs

    @patch("mcp_coder.workflows.create_pr.core._handle_create_pr_failure")
    @patch("mcp_coder.workflows.create_pr.core.check_prerequisites")
    @patch("mcp_coder.workflows.create_pr.core.generate_pr_summary")
    @patch("mcp_coder.workflows.create_pr.pr_ops.cleanup_repository")
    @patch("mcp_coder.workflows.create_pr.pr_ops.is_working_directory_clean")
    @patch("mcp_coder.workflows.create_pr.pr_ops.commit_all_changes")
    @patch("mcp_coder.workflows.create_pr.core._rebase_if_needed")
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
        call_kwargs = mock_handle_failure.call_args.kwargs
        assert call_kwargs["stage"] == "cleanup"
        assert "commit hook failed" in call_kwargs["message"]
        assert "is_cleanup_failure" not in call_kwargs
        assert "pr_url" not in call_kwargs
        assert "pr_number" not in call_kwargs

    @patch(
        "mcp_coder.workflow_utils.failure_handling._branch_head",
        return_value=("feat", "abc1234"),
    )
    @patch("mcp_coder.workflow_utils.failure_handling.handle_workflow_failure")
    @patch("mcp_coder.workflows.create_pr.core._handle_create_pr_failure")
    @patch("mcp_coder.workflows.create_pr.core.check_prerequisites")
    @patch("mcp_coder.workflows.create_pr.core._rebase_if_needed")
    def test_unexpected_exception_netted_by_guard(
        self,
        _mock_rebase: MagicMock,
        mock_prereqs: MagicMock,
        mock_handle_failure: MagicMock,
        mock_workflow_failure: MagicMock,
        _mock_branch_head: MagicMock,
    ) -> None:
        """An unexpected escape is netted by run_guarded, not the seam.

        The deliberate ``_handle_create_pr_failure`` seam is bypassed on the
        net path; the guard calls ``handle_workflow_failure`` directly with the
        general ``pr_creating_failed`` label and returns 1 (the escape is
        swallowed for a non-``SystemExit`` exception).
        """
        mock_prereqs.side_effect = RuntimeError("Unexpected crash")

        result = run_create_pr_workflow(Path("/test"), "claude")

        assert result == 1
        # Net path bypasses the deliberate seam entirely.
        mock_handle_failure.assert_not_called()
        # Guard applies the general label via the shared handler.
        mock_workflow_failure.assert_called_once()
        failure = mock_workflow_failure.call_args.args[0]
        assert failure.category == "pr_creating_failed"
        comment = mock_workflow_failure.call_args.args[1]
        assert comment.splitlines()[0] == "## ❌ PR Creation Crashed"

    @patch("mcp_coder.workflows.create_pr.core._handle_create_pr_failure")
    @patch("mcp_coder.workflows.create_pr.core.check_prerequisites")
    @patch("mcp_coder.workflows.create_pr.core._rebase_if_needed")
    def test_safety_net_skipped_on_normal_failure(
        self,
        _mock_rebase: MagicMock,
        mock_prereqs: MagicMock,
        mock_handle_failure: MagicMock,
    ) -> None:
        """Test safety net does NOT fire when failure is handled normally."""
        mock_prereqs.return_value = False

        result = run_create_pr_workflow(Path("/test"), "claude")

        assert result == 1
        # Only one call - from the prerequisites failure, not safety net
        mock_handle_failure.assert_called_once()
        assert mock_handle_failure.call_args.kwargs["stage"] == "prerequisites"

    @patch("mcp_coder.workflows.create_pr.core._handle_create_pr_failure")
    @patch("mcp_coder.workflows.create_pr.core.validate_branch_issue_linkage")
    @patch("mcp_coder.workflows.create_pr.core.check_prerequisites")
    @patch("mcp_coder.workflows.create_pr.core._rebase_if_needed")
    def test_comment_posted_even_when_update_issue_labels_false(
        self,
        _mock_rebase: MagicMock,
        mock_prereqs: MagicMock,
        mock_validate: MagicMock,
        mock_handle_failure: MagicMock,
    ) -> None:
        """Test failure handler is called even when update_issue_labels=False."""
        mock_prereqs.return_value = False

        result = run_create_pr_workflow(
            Path("/test"), "claude", update_issue_labels=False
        )

        assert result == 1
        mock_handle_failure.assert_called_once()
        call_kwargs = mock_handle_failure.call_args.kwargs
        assert call_kwargs["update_issue_labels"] is False

    @patch("mcp_coder.workflows.create_pr.core._handle_create_pr_failure")
    @patch("mcp_coder.workflows.create_pr.core.validate_branch_issue_linkage")
    @patch("mcp_coder.workflows.create_pr.core.check_prerequisites")
    @patch("mcp_coder.workflows.create_pr.core._rebase_if_needed")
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
        call_kwargs = mock_handle_failure.call_args.kwargs
        assert call_kwargs["update_issue_labels"] is False
