"""Tests for commit operations utilities."""

from pathlib import Path
from unittest.mock import Mock, patch

from mcp_coder.workflow_utils.commit_operations import (
    generate_commit_message_with_llm,
)


class TestGenerateCommitMessageWithLLM:
    """Tests for generate_commit_message_with_llm function."""

    @patch("mcp_coder.workflow_utils.commit_operations.prepare_llm_environment")
    @patch("mcp_coder.workflow_utils.commit_operations.stage_all_changes")
    @patch("mcp_coder.workflow_utils.commit_operations.get_git_diff_for_commit")
    @patch("mcp_coder.workflow_utils.commit_operations.get_prompt")
    @patch("mcp_coder.workflow_utils.commit_operations.prompt_llm")
    def test_generate_commit_message_success(
        self,
        mock_prompt_llm: Mock,
        mock_get_prompt: Mock,
        mock_get_diff: Mock,
        mock_stage: Mock,
        mock_prepare_env: Mock,
    ) -> None:
        """Test successful LLM commit message generation."""
        # Setup mocks
        mock_prepare_env.return_value = {"MCP_CODER_PROJECT_DIR": "/test/repo"}
        mock_stage.return_value = True
        mock_get_diff.return_value = "diff --git a/file.py b/file.py\n+new line"
        mock_get_prompt.return_value = "Generate commit message"
        mock_prompt_llm.return_value = {
            "text": "feat: add new feature\n\n🤖 Generated with [Claude Code](https://claude.com/claude-code)\n\nCo-Authored-By: Claude <noreply@anthropic.com>",
            "session_id": None,
            "provider": "claude",
            "version": None,
            "timestamp": None,
            "raw_response": None,
        }

        project_dir = Path("/test/repo")

        success, message, error = generate_commit_message_with_llm(
            project_dir, "claude"
        )

        assert success is True
        assert message == "feat: add new feature"
        assert error is None

        # Verify calls
        mock_prepare_env.assert_called_once_with(project_dir)
        mock_stage.assert_called_once_with(project_dir)
        mock_get_diff.assert_called_once_with(project_dir)
        mock_prompt_llm.assert_called_once()
        # Verify env_vars was passed to prompt_llm
        call_kwargs = mock_prompt_llm.call_args[1]
        assert call_kwargs["env_vars"] == {"MCP_CODER_PROJECT_DIR": "/test/repo"}

    @patch("mcp_coder.workflow_utils.commit_operations.prepare_llm_environment")
    @patch("mcp_coder.workflow_utils.commit_operations.stage_all_changes")
    @patch("mcp_coder.workflow_utils.commit_operations.get_git_diff_for_commit")
    @patch("mcp_coder.workflow_utils.commit_operations.get_prompt")
    @patch("mcp_coder.workflow_utils.commit_operations.prompt_llm")
    def test_generate_commit_message_with_custom_provider(
        self,
        mock_prompt_llm: Mock,
        mock_get_prompt: Mock,
        mock_get_diff: Mock,
        mock_stage: Mock,
        mock_prepare_env: Mock,
    ) -> None:
        """Test LLM commit message generation with custom provider."""
        # Setup mocks
        mock_prepare_env.return_value = {"MCP_CODER_PROJECT_DIR": "/test/repo"}
        mock_stage.return_value = True
        mock_get_diff.return_value = "diff --git a/file.py b/file.py\n+new line"
        mock_get_prompt.return_value = "Generate commit message"
        mock_prompt_llm.return_value = {
            "text": "feat: add new feature\n\n🤖 Generated with [Claude Code](https://claude.com/claude-code)\n\nCo-Authored-By: Claude <noreply@anthropic.com>",
            "session_id": None,
            "provider": "claude",
            "version": None,
            "timestamp": None,
            "raw_response": None,
        }

        project_dir = Path("/test/repo")

        success, message, error = generate_commit_message_with_llm(
            project_dir, provider="claude"
        )

        assert success is True
        assert message == "feat: add new feature"
        assert error is None

        # Verify prompt_llm was called with correct provider
        mock_prompt_llm.assert_called_once()
        call_args = mock_prompt_llm.call_args
        assert call_args[1]["provider"] == "claude"

    @patch("mcp_coder.workflow_utils.commit_operations.prepare_llm_environment")
    @patch("mcp_coder.workflow_utils.commit_operations.stage_all_changes")
    @patch("mcp_coder.workflow_utils.commit_operations.get_git_diff_for_commit")
    @patch("mcp_coder.workflow_utils.commit_operations.get_prompt")
    @patch("mcp_coder.workflow_utils.commit_operations.prompt_llm")
    def test_generate_commit_message_forwards_session_params(
        self,
        mock_prompt_llm: Mock,
        mock_get_prompt: Mock,
        mock_get_diff: Mock,
        mock_stage: Mock,
        mock_prepare_env: Mock,
    ) -> None:
        """Test mcp_config/settings_file/project_dir are forwarded to prompt_llm."""
        mock_prepare_env.return_value = {"MCP_CODER_PROJECT_DIR": "/test/repo"}
        mock_stage.return_value = True
        mock_get_diff.return_value = "diff --git a/file.py b/file.py\n+new line"
        mock_get_prompt.return_value = "Generate commit message"
        mock_prompt_llm.return_value = {
            "text": "feat: add new feature",
            "session_id": None,
            "provider": "claude",
            "version": None,
            "timestamp": None,
            "raw_response": None,
        }

        project_dir = Path("/test/repo")

        success, message, error = generate_commit_message_with_llm(
            project_dir,
            "claude",
            mcp_config="cfg.json",
            settings_file="s.json",
        )

        assert success is True
        assert message == "feat: add new feature"
        assert error is None

        mock_prompt_llm.assert_called_once()
        call_kwargs = mock_prompt_llm.call_args.kwargs
        assert call_kwargs["project_dir"] == str(project_dir)
        assert call_kwargs["mcp_config"] == "cfg.json"
        assert call_kwargs["settings_file"] == "s.json"
        assert call_kwargs["step_name"] == "commit_message"

    @patch("mcp_coder.workflow_utils.commit_operations.prepare_llm_environment")
    @patch("mcp_coder.workflow_utils.commit_operations.stage_all_changes")
    def test_generate_commit_message_stage_failure(
        self, mock_stage: Mock, mock_prepare_env: Mock
    ) -> None:
        """Test LLM generation with staging failure."""
        mock_prepare_env.return_value = {"MCP_CODER_PROJECT_DIR": "/test/repo"}
        mock_stage.return_value = False

        project_dir = Path("/test/repo")

        success, message, error = generate_commit_message_with_llm(
            project_dir, "claude"
        )

        assert success is False
        assert message == ""
        error_str: str = error or ""
        assert "Failed to stage changes in repository" in error_str
        assert "write permissions" in error_str

    @patch("mcp_coder.workflow_utils.commit_operations.prepare_llm_environment")
    @patch("mcp_coder.workflow_utils.commit_operations.stage_all_changes")
    def test_generate_commit_message_stage_exception(
        self, mock_stage: Mock, mock_prepare_env: Mock
    ) -> None:
        """Test staging operation exception handling."""
        mock_prepare_env.return_value = {"MCP_CODER_PROJECT_DIR": "/test/repo"}
        mock_stage.side_effect = Exception("Permission denied")

        project_dir = Path("/test/repo")
        success, message, error = generate_commit_message_with_llm(
            project_dir, "claude"
        )

        assert success is False
        assert message == ""
        error_str: str = error or ""
        assert "Error staging changes" in error_str
        assert "Permission denied" in error_str
        assert "git repository is accessible" in error_str

    @patch("mcp_coder.workflow_utils.commit_operations.prepare_llm_environment")
    @patch("mcp_coder.workflow_utils.commit_operations.stage_all_changes")
    @patch("mcp_coder.workflow_utils.commit_operations.get_git_diff_for_commit")
    def test_generate_commit_message_no_changes(
        self, mock_get_diff: Mock, mock_stage: Mock, mock_prepare_env: Mock
    ) -> None:
        """Test LLM generation with no changes."""
        mock_prepare_env.return_value = {"MCP_CODER_PROJECT_DIR": "/test/repo"}
        mock_stage.return_value = True
        mock_get_diff.return_value = ""

        project_dir = Path("/test/repo")

        success, message, error = generate_commit_message_with_llm(
            project_dir, "claude"
        )

        assert success is False
        assert message == ""
        error_str: str = error or ""
        assert "No changes to commit" in error_str
        assert "modified, added, or deleted files" in error_str

    @patch("mcp_coder.workflow_utils.commit_operations.prepare_llm_environment")
    @patch("mcp_coder.workflow_utils.commit_operations.stage_all_changes")
    @patch("mcp_coder.workflow_utils.commit_operations.get_git_diff_for_commit")
    def test_generate_commit_message_git_diff_none(
        self, mock_get_diff: Mock, mock_stage: Mock, mock_prepare_env: Mock
    ) -> None:
        """Test git diff returning None."""
        mock_prepare_env.return_value = {"MCP_CODER_PROJECT_DIR": "/test/repo"}
        mock_stage.return_value = True
        mock_get_diff.return_value = None

        project_dir = Path("/test/repo")
        success, message, error = generate_commit_message_with_llm(
            project_dir, "claude"
        )

        assert success is False
        assert message == ""
        error_str: str = error or ""
        assert "Failed to retrieve git diff" in error_str
        assert "invalid state" in error_str

    @patch("mcp_coder.workflow_utils.commit_operations.prepare_llm_environment")
    @patch("mcp_coder.workflow_utils.commit_operations.stage_all_changes")
    @patch("mcp_coder.workflow_utils.commit_operations.get_git_diff_for_commit")
    def test_generate_commit_message_git_diff_exception(
        self, mock_get_diff: Mock, mock_stage: Mock, mock_prepare_env: Mock
    ) -> None:
        """Test git diff operation exception handling."""
        mock_prepare_env.return_value = {"MCP_CODER_PROJECT_DIR": "/test/repo"}
        mock_stage.return_value = True
        mock_get_diff.side_effect = Exception("Git command failed")

        project_dir = Path("/test/repo")
        success, message, error = generate_commit_message_with_llm(
            project_dir, "claude"
        )

        assert success is False
        assert message == ""
        error_str: str = error or ""
        assert "Error retrieving git diff" in error_str
        assert "Git command failed" in error_str
