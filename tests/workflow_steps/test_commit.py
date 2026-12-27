"""Tests for workflow_steps commit/push steps."""

from collections.abc import Iterator
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.workflow_steps.commit import (
    FALLBACK_COMMIT_MESSAGE,
    commit_changes,
    push_changes,
)
from mcp_coder.workflow_steps.constants import WORKFLOW_PUSH_ATTEMPTS


class TestCommitChanges:
    """Test commit_changes function."""

    @pytest.fixture(autouse=True)
    def _dirty_status(self) -> Iterator[MagicMock]:
        """Report a dirty tree so these tests exercise the commit path.

        Their project dirs are not git repos; without this the status read
        fails and every test would take the failure path by accident.
        """
        with patch(
            "mcp_coder.workflow_steps.commit.get_working_tree_status",
            return_value={
                "success": True,
                "error": None,
                "returncode": 0,
                "stderr": "",
                "clean": False,
                "staged": [],
                "modified": ["a.py"],
                "untracked": [],
            },
        ) as mock_status:
            yield mock_status

    @patch("mcp_coder.workflow_steps.commit.commit_all_changes")
    @patch("mcp_coder.workflow_steps.commit.generate_commit_message_with_llm")
    def test_commit_changes_uses_file_when_present(
        self, mock_generate_message: MagicMock, mock_commit: MagicMock, tmp_path: Path
    ) -> None:
        """Test commit_changes uses prepared file instead of LLM."""
        # Create commit message file
        pr_info = tmp_path / "pr_info"
        pr_info.mkdir()
        commit_file = pr_info / ".commit_message.txt"
        commit_file.write_text("feat: prepared message\n\nBody text here.")

        mock_commit.return_value = {
            "success": True,
            "commit_hash": "abc123",
            "error": None,
        }

        result = commit_changes(tmp_path)

        assert result is True
        # LLM should NOT be called
        mock_generate_message.assert_not_called()
        # File should be deleted
        assert not commit_file.exists()
        # Commit should use the prepared message
        mock_commit.assert_called_once()
        call_args = mock_commit.call_args[0]
        assert "feat: prepared message" in call_args[0]

    @patch("mcp_coder.workflow_steps.commit.commit_all_changes")
    @patch("mcp_coder.workflow_steps.commit.generate_commit_message_with_llm")
    def test_commit_changes_strips_trailers_from_file(
        self, mock_generate_message: MagicMock, mock_commit: MagicMock, tmp_path: Path
    ) -> None:
        """Claude trailers in the prepared file never reach the commit."""
        pr_info = tmp_path / "pr_info"
        pr_info.mkdir()
        (pr_info / ".commit_message.txt").write_text(
            "feat: prepared\n\nBody.\n\n"
            "Co-Authored-By: Claude Opus 4.5 <noreply@anthropic.com>\n"
            "Claude-Session: https://claude.ai/code/session_abc"
        )
        mock_commit.return_value = {
            "success": True,
            "commit_hash": "abc123",
            "error": None,
        }

        result = commit_changes(tmp_path)

        assert result is True
        mock_generate_message.assert_not_called()
        mock_commit.assert_called_once_with("feat: prepared\n\nBody.", tmp_path)

    @patch("mcp_coder.workflow_steps.commit.commit_all_changes")
    @patch("mcp_coder.workflow_steps.commit.generate_commit_message_with_llm")
    def test_commit_changes_all_trailer_file_falls_back_to_llm(
        self, mock_generate_message: MagicMock, mock_commit: MagicMock, tmp_path: Path
    ) -> None:
        """A prepared file holding only Claude trailers falls back to the LLM."""
        pr_info = tmp_path / "pr_info"
        pr_info.mkdir()
        (pr_info / ".commit_message.txt").write_text(
            "Co-Authored-By: Claude <noreply@anthropic.com>"
        )
        mock_generate_message.return_value = (True, "feat: llm message", None)
        mock_commit.return_value = {
            "success": True,
            "commit_hash": "abc123",
            "error": None,
        }

        result = commit_changes(tmp_path)

        assert result is True
        mock_generate_message.assert_called_once()
        mock_commit.assert_called_once_with("feat: llm message", tmp_path)

    @patch("mcp_coder.workflow_steps.commit.commit_all_changes")
    @patch("mcp_coder.workflow_steps.commit.generate_commit_message_with_llm")
    def test_commit_changes_falls_back_to_llm_when_no_file(
        self, mock_generate_message: MagicMock, mock_commit: MagicMock, tmp_path: Path
    ) -> None:
        """Test commit_changes falls back to LLM when file doesn't exist."""
        mock_generate_message.return_value = (True, "feat: llm message", None)
        mock_commit.return_value = {
            "success": True,
            "commit_hash": "abc123",
            "error": None,
        }

        result = commit_changes(tmp_path)

        assert result is True
        mock_generate_message.assert_called_once()

    @patch("mcp_coder.workflow_steps.commit.commit_all_changes")
    @patch("mcp_coder.workflow_steps.commit.generate_commit_message_with_llm")
    def test_commit_changes_deletes_empty_file_and_falls_back_to_llm(
        self, mock_generate_message: MagicMock, mock_commit: MagicMock, tmp_path: Path
    ) -> None:
        """Test commit_changes deletes empty file and falls back to LLM."""
        # Create empty commit message file
        pr_info = tmp_path / "pr_info"
        pr_info.mkdir()
        commit_file = pr_info / ".commit_message.txt"
        commit_file.write_text("   \n  ")  # Whitespace only

        mock_generate_message.return_value = (True, "feat: llm message", None)
        mock_commit.return_value = {
            "success": True,
            "commit_hash": "abc123",
            "error": None,
        }

        result = commit_changes(tmp_path)

        assert result is True
        # File should be deleted even though it was empty
        assert not commit_file.exists()
        # LLM should be called as fallback
        mock_generate_message.assert_called_once()

    @patch("mcp_coder.workflow_steps.commit.commit_all_changes")
    @patch("mcp_coder.workflow_steps.commit.generate_commit_message_with_llm")
    def test_commit_changes_success(
        self, mock_generate_message: MagicMock, mock_commit: MagicMock
    ) -> None:
        """Test committing changes successfully."""
        mock_generate_message.return_value = (True, "feat: add new feature", None)
        mock_commit.return_value = {
            "success": True,
            "commit_hash": "abc123",
            "error": None,
        }

        result = commit_changes(Path("/test/project"))

        assert result is True
        mock_generate_message.assert_called_once_with(
            Path("/test/project"),
            "claude",
            mcp_config=None,
            settings_file=None,
        )
        mock_commit.assert_called_once_with(
            "feat: add new feature", Path("/test/project")
        )

    @patch("mcp_coder.workflow_steps.commit.commit_all_changes")
    @patch("mcp_coder.workflow_steps.commit.generate_commit_message_with_llm")
    def test_commit_changes_forwards_session_params(
        self, mock_generate_message: MagicMock, mock_commit: MagicMock
    ) -> None:
        """Test commit_changes forwards session params to message generation."""
        mock_generate_message.return_value = (True, "feat: add new feature", None)
        mock_commit.return_value = {
            "success": True,
            "commit_hash": "abc123",
            "error": None,
        }

        result = commit_changes(
            Path("/test/project"),
            "claude",
            mcp_config="cfg.json",
            settings_file="s.json",
        )

        assert result is True
        mock_generate_message.assert_called_once_with(
            Path("/test/project"),
            "claude",
            mcp_config="cfg.json",
            settings_file="s.json",
        )

    @patch("mcp_coder.workflow_steps.commit.commit_all_changes")
    @patch("mcp_coder.workflow_steps.commit.generate_commit_message_with_llm")
    def test_commit_changes_uses_fallback_when_generation_fails(
        self,
        mock_generate_message: MagicMock,
        mock_commit: MagicMock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Test fallback commit message is used when LLM generation fails."""
        mock_generate_message.return_value = (False, "", "boom")
        mock_commit.return_value = {
            "success": True,
            "commit_hash": "abc123",
            "error": None,
        }

        result = commit_changes(Path("/test/project"))

        assert result is True
        mock_generate_message.assert_called_once_with(
            Path("/test/project"),
            "claude",
            mcp_config=None,
            settings_file=None,
        )
        mock_commit.assert_called_once_with(
            FALLBACK_COMMIT_MESSAGE, Path("/test/project")
        )
        # Error is logged; git history gets only the static message
        assert "boom" in caplog.text

    @patch("mcp_coder.workflow_steps.commit.commit_all_changes")
    @patch("mcp_coder.workflow_steps.commit.generate_commit_message_with_llm")
    def test_commit_changes_fallback_commit_failure_returns_false(
        self, mock_generate_message: MagicMock, mock_commit: MagicMock
    ) -> None:
        """Test git-level failure still returns False after fallback message."""
        mock_generate_message.return_value = (False, "", "boom")
        mock_commit.return_value = {
            "success": False,
            "commit_hash": None,
            "error": "Git commit failed",
        }

        result = commit_changes(Path("/test/project"))

        assert result is False

    @patch("mcp_coder.workflow_steps.commit.commit_all_changes")
    @patch("mcp_coder.workflow_steps.commit.generate_commit_message_with_llm")
    def test_commit_changes_no_fallback_when_generation_succeeds(
        self, mock_generate_message: MagicMock, mock_commit: MagicMock
    ) -> None:
        """Test LLM message is used, not the fallback, when generation succeeds."""
        mock_generate_message.return_value = (True, "feat: llm message", None)
        mock_commit.return_value = {
            "success": True,
            "commit_hash": "abc123",
            "error": None,
        }

        result = commit_changes(Path("/test/project"))

        assert result is True
        mock_commit.assert_called_once_with("feat: llm message", Path("/test/project"))

    @patch("mcp_coder.workflow_steps.commit.commit_all_changes")
    @patch("mcp_coder.workflow_steps.commit.generate_commit_message_with_llm")
    def test_commit_changes_commit_fails(
        self, mock_generate_message: MagicMock, mock_commit: MagicMock
    ) -> None:
        """Test committing changes when commit operation fails."""
        mock_generate_message.return_value = (True, "feat: add feature", None)
        mock_commit.return_value = {
            "success": False,
            "commit_hash": None,
            "error": "Git commit failed",
        }

        result = commit_changes(Path("/test/project"))

        assert result is False

    @patch("mcp_coder.workflow_steps.commit.generate_commit_message_with_llm")
    def test_commit_changes_exception(self, mock_generate_message: MagicMock) -> None:
        """Test committing changes with exception."""
        mock_generate_message.side_effect = Exception("Commit error")

        result = commit_changes(Path("/test/project"))

        assert result is False

    @patch("mcp_coder.workflow_steps.commit.commit_all_changes")
    def test_commit_changes_logs_message_on_failure(
        self, mock_commit: MagicMock, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Test commit message is logged when commit fails."""
        # Create commit message file
        pr_info = tmp_path / "pr_info"
        pr_info.mkdir()
        commit_file = pr_info / ".commit_message.txt"
        commit_file.write_text("feat: important message")

        mock_commit.return_value = {
            "success": False,
            "commit_hash": None,
            "error": "Git failed",
        }

        result = commit_changes(tmp_path)

        assert result is False
        # Message should be logged so it's not lost
        assert "feat: important message" in caplog.text


class TestPushChanges:
    """Test push_changes function."""

    @patch("mcp_coder.workflow_steps.commit.git_push")
    def test_push_changes_success(self, mock_git_push: MagicMock) -> None:
        """Test pushing changes successfully."""
        mock_git_push.return_value = {"success": True, "error": None}

        result = push_changes(Path("/test/project"))

        assert result is True
        mock_git_push.assert_called_once_with(
            Path("/test/project"),
            force_with_lease=False,
            attempts=WORKFLOW_PUSH_ATTEMPTS,
        )

    @patch("mcp_coder.workflow_steps.commit.git_push")
    def test_push_changes_failure(self, mock_git_push: MagicMock) -> None:
        """Test pushing changes with failure."""
        mock_git_push.return_value = {
            "success": False,
            "error": "Remote repository not accessible",
        }

        result = push_changes(Path("/test/project"))

        assert result is False

    @patch("mcp_coder.workflow_steps.commit.git_push")
    def test_push_changes_exception(self, mock_git_push: MagicMock) -> None:
        """Test pushing changes with exception."""
        mock_git_push.side_effect = Exception("Push error")

        result = push_changes(Path("/test/project"))

        assert result is False

    @patch("mcp_coder.workflow_steps.commit.git_push")
    def test_push_changes_with_force_with_lease(self, mock_git_push: MagicMock) -> None:
        """Test pushing changes with force_with_lease=True."""
        mock_git_push.return_value = {"success": True, "error": None}

        result = push_changes(Path("/test/project"), force_with_lease=True)

        assert result is True
        mock_git_push.assert_called_once_with(
            Path("/test/project"),
            force_with_lease=True,
            attempts=WORKFLOW_PUSH_ATTEMPTS,
        )

    @patch("mcp_coder.workflow_steps.commit.git_push")
    def test_push_changes_force_with_lease_failure(
        self, mock_git_push: MagicMock
    ) -> None:
        """Test force push with lease when remote has new commits."""
        mock_git_push.return_value = {
            "success": False,
            "error": "failed to push some refs: stale info",
        }

        result = push_changes(Path("/test/project"), force_with_lease=True)

        assert result is False
        mock_git_push.assert_called_once_with(
            Path("/test/project"),
            force_with_lease=True,
            attempts=WORKFLOW_PUSH_ATTEMPTS,
        )
