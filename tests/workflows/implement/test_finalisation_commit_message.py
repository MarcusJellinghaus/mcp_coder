"""Tests for the commit message source used by run_finalisation."""

from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

from mcp_coder.workflows.implement.finalisation import run_finalisation


# Reusable LLMResponseDict mock value
def _make_llm_response(text: str = "LLM response text") -> dict[str, Any]:
    return {
        "text": text,
        "session_id": "test-session",
        "version": "1.0",
        "timestamp": "2025-01-01T00:00:00",
        "provider": "claude",
        "raw_response": {},
    }


class TestRunFinalisationCommitMessage:
    """Tests for the commit message run_finalisation commits with."""

    @patch("mcp_coder.workflows.implement.finalisation.push_changes")
    @patch("mcp_coder.workflows.implement.finalisation.commit_all_changes")
    @patch("mcp_coder.workflows.implement.finalisation.get_full_status")
    @patch("mcp_coder.workflows.implement.finalisation.store_session")
    @patch("mcp_coder.workflows.implement.finalisation.prompt_llm")
    @patch("mcp_coder.workflows.implement.finalisation.prepare_llm_environment")
    @patch("mcp_coder.workflows.implement.finalisation.has_incomplete_work")
    def test_run_finalisation_strips_trailers_from_file(
        self,
        mock_has_incomplete: MagicMock,
        mock_prepare_env: MagicMock,
        mock_prompt_llm: MagicMock,
        mock_store_session: MagicMock,
        mock_get_status: MagicMock,
        mock_commit: MagicMock,
        mock_push: MagicMock,
        tmp_path: Path,
    ) -> None:
        """Claude trailers are stripped from the file; body indentation is kept."""
        mock_has_incomplete.return_value = True
        mock_prepare_env.return_value = {"MCP_CODER_PROJECT_DIR": str(tmp_path)}
        mock_prompt_llm.return_value = _make_llm_response("Finalisation completed")
        mock_get_status.return_value = {
            "staged": [],
            "modified": ["some_file.py"],
            "untracked": [],
        }
        mock_commit.return_value = {"success": True, "commit_hash": "abc123"}
        mock_push.return_value = True

        pr_info_dir = tmp_path / "pr_info"
        pr_info_dir.mkdir(parents=True)
        (pr_info_dir / ".commit_message.txt").write_text(
            "feat: done\n\n  - indented item\n\n"
            "Co-Authored-By: Claude <noreply@anthropic.com>"
        )

        result = run_finalisation(tmp_path, "claude")

        assert result is True
        mock_commit.assert_called_once_with("feat: done\n\n  - indented item", tmp_path)

    @patch("mcp_coder.workflows.implement.finalisation.push_changes")
    @patch("mcp_coder.workflows.implement.finalisation.commit_all_changes")
    @patch(
        "mcp_coder.workflows.implement.finalisation.generate_commit_message_with_llm"
    )
    @patch("mcp_coder.workflows.implement.finalisation.get_full_status")
    @patch("mcp_coder.workflows.implement.finalisation.store_session")
    @patch("mcp_coder.workflows.implement.finalisation.prompt_llm")
    @patch("mcp_coder.workflows.implement.finalisation.prepare_llm_environment")
    @patch("mcp_coder.workflows.implement.finalisation.has_incomplete_work")
    def test_run_finalisation_all_trailer_file_falls_back_to_llm(
        self,
        mock_has_incomplete: MagicMock,
        mock_prepare_env: MagicMock,
        mock_prompt_llm: MagicMock,
        mock_store_session: MagicMock,
        mock_get_status: MagicMock,
        mock_generate_commit_msg: MagicMock,
        mock_commit: MagicMock,
        mock_push: MagicMock,
        tmp_path: Path,
    ) -> None:
        """A file holding only Claude trailers falls back to the LLM message."""
        mock_has_incomplete.return_value = True
        mock_prepare_env.return_value = {"MCP_CODER_PROJECT_DIR": str(tmp_path)}
        mock_prompt_llm.return_value = _make_llm_response("Finalisation completed")
        mock_get_status.return_value = {
            "staged": [],
            "modified": ["some_file.py"],
            "untracked": [],
        }
        mock_generate_commit_msg.return_value = (True, "LLM msg", None)
        mock_commit.return_value = {"success": True, "commit_hash": "abc123"}
        mock_push.return_value = True

        pr_info_dir = tmp_path / "pr_info"
        pr_info_dir.mkdir(parents=True)
        commit_msg_file = pr_info_dir / ".commit_message.txt"
        commit_msg_file.write_text("Claude-Session: https://claude.ai/code/session_abc")

        result = run_finalisation(tmp_path, "claude")

        assert result is True
        mock_generate_commit_msg.assert_called_once()
        mock_commit.assert_called_once_with("LLM msg", tmp_path)
        assert not commit_msg_file.exists()

    @patch("mcp_coder.workflows.implement.finalisation.push_changes")
    @patch("mcp_coder.workflows.implement.finalisation.commit_all_changes")
    @patch(
        "mcp_coder.workflows.implement.finalisation.generate_commit_message_with_llm"
    )
    @patch("mcp_coder.workflows.implement.finalisation.get_full_status")
    @patch("mcp_coder.workflows.implement.finalisation.store_session")
    @patch("mcp_coder.workflows.implement.finalisation.prompt_llm")
    @patch("mcp_coder.workflows.implement.finalisation.prepare_llm_environment")
    @patch("mcp_coder.workflows.implement.finalisation.has_incomplete_work")
    def test_run_finalisation_uses_llm_generated_message_when_file_missing(
        self,
        mock_has_incomplete: MagicMock,
        mock_prepare_env: MagicMock,
        mock_prompt_llm: MagicMock,
        mock_store_session: MagicMock,
        mock_get_status: MagicMock,
        mock_generate_commit_msg: MagicMock,
        mock_commit: MagicMock,
        mock_push: MagicMock,
        tmp_path: Path,
    ) -> None:
        """Test run_finalisation uses LLM-generated message when commit file missing."""
        mock_has_incomplete.return_value = True
        mock_prepare_env.return_value = {"MCP_CODER_PROJECT_DIR": str(tmp_path)}
        mock_prompt_llm.return_value = _make_llm_response("Finalisation completed")
        mock_get_status.return_value = {
            "staged": [],
            "modified": ["some_file.py"],
            "untracked": [],
        }
        # LLM generates commit message successfully
        mock_generate_commit_msg.return_value = (
            True,
            "LLM generated commit message",
            None,
        )
        mock_commit.return_value = {"success": True, "commit_hash": "abc123"}
        mock_push.return_value = True

        # Don't create commit message file - should fall back to LLM

        result = run_finalisation(tmp_path, "claude")

        assert result is True
        mock_generate_commit_msg.assert_called_once()
        mock_commit.assert_called_once_with("LLM generated commit message", tmp_path)
        mock_push.assert_called_once_with(tmp_path)

    @patch("mcp_coder.workflows.implement.finalisation.push_changes")
    @patch("mcp_coder.workflows.implement.finalisation.commit_all_changes")
    @patch(
        "mcp_coder.workflows.implement.finalisation.generate_commit_message_with_llm"
    )
    @patch("mcp_coder.workflows.implement.finalisation.get_full_status")
    @patch("mcp_coder.workflows.implement.finalisation.store_session")
    @patch("mcp_coder.workflows.implement.finalisation.prompt_llm")
    @patch("mcp_coder.workflows.implement.finalisation.prepare_llm_environment")
    @patch("mcp_coder.workflows.implement.finalisation.has_incomplete_work")
    def test_run_finalisation_uses_default_message_when_llm_fails(
        self,
        mock_has_incomplete: MagicMock,
        mock_prepare_env: MagicMock,
        mock_prompt_llm: MagicMock,
        mock_store_session: MagicMock,
        mock_get_status: MagicMock,
        mock_generate_commit_msg: MagicMock,
        mock_commit: MagicMock,
        mock_push: MagicMock,
        tmp_path: Path,
    ) -> None:
        """Test run_finalisation uses default message when both file and LLM fail."""
        mock_has_incomplete.return_value = True
        mock_prepare_env.return_value = {"MCP_CODER_PROJECT_DIR": str(tmp_path)}
        mock_prompt_llm.return_value = _make_llm_response("Finalisation completed")
        mock_get_status.return_value = {
            "staged": [],
            "modified": ["some_file.py"],
            "untracked": [],
        }
        # LLM fails to generate commit message
        mock_generate_commit_msg.return_value = (False, "", "LLM error")
        mock_commit.return_value = {"success": True, "commit_hash": "abc123"}
        mock_push.return_value = True

        # Don't create commit message file - LLM also fails - should use default

        result = run_finalisation(tmp_path, "claude")

        assert result is True
        mock_generate_commit_msg.assert_called_once()
        mock_commit.assert_called_once_with(
            "Finalisation: complete remaining tasks", tmp_path
        )
        mock_push.assert_called_once_with(tmp_path)
