"""Tests for CLI main entry point."""

import argparse
import ast
import inspect
import logging
import os
import re
import sys
from pathlib import Path
from unittest.mock import MagicMock, Mock, call, patch

import pytest

from mcp_coder.cli.main import (
    _command_name,
    _detailed_log_file,
    _resolve_log_level,
    create_parser,
    main,
)
from mcp_coder.cli.registry import COMMANDS
from mcp_coder.llm.run_context import get_workflow
from mcp_coder.utils.subprocess_runner import execute_subprocess

COMMAND_DESCRIPTIONS = {
    entry.name: entry.summary
    for entry in COMMANDS
    if entry.kind == "leaf" and not entry.hidden
}


class TestCreateParser:
    """Test argument parser creation."""

    def test_create_parser_returns_argumentparser(self) -> None:
        """Test that create_parser returns ArgumentParser instance."""
        parser = create_parser()
        assert isinstance(parser, argparse.ArgumentParser)

    def test_parser_has_correct_prog_name(self) -> None:
        """Test parser program name is set correctly."""
        parser = create_parser()
        assert parser.prog == "mcp-coder"

    def test_parser_has_version_action(self) -> None:
        """Test parser includes version argument."""
        parser = create_parser()
        # --version triggers SystemExit
        with pytest.raises(SystemExit):
            parser.parse_args(["--version"])

    def test_parser_help_flag_stored_as_bool(self) -> None:
        """Test --help is stored as boolean, not intercepted by argparse."""
        parser = create_parser()
        args = parser.parse_args(["--help"])
        assert args.help is True

    def test_parser_h_flag_stored_as_bool(self) -> None:
        """Test -h is stored as boolean, not intercepted by argparse."""
        parser = create_parser()
        args = parser.parse_args(["-h"])
        assert args.help is True

    def test_parser_no_help_flag_default_false(self) -> None:
        """Test help defaults to False when not provided."""
        parser = create_parser()
        args = parser.parse_args([])
        assert args.help is False

    def test_parser_has_subparsers(self) -> None:
        """Test parser has subcommand structure."""
        parser = create_parser()
        # Check that subparsers exist (they should be accessible via _subparsers)
        assert hasattr(parser, "_subparsers")

    def test_parser_has_log_level_argument(self) -> None:
        """Test parser includes log level argument."""
        parser = create_parser()
        # Test parsing with log level
        args = parser.parse_args(["--log-level", "DEBUG", "init"])
        assert args.log_level == "DEBUG"
        assert args.command == "init"

    def test_parser_log_level_default(self) -> None:
        """Test log level has correct default value."""
        parser = create_parser()
        args = parser.parse_args(["init"])
        assert args.log_level is None

    def test_parser_log_level_choices(self) -> None:
        """Test log level validates choices."""
        parser = create_parser()
        # Valid choices should work
        for level in ["DEBUG", "INFO", "OUTPUT", "WARNING", "ERROR", "CRITICAL"]:
            args = parser.parse_args(["--log-level", level, "init"])
            assert args.log_level == level

        # Invalid choice should raise SystemExit
        with pytest.raises(SystemExit):
            parser.parse_args(["--log-level", "INVALID", "init"])


class TestLogLevelResolution:
    """Tests for _resolve_log_level function."""

    def test_log_level_default_is_none(self) -> None:
        """Test that parser default for --log-level is None."""
        parser = create_parser()
        args = parser.parse_args(["help"])
        assert args.log_level is None

    def test_resolve_log_level_coordinator_defaults_info(self) -> None:
        """Test that coordinator command defaults to INFO."""
        args = argparse.Namespace(command="coordinator", log_level=None)
        assert _resolve_log_level(args) == "INFO"

    def test_resolve_log_level_vscodeclaude_launch_default_output(self) -> None:
        """Test that vscodeclaude launch defaults to OUTPUT."""
        args = argparse.Namespace(
            command="vscodeclaude", log_level=None, vscodeclaude_subcommand="launch"
        )
        assert _resolve_log_level(args) == "OUTPUT"

    def test_resolve_log_level_vscodeclaude_status_default_output(self) -> None:
        """Test that vscodeclaude status defaults to OUTPUT."""
        args = argparse.Namespace(
            command="vscodeclaude", log_level=None, vscodeclaude_subcommand="status"
        )
        assert _resolve_log_level(args) == "OUTPUT"

    def test_resolve_log_level_other_commands_default_output(self) -> None:
        """Test that non-workflow commands default to OUTPUT."""
        for cmd in [
            "help",
            "verify",
            "check",
            "gh-tool",
            "git-tool",
            "commit",
            "init",
            "prompt",
            "create-plan",
            "implement",
            "create-pr",
            "vscodeclaude",
        ]:
            args = argparse.Namespace(command=cmd, log_level=None)
            assert _resolve_log_level(args) == "OUTPUT", f"Expected OUTPUT for {cmd}"

    def test_resolve_log_level_explicit_overrides_default(self) -> None:
        """Test that explicit --log-level always wins."""
        args = argparse.Namespace(command="help", log_level="DEBUG")
        assert _resolve_log_level(args) == "DEBUG"

        args = argparse.Namespace(command="implement", log_level="WARNING")
        assert _resolve_log_level(args) == "WARNING"

    def test_resolve_log_level_none_command(self) -> None:
        """Test that None command (no command provided) defaults to OUTPUT."""
        args = argparse.Namespace(command=None, log_level=None)
        assert _resolve_log_level(args) == "OUTPUT"


class TestNoCommandShowsHelp:
    """Test that no command shows unified help."""

    def test_no_command_prints_help(self, capsys: pytest.CaptureFixture[str]) -> None:
        """Test that running with no command prints help text."""
        with patch("sys.argv", ["mcp-coder"]):
            result = main()

        assert result == 0
        captured = capsys.readouterr()
        assert (
            "mcp-coder - AI-powered software development automation toolkit"
            in captured.out
        )
        assert "commit" in captured.out


class TestMain:
    """Test main CLI entry point."""

    def test_main_no_args_shows_help(self, capsys: pytest.CaptureFixture[str]) -> None:
        """Test that main with no command prints unified help."""
        with patch("sys.argv", ["mcp-coder"]):
            result = main()

        assert result == 0
        captured = capsys.readouterr()
        assert (
            "mcp-coder - AI-powered software development automation toolkit"
            in captured.out
        )

    def test_main_help_command(self, capsys: pytest.CaptureFixture[str]) -> None:
        """Test 'mcp-coder help' command shows unified help."""
        with patch("sys.argv", ["mcp-coder", "help"]):
            result = main()

        assert result == 0
        captured = capsys.readouterr()
        assert (
            "mcp-coder - AI-powered software development automation toolkit"
            in captured.out
        )

    def test_main_help_flag_shows_help(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Test 'mcp-coder --help' shows categorized help (not argparse)."""
        with patch("sys.argv", ["mcp-coder", "--help"]):
            result = main()

        assert result == 0
        captured = capsys.readouterr()
        assert "SETUP" in captured.out
        assert "TOOLS" in captured.out
        assert "OPTIONS" in captured.out

    def test_main_h_flag_shows_help(self, capsys: pytest.CaptureFixture[str]) -> None:
        """Test 'mcp-coder -h' shows categorized help."""
        with patch("sys.argv", ["mcp-coder", "-h"]):
            result = main()

        assert result == 0
        captured = capsys.readouterr()
        assert "SETUP" in captured.out
        assert "TOOLS" in captured.out

    @patch("mcp_coder.cli.main.setup_logging")
    @patch("mcp_coder.cli.main.create_parser")
    def test_main_keyboard_interrupt_returns_1(
        self, mock_create_parser: Mock, mock_setup_logging: Mock
    ) -> None:
        """Test that main handles KeyboardInterrupt gracefully."""
        mock_parser = Mock()
        # For KeyboardInterrupt, the exception occurs before we get log_level,
        # so we need to mock the args parsing to succeed first
        mock_parser.parse_args.return_value = argparse.Namespace(
            command=None, log_level="INFO", help=False
        )
        mock_create_parser.return_value = mock_parser

        # Patch get_help_text to raise KeyboardInterrupt
        with patch("mcp_coder.cli.main.get_help_text", side_effect=KeyboardInterrupt()):
            with patch("builtins.print"):
                result = main()

        assert result == 1
        mock_setup_logging.assert_called_once_with("INFO")

    @patch("mcp_coder.cli.main.setup_logging")
    @patch("mcp_coder.cli.main.create_parser")
    def test_main_unexpected_exception_returns_2(
        self, mock_create_parser: Mock, mock_setup_logging: Mock
    ) -> None:
        """Test that main handles unexpected exceptions."""
        mock_parser = Mock()
        # For unexpected exceptions, the exception occurs after we get log_level,
        # so we need args parsing to succeed first
        mock_parser.parse_args.return_value = argparse.Namespace(
            command=None, log_level="INFO", help=False
        )
        mock_create_parser.return_value = mock_parser

        # Patch get_help_text to raise an unexpected exception
        with patch(
            "mcp_coder.cli.main.get_help_text", side_effect=Exception("Test error")
        ):
            with patch("builtins.print"):
                result = main()

        assert result == 2
        mock_setup_logging.assert_called_once_with("INFO")

    @patch("mcp_coder.cli.main.setup_logging")
    @patch("mcp_coder.cli.main.create_parser")
    def test_main_custom_log_level(
        self,
        mock_create_parser: Mock,
        mock_setup_logging: Mock,
    ) -> None:
        """Test that main uses custom log level when provided."""
        mock_parser = Mock()
        mock_parser.parse_args.return_value = argparse.Namespace(
            command=None, log_level="DEBUG", help=False
        )
        mock_create_parser.return_value = mock_parser

        with patch("builtins.print"):
            result = main()

        assert result == 0
        mock_setup_logging.assert_called_once_with("DEBUG")

    @patch("mcp_coder.cli.main.setup_logging")
    @patch("mcp_coder.cli.main.create_parser")
    def test_main_error_log_level(
        self,
        mock_create_parser: Mock,
        mock_setup_logging: Mock,
    ) -> None:
        """Test that main works with ERROR log level."""
        mock_parser = Mock()
        mock_parser.parse_args.return_value = argparse.Namespace(
            command="help", log_level="ERROR", help=False
        )
        mock_create_parser.return_value = mock_parser

        with patch("builtins.print"):
            result = main()

        assert result == 0
        mock_setup_logging.assert_called_once_with("ERROR")

    def test_main_calls_ensure_truststore(self) -> None:
        """main() activates truststore once before dispatching the command."""
        with (
            patch("mcp_coder.cli.main.execute_verify", return_value=0),
            patch("mcp_coder.cli.main.ensure_truststore") as mock_ts,
            patch("sys.argv", ["mcp-coder", "verify"]),
        ):
            rc = main()
        assert rc == 0
        mock_ts.assert_called_once()


class TestDetailedLogFile:
    """Tests for the detailed INFO log file of Jenkins executor runs."""

    def test_path_in_executor_build(self, tmp_path: Path) -> None:
        """BUILD_URL and an existing project dir give a file under <project>/logs."""
        env = {
            "BUILD_URL": "http://jenkins/job/1/",
            "MCP_CODER_PROJECT_DIR": str(tmp_path),
        }
        with patch.dict(os.environ, env):
            result = _detailed_log_file("gh-tool-set-status")

        assert result is not None
        path = Path(result)
        assert path.parent == tmp_path / "logs"
        pattern = (
            rf"^mcp_coder_gh-tool-set-status_\d{{8}}T\d{{6}}Z_{os.getpid()}\.jsonl$"
        )
        assert re.match(pattern, path.name)

    def test_no_project_dir_returns_none(self) -> None:
        """A build without MCP_CODER_PROJECT_DIR (the coordinator) writes no file."""
        with patch.dict(os.environ, {"BUILD_URL": "http://jenkins/job/1/"}):
            os.environ.pop("MCP_CODER_PROJECT_DIR", None)
            assert _detailed_log_file("coordinator") is None

    def test_missing_project_dir_returns_none(self, tmp_path: Path) -> None:
        """A stale MCP_CODER_PROJECT_DIR gives no file and creates no directory."""
        missing = tmp_path / "gone"
        env = {
            "BUILD_URL": "http://jenkins/job/1/",
            "MCP_CODER_PROJECT_DIR": str(missing),
        }
        with patch.dict(os.environ, env):
            assert _detailed_log_file("implement") is None
        assert not missing.exists()

    def test_no_command_returns_none(self, tmp_path: Path) -> None:
        """Without a command there is no file."""
        env = {
            "BUILD_URL": "http://jenkins/job/1/",
            "MCP_CODER_PROJECT_DIR": str(tmp_path),
        }
        with patch.dict(os.environ, env):
            assert _detailed_log_file(None) is None

    def test_no_build_url_returns_none(self, tmp_path: Path) -> None:
        """Outside Jenkins (no BUILD_URL) there is no file."""
        with patch.dict(os.environ, {"MCP_CODER_PROJECT_DIR": str(tmp_path)}):
            assert _detailed_log_file("implement") is None

    def test_main_sets_up_file_and_console(self, tmp_path: Path) -> None:
        """In an executor build main() logs INFO to the file and keeps --log-level."""
        env = {
            "BUILD_URL": "http://jenkins/job/1/",
            "MCP_CODER_PROJECT_DIR": str(tmp_path),
        }
        with (
            patch.dict(os.environ, env),
            patch("mcp_coder.cli.main.setup_logging") as mock_setup_logging,
            patch("mcp_coder.cli.main.execute_verify", return_value=0),
            patch("mcp_coder.cli.main.ensure_truststore"),
            patch("sys.argv", ["mcp-coder", "--log-level", "OUTPUT", "verify"]),
        ):
            rc = main()

        assert rc == 0
        mock_setup_logging.assert_called_once()
        args, kwargs = mock_setup_logging.call_args
        assert args[0] == "INFO"
        assert "mcp_coder_verify_" in args[1]
        assert kwargs == {"console_level": "OUTPUT"}


class TestTrafficLogContext:
    """Tests for registering the command name with the traffic log."""

    @pytest.mark.parametrize(
        ("namespace", "expected"),
        [
            (
                argparse.Namespace(
                    command="vscodeclaude", vscodeclaude_subcommand="launch"
                ),
                "vscodeclaude launch",
            ),
            (
                argparse.Namespace(command="gh-tool", gh_tool_subcommand="set-status"),
                "gh-tool set-status",
            ),
            (argparse.Namespace(command="commit"), "commit"),
            (argparse.Namespace(command="coordinator"), "coordinator"),
            (argparse.Namespace(command="issue-timeline"), "issue-timeline"),
        ],
    )
    def test_command_name(self, namespace: argparse.Namespace, expected: str) -> None:
        """_command_name returns the catalog name of the parsed command."""
        result = _command_name(namespace)
        assert result == expected
        assert result in COMMAND_DESCRIPTIONS

    def test_main_sets_context_before_dispatch(self) -> None:
        """main() registers the command name before running the command."""
        parent = MagicMock()
        parent.execute.return_value = 0
        with (
            patch("mcp_coder.cli.main.set_traffic_log_context", parent.set_context),
            patch(
                "mcp_coder.cli.main.execute_coordinator_vscodeclaude_status",
                parent.execute,
            ),
            patch("mcp_coder.cli.main.ensure_truststore"),
            patch("sys.argv", ["mcp-coder", "vscodeclaude", "status"]),
        ):
            rc = main()

        assert rc == 0
        assert parent.mock_calls[0] == call.set_context("vscodeclaude status")
        assert parent.execute.call_count == 1

    @pytest.mark.parametrize(
        ("argv", "handler", "expected"),
        [
            (
                ["mcp-coder", "check", "branch-status"],
                "mcp_coder.cli.commands.check_branch_status.execute_check_branch_status",
                "check-branch-status",
            ),
            (
                ["mcp-coder", "implement"],
                "mcp_coder.cli.main.execute_implement",
                "implement",
            ),
        ],
    )
    def test_main_sets_workflow_before_dispatch(
        self, argv: list[str], handler: str, expected: str
    ) -> None:
        """main() sets the hyphenated command name as workflow before dispatch."""
        seen: list[str | None] = []

        def _record(*_args: object, **_kwargs: object) -> int:
            seen.append(get_workflow())
            return 0

        with (
            patch(handler, side_effect=_record),
            patch("mcp_coder.cli.main.set_traffic_log_context"),
            patch("mcp_coder.cli.main.ensure_truststore"),
            patch("sys.argv", argv),
        ):
            rc = main()

        assert rc == 0
        assert seen == [expected]


class TestCLIEntryPoint:
    """Test CLI entry point configuration."""

    def test_cli_entry_point_exists(self) -> None:
        """Test that CLI entry point is properly configured."""
        # Main already imported at module level - verify it's callable
        assert callable(main)

    def test_main_can_be_imported_from_cli_module(self) -> None:
        """Test that main can be imported from CLI module."""
        # Main already imported at module level - verify it's callable
        assert callable(main)


class TestHelpHintIntegration:
    """Tests for help hint display on argument errors and manual error paths."""

    def test_unrecognized_arg_shows_help_hint(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Test that unrecognized top-level args show help hint on stderr."""
        with patch("sys.argv", ["mcp-coder", "--resume-session"]):
            with pytest.raises(SystemExit) as exc_info:
                main()

        assert exc_info.value.code == 2
        captured = capsys.readouterr()
        assert "unrecognized arguments: --resume-session" in captured.err
        assert "Try 'mcp-coder --help' for more information." in captured.err

    def test_subcommand_unrecognized_arg_shows_help_hint(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Test that unrecognized subcommand args show help hint."""
        with patch(
            "sys.argv", ["mcp-coder", "check", "branch-status", "--nonexistent"]
        ):
            with pytest.raises(SystemExit) as exc_info:
                main()

        assert exc_info.value.code == 2
        captured = capsys.readouterr()
        assert "unrecognized arguments: --nonexistent" in captured.err
        assert "--help' for more information." in captured.err

    def test_init_dry_run_without_update_is_rejected(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """init --dry-run without --update is an argparse error (exit 2)."""
        with patch("sys.argv", ["mcp-coder", "init", "--dry-run"]):
            with pytest.raises(SystemExit) as exc_info:
                main()

        assert exc_info.value.code == 2
        assert "--dry-run requires --update" in capsys.readouterr().err

    def test_gh_tool_no_subcommand_shows_help_hint(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Test that gh-tool without subcommand shows help hint."""
        with caplog.at_level(logging.DEBUG):
            with patch("sys.argv", ["mcp-coder", "gh-tool"]):
                result = main()

        assert result == 1
        assert "Please specify a gh-tool subcommand" in caplog.text
        assert "Try 'mcp-coder gh-tool --help' for more information." in caplog.text

    def test_vscodeclaude_no_subcommand_shows_help_hint(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Test that vscodeclaude without subcommand shows help hint."""
        with caplog.at_level(logging.DEBUG):
            with patch("sys.argv", ["mcp-coder", "vscodeclaude"]):
                result = main()

        assert result == 1
        assert "Please specify a subcommand" in caplog.text
        assert (
            "Try 'mcp-coder vscodeclaude --help' for more information." in caplog.text
        )

    def test_git_tool_no_subcommand_shows_help_hint(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Test that git-tool without subcommand shows help hint."""
        with caplog.at_level(logging.DEBUG):
            with patch("sys.argv", ["mcp-coder", "git-tool"]):
                result = main()

        assert result == 1
        assert "Please specify a git-tool subcommand" in caplog.text
        assert "Try 'mcp-coder git-tool --help' for more information." in caplog.text

    @pytest.mark.parametrize(
        "argv,expected_error",
        [
            (
                ["mcp-coder", "coordinator", "--dry-run", "--branch-name", "feat-x"],
                "--dry-run requires --repo NAME",
            ),
            (
                ["mcp-coder", "coordinator", "--dry-run", "--repo", "mcp_coder"],
                "--dry-run requires --branch-name BRANCH",
            ),
            (
                ["mcp-coder", "coordinator"],
                "Either --all or --repo must be specified",
            ),
        ],
        ids=[
            "dry-run-requires-repo",
            "dry-run-requires-branch-name",
            "either-all-or-repo",
        ],
    )
    def test_coordinator_no_flags_shows_help_hint(
        self,
        argv: list[str],
        expected_error: str,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Test that coordinator error paths show help hint."""
        with caplog.at_level(logging.DEBUG):
            with patch("sys.argv", argv):
                result = main()

        assert result == 1
        assert expected_error in caplog.text
        assert "Try 'mcp-coder coordinator --help' for more information." in caplog.text

    def test_bare_commit_runs_commit_flow(self) -> None:
        """Test that bare commit dispatches to the commit flow."""
        with patch(
            "mcp_coder.cli.main.execute_commit_auto", return_value=0
        ) as mock_commit:
            with patch("sys.argv", ["mcp-coder", "commit"]):
                result = main()

        assert result == 0
        mock_commit.assert_called_once()


class TestFaulthandlerSafetyNet:
    """Tests for faulthandler stderr safety net."""

    def test_faulthandler_enabled_on_import(self) -> None:
        """Importing mcp_coder.cli.main enables faulthandler in a clean process."""
        result = execute_subprocess(
            [
                sys.executable,
                "-c",
                "import mcp_coder.cli.main; import faulthandler; "
                "assert faulthandler.is_enabled(); print('OK')",
            ],
        )
        assert result.return_code == 0
        assert "OK" in result.stdout

    def test_faulthandler_enabled_before_package_imports(self) -> None:
        """faulthandler.enable() runs before any mcp_coder-internal import."""
        tree = ast.parse(inspect.getsource(sys.modules["mcp_coder.cli.main"]))
        enable_line = next(
            node.lineno
            for node in tree.body
            if isinstance(node, ast.Expr)
            and isinstance(node.value, ast.Call)
            and ast.unparse(node.value.func) == "faulthandler.enable"
        )
        first_relative_import_line = next(
            node.lineno
            for node in tree.body
            if isinstance(node, ast.ImportFrom) and node.level > 0
        )
        assert enable_line < first_relative_import_line
