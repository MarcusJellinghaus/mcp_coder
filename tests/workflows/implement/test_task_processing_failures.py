"""Tests for process_single_task failure paths."""

from pathlib import Path
from unittest.mock import MagicMock, patch

from mcp_coder.llm.claude_settings import ClaudeSettingsEnvError
from mcp_coder.llm.interface import LLMAuthError
from mcp_coder.workflows.implement.check_loop import CheckOutcome
from mcp_coder.workflows.implement.task_processing import process_single_task
from tests.logged_out_capture import AUTH_HINT, AUTH_MESSAGE
from tests.workflows.implement.test_task_processing import (
    TRACKER_ALL_DONE,
    _make_llm_response,
    _project,
)


class TestProcessSingleTaskFailures:
    """Test process_single_task failure paths."""

    def test_process_single_task_no_tasks(self, tmp_path: Path) -> None:
        """Test processing single task when no tasks available."""
        project_dir = _project(tmp_path, TRACKER_ALL_DONE)

        outcome = process_single_task(project_dir, "claude")

        assert outcome.success is False
        assert outcome.reason == "no_tasks"

    @patch("mcp_coder.workflows.implement.task_processing.get_prompt")
    def test_process_single_task_prompt_error(
        self, mock_get_prompt: MagicMock, tmp_path: Path
    ) -> None:
        """Test processing single task with prompt loading error."""
        project_dir = _project(tmp_path)
        mock_get_prompt.side_effect = Exception("Prompt error")

        outcome = process_single_task(project_dir, "claude")

        assert outcome.success is False
        assert outcome.reason == "error"

    @patch("mcp_coder.workflows.implement.task_processing.prompt_llm")
    @patch("mcp_coder.workflows.implement.task_processing.get_prompt")
    def test_process_single_task_llm_error(
        self,
        mock_get_prompt: MagicMock,
        mock_prompt_llm: MagicMock,
        tmp_path: Path,
    ) -> None:
        """Test processing single task with LLM error."""
        project_dir = _project(tmp_path)
        mock_get_prompt.return_value = "Template"
        mock_prompt_llm.side_effect = Exception("LLM error")

        outcome = process_single_task(project_dir, "claude")

        assert outcome.success is False
        assert outcome.reason == "error"

    @patch("mcp_coder.workflows.implement.task_processing.prompt_llm")
    @patch("mcp_coder.workflows.implement.task_processing.get_prompt")
    def test_llm_exception_text_becomes_detail(
        self,
        mock_get_prompt: MagicMock,
        mock_prompt_llm: MagicMock,
        tmp_path: Path,
    ) -> None:
        """A generic LLM-call exception carries its text as the outcome detail."""
        message = (
            "~/.claude/settings.json: env.VIRTUAL_ENV overrides the launcher's"
            " value - remove the key"
        )
        project_dir = _project(tmp_path)
        mock_get_prompt.return_value = "Template"
        mock_prompt_llm.side_effect = ClaudeSettingsEnvError(message)

        outcome = process_single_task(project_dir, "claude")

        assert outcome.success is False
        assert outcome.reason == "error"
        assert outcome.detail == message

    @patch("mcp_coder.workflows.implement.task_processing.prompt_llm")
    @patch("mcp_coder.workflows.implement.task_processing.get_prompt")
    def test_empty_llm_response_has_no_detail(
        self,
        mock_get_prompt: MagicMock,
        mock_prompt_llm: MagicMock,
        tmp_path: Path,
    ) -> None:
        """An empty response is an 'error' without detail (generic message upstream)."""
        project_dir = _project(tmp_path)
        mock_get_prompt.return_value = "Template"
        mock_prompt_llm.return_value = _make_llm_response("   ")

        outcome = process_single_task(project_dir, "claude")

        assert outcome.reason == "error"
        assert outcome.detail == ""

    @patch("mcp_coder.workflows.implement.task_processing.prompt_llm")
    @patch("mcp_coder.workflows.implement.task_processing.get_prompt")
    def test_process_single_task_llm_timeout(
        self,
        mock_get_prompt: MagicMock,
        mock_prompt_llm: MagicMock,
        tmp_path: Path,
    ) -> None:
        """Test processing single task returns 'timeout' on LLMTimeoutError."""
        from mcp_coder.llm.interface import LLMTimeoutError

        project_dir = _project(tmp_path)
        mock_get_prompt.return_value = "Template"
        mock_prompt_llm.side_effect = LLMTimeoutError(
            "LLM request timed out after 3600s"
        )

        outcome = process_single_task(project_dir, "claude")

        assert outcome.success is False
        assert outcome.reason == "timeout"

    @patch("mcp_coder.workflows.implement.task_processing.prompt_llm")
    @patch("mcp_coder.workflows.implement.task_processing.get_prompt")
    def test_process_single_task_llm_timeout_error(
        self,
        mock_get_prompt: MagicMock,
        mock_prompt_llm: MagicMock,
        tmp_path: Path,
    ) -> None:
        """Test that LLMTimeoutError (from any provider) is caught as timeout.

        This proves the latent bug fix: langchain timeouts now correctly
        result in 'timeout' instead of 'error'.
        """
        from mcp_coder.llm.interface import LLMTimeoutError

        project_dir = _project(tmp_path)
        mock_get_prompt.return_value = "Template"
        # Simulate langchain timeout normalized by prompt_llm
        mock_prompt_llm.side_effect = LLMTimeoutError(
            "LLM request timed out after 3600s"
        )

        outcome = process_single_task(project_dir, "claude")

        assert outcome.success is False
        assert outcome.reason == "timeout"

    @patch("mcp_coder.workflows.implement.task_processing.prompt_llm")
    @patch("mcp_coder.workflows.implement.task_processing.get_prompt")
    def test_process_single_task_mcp_unavailable(
        self,
        mock_get_prompt: MagicMock,
        mock_prompt_llm: MagicMock,
        tmp_path: Path,
    ) -> None:
        """Test processing single task returns 'mcp_unavailable' on MCP failure."""
        from mcp_coder.llm.providers.claude.claude_code_cli import (
            McpServersUnavailableError,
        )

        project_dir = _project(tmp_path)
        mock_get_prompt.return_value = "Template"
        mock_prompt_llm.side_effect = McpServersUnavailableError(
            "MCP servers unavailable",
            {"mcp-tools-py": "failed"},
        )

        outcome = process_single_task(project_dir, "claude")

        assert outcome.success is False
        assert outcome.reason == "mcp_unavailable"

    @patch("mcp_coder.workflows.implement.task_processing.prompt_llm")
    @patch("mcp_coder.workflows.implement.task_processing.get_prompt")
    def test_process_single_task_auth(
        self,
        mock_get_prompt: MagicMock,
        mock_prompt_llm: MagicMock,
        tmp_path: Path,
    ) -> None:
        """An LLMAuthError is returned as 'auth' with the error text as detail."""
        project_dir = _project(tmp_path)
        mock_get_prompt.return_value = "Template"
        mock_prompt_llm.side_effect = LLMAuthError(AUTH_MESSAGE)

        outcome = process_single_task(project_dir, "claude")

        assert outcome.success is False
        assert outcome.reason == "auth"
        assert outcome.checks_failed is False
        assert AUTH_HINT in outcome.detail

    @patch("mcp_coder.workflows.implement.task_processing.get_full_status")
    @patch("mcp_coder.workflows.implement.task_processing.store_session")
    @patch("mcp_coder.workflows.implement.task_processing.prompt_llm")
    @patch("mcp_coder.workflows.implement.task_processing.get_prompt")
    def test_process_single_task_no_changes(
        self,
        mock_get_prompt: MagicMock,
        mock_prompt_llm: MagicMock,
        mock_store_session: MagicMock,
        mock_get_status: MagicMock,
        tmp_path: Path,
    ) -> None:
        """Test processing single task when no files changed."""
        project_dir = _project(tmp_path)
        mock_get_prompt.return_value = "Template"
        mock_prompt_llm.return_value = _make_llm_response("Response")
        mock_get_status.return_value = {"staged": [], "modified": [], "untracked": []}

        outcome = process_single_task(project_dir, "claude")

        assert outcome.success is False
        assert outcome.reason == "no_changes"
        # store_session still called even with no changes
        mock_store_session.assert_called_once()
        # Should not continue to formatting/commit/push when no changes

    @patch("mcp_coder.workflows.implement.task_processing.run_formatters")
    @patch("mcp_coder.workflows.implement.task_processing.check_and_fix")
    @patch("mcp_coder.workflows.implement.task_processing.get_full_status")
    @patch("mcp_coder.workflows.implement.task_processing.store_session")
    @patch("mcp_coder.workflows.implement.task_processing.prompt_llm")
    @patch("mcp_coder.workflows.implement.task_processing.get_prompt")
    def test_process_single_task_formatters_fail(
        self,
        mock_get_prompt: MagicMock,
        mock_prompt_llm: MagicMock,
        mock_store_session: MagicMock,
        mock_get_status: MagicMock,
        mock_check_mypy: MagicMock,
        mock_run_formatters: MagicMock,
        tmp_path: Path,
    ) -> None:
        """Test processing single task when formatters fail."""
        project_dir = _project(tmp_path)
        mock_get_prompt.return_value = "Template"
        mock_prompt_llm.return_value = _make_llm_response("Response")
        mock_get_status.return_value = {
            "staged": ["file.py"],
            "modified": [],
            "untracked": [],
        }
        mock_check_mypy.return_value = CheckOutcome("clean")
        mock_run_formatters.return_value = False

        outcome = process_single_task(project_dir, "claude")

        assert outcome.success is False
        assert outcome.reason == "error"

    @patch("mcp_coder.workflows.implement.task_processing.get_full_status")
    @patch("mcp_coder.workflows.implement.task_processing.store_session")
    @patch("mcp_coder.workflows.implement.task_processing.prompt_llm")
    @patch("mcp_coder.workflows.implement.task_processing.get_prompt")
    def test_store_session_failure_does_not_fail_task(
        self,
        mock_get_prompt: MagicMock,
        mock_prompt_llm: MagicMock,
        mock_store_session: MagicMock,
        mock_get_status: MagicMock,
        tmp_path: Path,
    ) -> None:
        """A store_session exception is logged and the attempt carries on."""
        project_dir = _project(tmp_path)
        mock_get_prompt.return_value = "Template"
        mock_prompt_llm.return_value = _make_llm_response("Response")
        mock_store_session.side_effect = OSError("disk full")
        mock_get_status.return_value = {"staged": [], "modified": [], "untracked": []}

        outcome = process_single_task(project_dir, "claude")

        assert outcome.reason == "no_changes"
        mock_get_status.assert_called_once()

    @patch("mcp_coder.workflows.implement.task_processing.push_changes")
    @patch("mcp_coder.workflows.implement.task_processing.commit_changes")
    @patch("mcp_coder.workflows.implement.task_processing.run_formatters")
    @patch("mcp_coder.workflows.implement.task_processing.check_and_fix")
    @patch("mcp_coder.workflows.implement.task_processing.get_full_status")
    @patch("mcp_coder.workflows.implement.task_processing.store_session")
    @patch("mcp_coder.workflows.implement.task_processing.prompt_llm")
    @patch("mcp_coder.workflows.implement.task_processing.get_prompt")
    def test_commit_failure_is_error_without_push(
        self,
        mock_get_prompt: MagicMock,
        mock_prompt_llm: MagicMock,
        mock_store_session: MagicMock,
        mock_get_status: MagicMock,
        mock_check: MagicMock,
        mock_run_formatters: MagicMock,
        mock_commit: MagicMock,
        mock_push: MagicMock,
        tmp_path: Path,
    ) -> None:
        """A failed commit returns 'error' and nothing is pushed."""
        project_dir = _project(tmp_path)
        mock_get_prompt.return_value = "Template"
        mock_prompt_llm.return_value = _make_llm_response("Response")
        mock_get_status.return_value = {
            "staged": ["file.py"],
            "modified": [],
            "untracked": [],
        }
        mock_check.return_value = CheckOutcome("clean")
        mock_run_formatters.return_value = True
        mock_commit.return_value = False

        outcome = process_single_task(project_dir, "claude")

        assert outcome.success is False
        assert outcome.reason == "error"
        assert outcome.checks_failed is False
        mock_push.assert_not_called()

    @patch("mcp_coder.workflows.implement.task_processing._count_incomplete_tasks")
    @patch("mcp_coder.workflows.implement.task_processing.push_changes")
    @patch("mcp_coder.workflows.implement.task_processing.commit_changes")
    @patch("mcp_coder.workflows.implement.task_processing.run_formatters")
    @patch("mcp_coder.workflows.implement.task_processing.check_and_fix")
    @patch("mcp_coder.workflows.implement.task_processing.get_full_status")
    @patch("mcp_coder.workflows.implement.task_processing.store_session")
    @patch("mcp_coder.workflows.implement.task_processing.prompt_llm")
    @patch("mcp_coder.workflows.implement.task_processing.get_prompt")
    def test_push_failure_is_error_before_progress_gate(
        self,
        mock_get_prompt: MagicMock,
        mock_prompt_llm: MagicMock,
        mock_store_session: MagicMock,
        mock_get_status: MagicMock,
        mock_check: MagicMock,
        mock_run_formatters: MagicMock,
        mock_commit: MagicMock,
        mock_push: MagicMock,
        mock_count: MagicMock,
        tmp_path: Path,
    ) -> None:
        """A failed push returns 'error' and the progress gate is not read."""
        project_dir = _project(tmp_path)
        mock_get_prompt.return_value = "Template"
        mock_prompt_llm.return_value = _make_llm_response("Response")
        mock_get_status.return_value = {
            "staged": ["file.py"],
            "modified": [],
            "untracked": [],
        }
        mock_check.return_value = CheckOutcome("clean")
        mock_run_formatters.return_value = True
        mock_commit.return_value = True
        mock_push.return_value = False

        outcome = process_single_task(project_dir, "claude")

        assert outcome.success is False
        assert outcome.reason == "error"
        mock_count.assert_not_called()
