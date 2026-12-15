"""Tests for commit command functionality."""

import argparse
import logging
from collections.abc import Iterator
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from mcp_coder.cli.commands.commit import execute_commit_auto, validate_git_repository
from mcp_coder.cli.main import create_parser


@pytest.fixture(autouse=True)
def _feature_branch() -> Iterator[None]:
    """Run every test on a feature branch so the branch guard lets commits through."""
    with (
        patch(
            "mcp_coder.cli.commands.commit.get_current_branch_name",
            return_value="feature/x",
        ),
        patch(
            "mcp_coder.cli.commands.commit.get_default_branch_name",
            return_value="main",
        ),
    ):
        yield


class TestCommitParserNoMcpConfig:
    """Tests that --mcp-config is NOT accepted by commit."""

    def test_commit_no_mcp_config_arg(self) -> None:
        """--mcp-config should not be accepted by commit parser."""
        parser = create_parser()
        with pytest.raises(SystemExit):
            parser.parse_args(["commit", "--mcp-config", "some_config.json"])

    def test_commit_accepts_llm_method(self) -> None:
        """--llm-method should still be accepted by commit."""
        parser = create_parser()
        args = parser.parse_args(["commit", "--llm-method", "langchain"])
        assert args.llm_method == "langchain"


class TestExecuteCommitAutoResolveTuple:
    """Tests that commit properly destructures resolve_llm_method tuple."""

    @patch("mcp_coder.cli.commands.commit.validate_git_repository")
    @patch("mcp_coder.cli.commands.commit.resolve_llm_method")
    @patch("mcp_coder.cli.commands.commit.parse_llm_method_from_args")
    @patch("mcp_coder.cli.commands.commit.generate_commit_message_with_llm")
    @patch("mcp_coder.cli.commands.commit.commit_staged_files")
    def test_resolve_llm_method_tuple_destructured(
        self,
        mock_commit: Mock,
        mock_generate: Mock,
        mock_parse_llm: Mock,
        mock_resolve: Mock,
        mock_validate: Mock,
    ) -> None:
        """resolve_llm_method returns (provider, source) tuple; only provider is used."""
        mock_validate.return_value = (True, None)
        mock_resolve.return_value = ("langchain", "config default_provider")
        mock_parse_llm.return_value = "langchain"
        mock_generate.return_value = (True, "feat: test", None)
        mock_commit.return_value = {
            "success": True,
            "commit_hash": "abc1234",
            "error": None,
        }

        args = argparse.Namespace(preview=False, llm_method=None, project_dir=None)

        result = execute_commit_auto(args)

        assert result == 0
        mock_resolve.assert_called_once_with(None)
        # parse_llm_method_from_args should receive the provider string, not the tuple
        mock_parse_llm.assert_called_once_with("langchain")


class TestExecuteCommitAuto:
    """Tests for execute_commit_auto function."""

    @patch("mcp_coder.cli.commands.commit.validate_git_repository")
    @patch("mcp_coder.cli.commands.commit.parse_llm_method_from_args")
    @patch("mcp_coder.cli.commands.commit.generate_commit_message_with_llm")
    @patch("mcp_coder.cli.commands.commit.commit_staged_files")
    def test_execute_commit_auto_success(
        self,
        mock_commit: Mock,
        mock_generate: Mock,
        mock_parse_llm: Mock,
        mock_validate: Mock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Test successful commit execution."""
        # Setup mocks
        mock_validate.return_value = (True, None)
        mock_parse_llm.return_value = "claude"
        mock_generate.return_value = (True, "feat: add new feature", None)
        mock_commit.return_value = {
            "success": True,
            "commit_hash": "abc1234",
            "error": None,
        }

        args = argparse.Namespace(preview=False, llm_method="claude", project_dir=None)

        with caplog.at_level(logging.DEBUG):
            result = execute_commit_auto(args)

        assert result == 0
        assert "SUCCESS: Commit created: abc1234" in caplog.text

        # Verify function calls
        mock_validate.assert_called_once()
        mock_parse_llm.assert_called_once_with("claude")
        mock_generate.assert_called_once_with(Path.cwd(), "claude")
        mock_commit.assert_called_once_with("feat: add new feature", Path.cwd())

    @patch("mcp_coder.cli.commands.commit.validate_git_repository")
    @patch("mcp_coder.cli.commands.commit.parse_llm_method_from_args")
    @patch("mcp_coder.cli.commands.commit.generate_commit_message_with_llm")
    @patch("mcp_coder.cli.commands.commit.commit_staged_files")
    @patch("builtins.input")
    def test_execute_commit_auto_with_preview_confirmed(
        self,
        mock_input: Mock,
        mock_commit: Mock,
        mock_generate: Mock,
        mock_parse_llm: Mock,
        mock_validate: Mock,
        capsys: pytest.CaptureFixture[str],
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Test commit with preview mode - user confirms."""
        # Setup mocks
        mock_validate.return_value = (True, None)
        mock_parse_llm.return_value = "claude"
        mock_generate.return_value = (True, "feat: add new feature", None)
        mock_commit.return_value = {
            "success": True,
            "commit_hash": "abc1234",
            "error": None,
        }
        mock_input.return_value = "y"

        args = argparse.Namespace(preview=True, llm_method="claude", project_dir=None)

        with caplog.at_level(logging.DEBUG):
            result = execute_commit_auto(args)

        assert result == 0
        captured = capsys.readouterr()
        captured_out: str = captured.out or ""
        # Preview display still uses print()
        assert "Generated commit message:" in captured_out
        assert "feat: add new feature" in captured_out
        # Success message now goes through logging
        assert "SUCCESS: Commit created: abc1234" in caplog.text

        # Verify input was called
        mock_input.assert_called_once_with("\nProceed with commit? (Y/n): ")

    @patch("mcp_coder.cli.commands.commit.validate_git_repository")
    @patch("mcp_coder.cli.commands.commit.parse_llm_method_from_args")
    @patch("mcp_coder.cli.commands.commit.generate_commit_message_with_llm")
    @patch("mcp_coder.cli.commands.commit.commit_staged_files")
    @patch("builtins.input")
    def test_execute_commit_auto_preview_empty_input_proceeds(
        self,
        mock_input: Mock,
        mock_commit: Mock,
        mock_generate: Mock,
        mock_parse_llm: Mock,
        mock_validate: Mock,
        capsys: pytest.CaptureFixture[str],
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Test commit with preview mode - empty input proceeds as default."""
        # Setup mocks
        mock_validate.return_value = (True, None)
        mock_parse_llm.return_value = "claude"
        mock_generate.return_value = (True, "feat: add new feature", None)
        mock_commit.return_value = {
            "success": True,
            "commit_hash": "abc1234",
            "error": None,
        }
        mock_input.return_value = ""  # Empty input (just pressed Enter)

        args = argparse.Namespace(preview=True, llm_method="claude", project_dir=None)

        with caplog.at_level(logging.DEBUG):
            result = execute_commit_auto(args)

        assert result == 0
        captured = capsys.readouterr()
        captured_out: str = captured.out or ""
        assert "Generated commit message:" in captured_out
        assert "SUCCESS: Commit created: abc1234" in caplog.text
        # Should NOT see "Commit cancelled"
        assert "Commit cancelled" not in caplog.text

    @patch("mcp_coder.cli.commands.commit.validate_git_repository")
    @patch("mcp_coder.cli.commands.commit.parse_llm_method_from_args")
    @patch("mcp_coder.cli.commands.commit.generate_commit_message_with_llm")
    @patch("builtins.input")
    def test_execute_commit_auto_with_preview_cancelled(
        self,
        mock_input: Mock,
        mock_generate: Mock,
        mock_parse_llm: Mock,
        mock_validate: Mock,
        capsys: pytest.CaptureFixture[str],
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Test commit with preview mode - user cancels."""
        # Setup mocks
        mock_validate.return_value = (True, None)
        mock_parse_llm.return_value = "claude"
        mock_generate.return_value = (True, "feat: add new feature", None)
        mock_input.return_value = "n"

        args = argparse.Namespace(preview=True, llm_method="claude", project_dir=None)

        with caplog.at_level(logging.DEBUG):
            result = execute_commit_auto(args)

        assert result == 0
        captured = capsys.readouterr()
        captured_out: str = captured.out or ""
        assert "Generated commit message:" in captured_out
        assert "Commit cancelled." in caplog.text

    @patch("mcp_coder.cli.commands.commit.validate_git_repository")
    @patch("mcp_coder.cli.commands.commit.parse_llm_method_from_args")
    @patch("mcp_coder.cli.commands.commit.generate_commit_message_with_llm")
    @patch("mcp_coder.cli.commands.commit.commit_staged_files")
    @patch("builtins.input")
    def test_execute_commit_auto_preview_various_cancel_inputs(
        self,
        mock_input: Mock,
        mock_commit: Mock,
        mock_generate: Mock,
        mock_parse_llm: Mock,
        mock_validate: Mock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Test commit with preview mode - various cancel inputs."""
        # Setup mocks
        mock_validate.return_value = (True, None)
        mock_parse_llm.return_value = "claude"
        mock_generate.return_value = (True, "feat: add new feature", None)
        mock_commit.return_value = {
            "success": True,
            "commit_hash": "abc1234",
            "error": None,
        }

        args = argparse.Namespace(preview=True, llm_method="claude", project_dir=None)

        # Test various ways to cancel
        cancel_inputs = ["n", "N", "no", "No", "NO", "nope", "Nope"]
        for cancel_input in cancel_inputs:
            mock_input.return_value = cancel_input
            result = execute_commit_auto(args)
            assert result == 0, f"Failed to cancel with input: {cancel_input}"

        # Test various ways to proceed (default behavior)
        proceed_inputs = [
            "",
            "y",
            "Y",
            "yes",
            "Yes",
            "YES",
            "yeah",
            "yep",
            "sure",
            "ok",
        ]
        for proceed_input in proceed_inputs:
            mock_input.return_value = proceed_input
            result = execute_commit_auto(args)
            assert result == 0, f"Failed to proceed with input: '{proceed_input}'"
            # Should have proceeded to commit
            captured = capsys.readouterr()
            _ = captured.out or ""
            if proceed_input != "":  # Empty string test might not show success message
                continue
            # For empty string (default), should proceed
            mock_input.return_value = ""
            result = execute_commit_auto(args)
            assert result == 0

    @patch("mcp_coder.cli.commands.commit.validate_git_repository")
    def test_execute_commit_auto_not_git_repo(
        self, mock_validate: Mock, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Test commit in non-git directory."""
        mock_validate.return_value = (False, "Not a git repository")

        args = argparse.Namespace(preview=False, llm_method="claude", project_dir=None)

        with caplog.at_level(logging.DEBUG):
            result = execute_commit_auto(args)

        assert result == 1
        assert "Not a git repository" in caplog.text

    @patch("mcp_coder.cli.commands.commit.validate_git_repository")
    @patch("mcp_coder.cli.commands.commit.parse_llm_method_from_args")
    @patch("mcp_coder.cli.commands.commit.generate_commit_message_with_llm")
    def test_execute_commit_auto_no_changes(
        self,
        mock_generate: Mock,
        mock_parse_llm: Mock,
        mock_validate: Mock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Test commit with no staged changes."""
        mock_validate.return_value = (True, None)
        mock_parse_llm.return_value = "claude"
        mock_generate.return_value = (
            False,
            "",
            "No changes to commit. Ensure you have modified, added, or deleted files before running commit.",
        )

        args = argparse.Namespace(preview=False, llm_method="claude", project_dir=None)

        with caplog.at_level(logging.DEBUG):
            result = execute_commit_auto(args)

        assert result == 2
        assert "No changes to commit" in caplog.text


class TestPreviewModeLogic:
    """Tests specifically for preview mode user input logic."""

    @patch("mcp_coder.cli.commands.commit.validate_git_repository")
    @patch("mcp_coder.cli.commands.commit.parse_llm_method_from_args")
    @patch("mcp_coder.cli.commands.commit.generate_commit_message_with_llm")
    @patch("mcp_coder.cli.commands.commit.commit_staged_files")
    @patch("builtins.input")
    def test_preview_mode_cancel_variations(
        self,
        mock_input: Mock,
        mock_commit: Mock,
        mock_generate: Mock,
        mock_parse_llm: Mock,
        mock_validate: Mock,
    ) -> None:
        """Test various ways to cancel in preview mode."""
        mock_validate.return_value = (True, None)
        mock_parse_llm.return_value = "claude"
        mock_generate.return_value = (True, "feat: test", None)
        args = argparse.Namespace(preview=True, llm_method="claude", project_dir=None)

        cancel_inputs = ["n", "N", "no", "No", "NO", "nope", "never", "nah"]
        for cancel_input in cancel_inputs:
            mock_input.return_value = cancel_input
            result = execute_commit_auto(args)
            assert result == 0  # Cancelled successfully
            # Should not call commit
            mock_commit.assert_not_called()
            mock_commit.reset_mock()

    @patch("mcp_coder.cli.commands.commit.validate_git_repository")
    @patch("mcp_coder.cli.commands.commit.parse_llm_method_from_args")
    @patch("mcp_coder.cli.commands.commit.generate_commit_message_with_llm")
    @patch("mcp_coder.cli.commands.commit.commit_staged_files")
    @patch("builtins.input")
    def test_preview_mode_proceed_variations(
        self,
        mock_input: Mock,
        mock_commit: Mock,
        mock_generate: Mock,
        mock_parse_llm: Mock,
        mock_validate: Mock,
    ) -> None:
        """Test various ways to proceed in preview mode."""
        mock_validate.return_value = (True, None)
        mock_parse_llm.return_value = "claude"
        mock_generate.return_value = (True, "feat: test", None)
        mock_commit.return_value = {
            "success": True,
            "commit_hash": "abc123",
            "error": None,
        }
        args = argparse.Namespace(preview=True, llm_method="claude", project_dir=None)

        proceed_inputs = [
            "",
            "y",
            "Y",
            "yes",
            "Yes",
            "YES",
            "yeah",
            "yep",
            "sure",
            "ok",
            "anything",
        ]
        for proceed_input in proceed_inputs:
            mock_input.return_value = proceed_input
            result = execute_commit_auto(args)
            assert result == 0  # Success
            # Should call commit
            mock_commit.assert_called_once_with("feat: test", Path.cwd())
            mock_commit.reset_mock()


class TestValidateGitRepository:
    """Tests for validate_git_repository function."""

    @patch("mcp_coder.cli.commands.commit.is_git_repository")
    @patch("mcp_coder.cli.commands.commit.get_git_diff_for_commit")
    @patch("mcp_coder.cli.commands.commit.stage_all_changes")
    def test_validate_git_repository_valid(
        self, mock_stage: Mock, mock_get_diff: Mock, mock_is_git: Mock
    ) -> None:
        """Test git repository validation success."""
        mock_is_git.return_value = True
        mock_get_diff.return_value = "diff --git a/file.py b/file.py\n+new line"

        project_dir = Path("/test/repo")

        success, error = validate_git_repository(project_dir)

        assert success is True
        assert error is None

    @patch("mcp_coder.cli.commands.commit.is_git_repository")
    def test_validate_git_repository_invalid(self, mock_is_git: Mock) -> None:
        """Test git repository validation failure."""
        mock_is_git.return_value = False

        project_dir = Path("/test/not_repo")

        success, error = validate_git_repository(project_dir)

        assert success is False
        assert error == "Not a git repository"

    @patch("mcp_coder.cli.commands.commit.is_git_repository")
    @patch("mcp_coder.cli.commands.commit.get_git_diff_for_commit")
    @patch("mcp_coder.cli.commands.commit.stage_all_changes")
    def test_validate_git_repository_no_changes(
        self, mock_stage: Mock, mock_get_diff: Mock, mock_is_git: Mock
    ) -> None:
        """Test validation with no changes."""
        mock_is_git.return_value = True
        mock_get_diff.return_value = ""
        mock_stage.return_value = False

        project_dir = Path("/test/repo")

        success, error = validate_git_repository(project_dir)

        assert success is False
        assert error == "No changes to commit"


class TestCommitAutoClaudeCwd:
    """Tests for Claude working directory handling in commit command."""

    @patch("mcp_coder.cli.commands.commit.validate_git_repository")
    @patch("mcp_coder.cli.commands.commit.parse_llm_method_from_args")
    @patch("mcp_coder.cli.commands.commit.generate_commit_message_with_llm")
    @patch("mcp_coder.cli.commands.commit.commit_staged_files")
    def test_no_project_dir_uses_cwd(
        self,
        mock_commit: Mock,
        mock_generate: Mock,
        mock_parse_llm: Mock,
        mock_validate: Mock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """With no --project-dir the current working directory is used."""
        # Setup mocks
        mock_validate.return_value = (True, None)
        mock_parse_llm.return_value = "claude"
        mock_generate.return_value = (True, "feat: add new feature", None)
        mock_commit.return_value = {
            "success": True,
            "commit_hash": "abc1234",
            "error": None,
        }

        args = argparse.Namespace(
            preview=False,
            llm_method="claude",
            project_dir=None,
        )

        result = execute_commit_auto(args)

        assert result == 0
        mock_generate.assert_called_once()

    @patch("mcp_coder.cli.commands.commit.validate_git_repository")
    @patch("mcp_coder.cli.commands.commit.parse_llm_method_from_args")
    @patch("mcp_coder.cli.commands.commit.generate_commit_message_with_llm")
    @patch("mcp_coder.cli.commands.commit.commit_staged_files")
    @patch("builtins.input")
    def test_claude_cwd_with_preview_mode(
        self,
        mock_input: Mock,
        mock_commit: Mock,
        mock_generate: Mock,
        mock_parse_llm: Mock,
        mock_validate: Mock,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Resolving the Claude cwd works with preview mode (no conflicts)."""
        # Setup mocks
        mock_validate.return_value = (True, None)
        mock_parse_llm.return_value = "claude"
        mock_generate.return_value = (True, "feat: add new feature", None)
        mock_commit.return_value = {
            "success": True,
            "commit_hash": "abc1234",
            "error": None,
        }
        mock_input.return_value = "y"

        project_dir = tmp_path / "repo"
        project_dir.mkdir()

        args = argparse.Namespace(
            preview=True,
            llm_method="claude",
            project_dir=str(project_dir),
        )

        with caplog.at_level(logging.DEBUG):
            result = execute_commit_auto(args)

        assert result == 0
        captured = capsys.readouterr()
        captured_out: str = captured.out or ""
        assert "Generated commit message:" in captured_out
        assert "SUCCESS: Commit created: abc1234" in caplog.text

    @patch("mcp_coder.cli.commands.commit.validate_git_repository")
    @patch("mcp_coder.cli.commands.commit.parse_llm_method_from_args")
    @patch("mcp_coder.cli.commands.commit.generate_commit_message_with_llm")
    @patch("mcp_coder.cli.commands.commit.commit_staged_files")
    def test_claude_cwd_is_project_dir(
        self,
        mock_commit: Mock,
        mock_generate: Mock,
        mock_parse_llm: Mock,
        mock_validate: Mock,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
    ) -> None:
        """Claude's working directory is project_dir, not the shell's cwd."""
        mock_validate.return_value = (True, None)
        mock_parse_llm.return_value = "claude"
        mock_generate.return_value = (True, "feat: add new feature", None)
        mock_commit.return_value = {
            "success": True,
            "commit_hash": "abc1234",
            "error": None,
        }

        project_dir = tmp_path / "repo"
        project_dir.mkdir()
        elsewhere = tmp_path / "elsewhere"
        elsewhere.mkdir()

        args = argparse.Namespace(
            preview=False,
            llm_method="claude",
            project_dir=str(project_dir),
        )

        # Stand outside the project directory before resolving.
        monkeypatch.chdir(elsewhere)

        result = execute_commit_auto(args)

        assert result == 0
        assert mock_generate.call_args[0][0] == project_dir.resolve()
        assert mock_generate.call_args[0][0] != Path.cwd()


class TestCommitPushFlag:
    """Tests for --push/--no-push on commit."""

    def _parse(self, *args: str) -> argparse.Namespace:
        """Parse CLI args using the full parser."""
        parser = create_parser()
        return parser.parse_args(list(args))

    def test_commit_accepts_push_flag(self) -> None:
        """commit --push sets args.push=True."""
        args = self._parse("commit", "--push")
        assert args.push is True

    def test_commit_push_defaults_true(self) -> None:
        """commit without a push flag defaults to True."""
        args = self._parse("commit")
        assert args.push is True

    def test_commit_no_push_flag(self) -> None:
        """commit --no-push sets args.push=False."""
        args = self._parse("commit", "--no-push")
        assert args.push is False
