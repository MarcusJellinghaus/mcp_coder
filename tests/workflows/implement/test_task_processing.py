"""Tests for implement workflow task processing."""

from collections.abc import Iterator
from pathlib import Path
from unittest.mock import ANY, MagicMock, patch

import pytest

from mcp_coder.llm.claude_settings import ClaudeSettingsEnvError
from mcp_coder.llm.interface import LLMAuthError
from mcp_coder.workflows.implement.check_loop import CheckOutcome
from mcp_coder.workflows.implement.task_processing import (
    RETRY_REMINDER,
    TaskOutcome,
    _cleanup_commit_message_file,
    process_single_task,
    process_task_with_retry,
)
from tests.logged_out_capture import AUTH_HINT, AUTH_MESSAGE

# Step 1 done, step 2 open, three steps: the current step is 2 of 3
TRACKER_STEP_2_OF_3 = """# Task Status Tracker

## Tasks

### Step 1: Setup

- [x] Create test file
- [x] Prepare git commit message

### Step 2: Feature

- [ ] Implement feature X
- [ ] Prepare git commit message

### Step 3: Docs

- [ ] Write docs

## Pull Request

- [ ] PR review
"""

# An open sub-task directly under ## Tasks, no ### Step N: header
TRACKER_NO_STEP = """# Task Status Tracker

## Tasks

- [ ] Create test file

## Pull Request

- [ ] PR review
"""

TRACKER_ALL_DONE = """# Task Status Tracker

## Tasks

### Step 1: Setup

- [x] Create test file

## Pull Request

- [ ] PR review
"""


def _project(tmp_path: Path, tracker: str = TRACKER_STEP_2_OF_3) -> Path:
    """Write ``tracker`` to ``tmp_path/pr_info/TASK_TRACKER.md``; return tmp_path."""
    pr_info = tmp_path / "pr_info"
    pr_info.mkdir(exist_ok=True)
    (pr_info / "TASK_TRACKER.md").write_text(tracker, encoding="utf-8")
    return tmp_path


def _make_llm_response(text: str = "LLM response") -> dict[str, object]:
    """Create a minimal LLMResponseDict-compatible dict for mocking."""
    return {
        "version": "1.0",
        "timestamp": "2025-10-01T10:30:00",
        "text": text,
        "session_id": "test-session-id",
        "provider": "claude",
        "raw_response": {},
    }


def _step_name(mock_store_session: MagicMock) -> object:
    """Return the step_name passed to the single store_session call."""
    mock_store_session.assert_called_once()
    call = mock_store_session.call_args
    return call.kwargs.get("step_name") or (
        call.args[3] if len(call.args) >= 4 else None
    )


@pytest.fixture(autouse=True)
def _tracker_count_always_decreases(request: pytest.FixtureRequest) -> Iterator[None]:
    """Make the progress-gate after-read look like progress unless opted out.

    The before-count is len() of the tracker's task list, which is never empty
    past the no_tasks exit, so an after-count of 0 is always a decrease.
    """
    if request.node.get_closest_marker("real_tracker_count"):
        yield
        return
    with patch(
        "mcp_coder.workflows.implement.task_processing._count_incomplete_tasks",
        return_value=0,
    ):
        yield


class TestCommitMessageFile:
    """Test commit message file handling."""

    def test_cleanup_removes_existing_file(self, tmp_path: Path) -> None:
        """Test that cleanup removes existing commit message file."""
        # Create the file
        pr_info = tmp_path / "pr_info"
        pr_info.mkdir()
        commit_file = pr_info / ".commit_message.txt"
        commit_file.write_text("old message")

        # Call cleanup
        _cleanup_commit_message_file(tmp_path)

        assert not commit_file.exists()

    def test_cleanup_handles_missing_file(self, tmp_path: Path) -> None:
        """Test that cleanup handles missing file gracefully."""
        # Should not raise
        _cleanup_commit_message_file(tmp_path)


class TestProcessSingleTask:
    """Test process_single_task function."""

    @patch("mcp_coder.workflows.implement.task_processing.push_changes")
    @patch("mcp_coder.workflows.implement.task_processing.commit_changes")
    @patch("mcp_coder.workflows.implement.task_processing.run_formatters")
    @patch("mcp_coder.workflows.implement.task_processing.check_and_fix")
    @patch("mcp_coder.workflows.implement.task_processing.get_full_status")
    @patch("mcp_coder.workflows.implement.task_processing.store_session")
    @patch("mcp_coder.workflows.implement.task_processing.prompt_llm")
    @patch("mcp_coder.workflows.implement.task_processing.get_prompt")
    def test_process_single_task_success(
        self,
        mock_get_prompt: MagicMock,
        mock_prompt_llm: MagicMock,
        mock_store_session: MagicMock,
        mock_get_status: MagicMock,
        mock_check_mypy: MagicMock,
        mock_run_formatters: MagicMock,
        mock_commit: MagicMock,
        mock_push: MagicMock,
        tmp_path: Path,
    ) -> None:
        """Test processing single task successfully."""
        project_dir = _project(tmp_path)
        mock_get_prompt.return_value = "Implementation template"
        mock_prompt_llm.return_value = _make_llm_response("LLM response")
        mock_get_status.return_value = {
            "staged": ["file1.py"],
            "modified": [],
            "untracked": [],
        }
        mock_check_mypy.return_value = CheckOutcome("clean")
        mock_run_formatters.return_value = True
        mock_commit.return_value = True
        mock_push.return_value = True

        outcome = process_single_task(project_dir, "claude")

        assert outcome.success is True
        assert outcome.reason == "completed"

        # Verify all steps were called
        mock_get_prompt.assert_called_once()
        mock_prompt_llm.assert_called_once()
        mock_get_status.assert_called_once()
        mock_check_mypy.assert_called_once()
        mock_run_formatters.assert_called_once()
        mock_commit.assert_called_once()
        mock_push.assert_called_once()

        call_kwargs = mock_store_session.call_args
        assert _step_name(mock_store_session) == "step_2"
        assert "implement_sessions" in (
            call_kwargs.kwargs.get("store_path", "")
            or (call_kwargs.args[2] if len(call_kwargs.args) >= 3 else "")
        )

    @patch("mcp_coder.workflows.implement.task_processing.push_changes")
    @patch("mcp_coder.workflows.implement.task_processing.commit_changes")
    @patch("mcp_coder.workflows.implement.task_processing.run_formatters")
    @patch("mcp_coder.workflows.implement.task_processing.check_and_fix")
    @patch("mcp_coder.workflows.implement.task_processing.get_full_status")
    @patch("mcp_coder.workflows.implement.task_processing.store_session")
    @patch("mcp_coder.workflows.implement.task_processing.prompt_llm")
    @patch("mcp_coder.workflows.implement.task_processing.get_prompt")
    def test_step_from_tracker_labels_commit_session_and_checks(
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
        """Step 2 of 3 feeds the commit label, the session name and the checks."""
        project_dir = _project(tmp_path, TRACKER_STEP_2_OF_3)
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
        mock_push.return_value = True

        outcome = process_single_task(project_dir, "claude")

        assert outcome.reason == "completed"
        assert mock_commit.call_args.kwargs["label"] == "Implement step 2/3"
        assert _step_name(mock_store_session) == "step_2"
        assert mock_check.call_args.args[1] == 2

    @patch("mcp_coder.workflows.implement.task_processing.push_changes")
    @patch("mcp_coder.workflows.implement.task_processing.commit_changes")
    @patch("mcp_coder.workflows.implement.task_processing.run_formatters")
    @patch("mcp_coder.workflows.implement.task_processing.check_and_fix")
    @patch("mcp_coder.workflows.implement.task_processing.get_full_status")
    @patch("mcp_coder.workflows.implement.task_processing.store_session")
    @patch("mcp_coder.workflows.implement.task_processing.prompt_llm")
    @patch("mcp_coder.workflows.implement.task_processing.get_prompt")
    def test_no_step_found_uses_plain_label_and_step_1(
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
        """Without a ### Step N: header the label is bare and the step falls back to 1."""
        project_dir = _project(tmp_path, TRACKER_NO_STEP)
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
        mock_push.return_value = True

        outcome = process_single_task(project_dir, "claude")

        assert outcome.reason == "completed"
        assert mock_commit.call_args.kwargs["label"] == "Implement"
        assert _step_name(mock_store_session) == "step_1"
        assert mock_check.call_args.args[1] == 1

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

    @patch("mcp_coder.workflows.implement.task_processing.store_session")
    @patch("mcp_coder.workflows.implement.task_processing.prompt_llm")
    @patch("mcp_coder.workflows.implement.task_processing.get_prompt")
    def test_process_single_task_attempt_appends_reminder(
        self,
        mock_get_prompt: MagicMock,
        mock_prompt_llm: MagicMock,
        mock_store_session: MagicMock,
        tmp_path: Path,
    ) -> None:
        """When attempt=2, the prompt passed to prompt_llm contains the retry reminder."""
        project_dir = _project(tmp_path)
        mock_get_prompt.return_value = "Template"
        mock_prompt_llm.return_value = _make_llm_response("Response")

        # Let prompt_llm succeed, then stop the run at get_full_status
        with patch(
            "mcp_coder.workflows.implement.task_processing.get_full_status",
            side_effect=Exception("stop here"),
        ):
            process_single_task(project_dir, "claude", attempt=2)

        # Verify the prompt passed to prompt_llm contains the reminder
        call_args = mock_prompt_llm.call_args
        prompt_sent = call_args[0][0] if call_args[0] else call_args[1]["prompt"]
        assert RETRY_REMINDER in prompt_sent

    @patch("mcp_coder.workflows.implement.task_processing.store_session")
    @patch("mcp_coder.workflows.implement.task_processing.prompt_llm")
    @patch("mcp_coder.workflows.implement.task_processing.get_prompt")
    def test_process_single_task_attempt_1_no_reminder(
        self,
        mock_get_prompt: MagicMock,
        mock_prompt_llm: MagicMock,
        mock_store_session: MagicMock,
        tmp_path: Path,
    ) -> None:
        """When attempt=1 (default), the prompt does NOT contain the retry reminder."""
        project_dir = _project(tmp_path)
        mock_get_prompt.return_value = "Template"
        mock_prompt_llm.return_value = _make_llm_response("Response")

        with patch(
            "mcp_coder.workflows.implement.task_processing.get_full_status",
            side_effect=Exception("stop here"),
        ):
            process_single_task(project_dir, "claude", attempt=1)

        # Verify the prompt does NOT contain the reminder
        call_args = mock_prompt_llm.call_args
        prompt_sent = call_args[0][0] if call_args[0] else call_args[1]["prompt"]
        assert RETRY_REMINDER not in prompt_sent


class TestProcessSingleTaskGating:
    """Test formatter gating in process_single_task."""

    @patch("mcp_coder.workflows.implement.task_processing.push_changes")
    @patch("mcp_coder.workflows.implement.task_processing.commit_changes")
    @patch("mcp_coder.workflows.implement.task_processing.run_formatters")
    @patch("mcp_coder.workflows.implement.task_processing.check_and_fix")
    @patch("mcp_coder.workflows.implement.task_processing.get_full_status")
    @patch("mcp_coder.workflows.implement.task_processing.store_session")
    @patch("mcp_coder.workflows.implement.task_processing.prompt_llm")
    @patch("mcp_coder.workflows.implement.task_processing.get_prompt")
    def test_process_single_task_always_calls_run_formatters(
        self,
        mock_get_prompt: MagicMock,
        mock_prompt_llm: MagicMock,
        mock_store_session: MagicMock,
        mock_get_status: MagicMock,
        mock_check_mypy: MagicMock,
        mock_run_formatters: MagicMock,
        mock_commit: MagicMock,
        mock_push: MagicMock,
        tmp_path: Path,
    ) -> None:
        """run_formatters owns the format_code gate, so it is always called."""
        project_dir = _project(tmp_path)
        mock_get_prompt.return_value = "Template"
        mock_prompt_llm.return_value = _make_llm_response("Response")
        mock_get_status.return_value = {
            "staged": ["file.py"],
            "modified": [],
            "untracked": [],
        }
        mock_check_mypy.return_value = CheckOutcome("clean")
        mock_run_formatters.return_value = True
        mock_commit.return_value = True
        mock_push.return_value = True

        outcome = process_single_task(project_dir, "claude")

        assert outcome.success is True
        assert outcome.reason == "completed"
        mock_run_formatters.assert_called_once_with(project_dir)

    @patch("mcp_coder.workflows.implement.task_processing.process_single_task")
    def test_process_task_with_retry_forwards_config_params(
        self, mock_process: MagicMock
    ) -> None:
        """Verify process_task_with_retry forwards no config booleans."""
        mock_process.return_value = TaskOutcome(True, "completed")

        process_task_with_retry(Path("/test/project"), "claude")

        mock_process.assert_called_once()
        call_kwargs = mock_process.call_args
        assert "format_code" not in call_kwargs.kwargs
        assert "check_type_hints" not in call_kwargs.kwargs


class TestIntegration:
    """Integration tests for task processing workflow."""

    @patch("mcp_coder.workflows.implement.task_processing.push_changes")
    @patch("mcp_coder.workflows.implement.task_processing.commit_changes")
    @patch("mcp_coder.workflows.implement.task_processing.run_formatters")
    @patch("mcp_coder.workflows.implement.task_processing.check_and_fix")
    @patch("mcp_coder.workflows.implement.task_processing.get_full_status")
    @patch("mcp_coder.workflows.implement.task_processing.store_session")
    @patch("mcp_coder.workflows.implement.task_processing.prompt_llm")
    @patch("mcp_coder.workflows.implement.task_processing.get_prompt")
    @patch("mcp_coder.workflows.implement.task_processing.prepare_llm_environment")
    def test_full_task_processing_workflow(
        self,
        mock_prepare_env: MagicMock,
        mock_get_prompt: MagicMock,
        mock_prompt_llm: MagicMock,
        mock_store_session: MagicMock,
        mock_get_status: MagicMock,
        mock_check_mypy: MagicMock,
        mock_run_formatters: MagicMock,
        mock_commit: MagicMock,
        mock_push: MagicMock,
        tmp_path: Path,
    ) -> None:
        """Test complete task processing workflow end-to-end."""
        project_dir = _project(tmp_path, TRACKER_STEP_2_OF_3)

        # Setup successful workflow
        mock_prepare_env.return_value = {
            "MCP_CODER_PROJECT_DIR": "C:\\test\\project",
            "MCP_CODER_VENV_DIR": "C:\\Users\\Marcus\\Documents\\GitHub\\mcp_coder\\.venv",
        }
        mock_get_prompt.return_value = "Implementation Prompt: [task_info]"
        mock_prompt_llm.return_value = _make_llm_response("I'll implement feature X...")
        mock_get_status.return_value = {
            "staged": [],
            "modified": ["src/feature.py"],
            "untracked": ["tests/test_feature.py"],
        }
        mock_check_mypy.return_value = CheckOutcome("clean")
        mock_run_formatters.return_value = True
        mock_commit.return_value = True
        mock_push.return_value = True

        # Execute workflow
        outcome = process_single_task(project_dir, "claude")

        # Verify success
        assert outcome.success is True
        assert outcome.reason == "completed"

        mock_get_prompt.assert_called_once()

        # Verify LLM call with correct prompt
        expected_prompt = """Implementation Prompt: [task_info]

Current task from TASK_TRACKER.md: Implement feature X

Please implement this task step by step."""
        mock_prompt_llm.assert_called_once_with(
            expected_prompt,
            provider="claude",
            timeout=600,
            env_vars=ANY,
            project_dir=ANY,
            mcp_config=None,
            settings_file=None,
            branch_name=ANY,
            bash_grants=[],
            step_name="step_2",
        )

        # Verify store_session called with step_name="step_2" and implement_sessions path
        call_kwargs = mock_store_session.call_args
        assert _step_name(mock_store_session) == "step_2"
        store_path = call_kwargs.kwargs.get("store_path") or (
            call_kwargs.args[2] if len(call_kwargs.args) >= 3 else ""
        )
        assert "implement_sessions" in store_path

        # Verify processing steps
        mock_get_status.assert_called_once_with(project_dir)
        mock_check_mypy.assert_called_once_with(
            project_dir,
            2,
            "claude",
            ANY,
            None,
            None,
            entry="implement_task",
        )
        mock_run_formatters.assert_called_once_with(project_dir)
        mock_commit.assert_called_once_with(
            project_dir,
            "claude",
            mcp_config=None,
            settings_file=None,
            label="Implement step 2/3",
        )
        mock_push.assert_called_once_with(project_dir)
