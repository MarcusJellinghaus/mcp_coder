"""Tests for CLI main entry point."""

import argparse
import ast
import inspect
import logging
import sys
from unittest.mock import MagicMock, Mock, call, patch

import pytest

from mcp_coder.cli.main import _parse_args, build_parser, create_parser, main
from mcp_coder.cli.registry import COMMANDS
from mcp_coder.llm.run_context import get_workflow
from mcp_coder.utils.subprocess_runner import execute_subprocess
from tests.cli.handler_stub import stub_handler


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

    def test_log_level_default_is_none(self) -> None:
        """Test that parser default for --log-level is None."""
        parser = create_parser()
        args = parser.parse_args(["help"])
        assert args.log_level is None


def _leaf_parser(parser: argparse.ArgumentParser, name: str) -> argparse.ArgumentParser:
    """Return the subparser of the command *name* directly under *parser*."""
    assert parser._subparsers is not None
    action = next(
        a
        for a in parser._subparsers._group_actions
        if isinstance(a, argparse._SubParsersAction)
    )
    sub: argparse.ArgumentParser = action.choices[name]
    return sub


class TestTwoPassParsing:
    """Tests for build_parser and the two-pass _parse_args."""

    def test_parses_selected_command(self) -> None:
        """Pass 2 configures the invoked command and parses its arguments."""
        _, args = _parse_args(["create-plan", "5"])
        assert args.command == "create-plan"
        assert args.issue_number == 5

    def test_command_help_lists_configured_options(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """<cmd> --help prints the command's own options and exits 0."""
        with pytest.raises(SystemExit) as exc_info:
            _parse_args(["create-plan", "--help"])
        assert exc_info.value.code == 0
        out = capsys.readouterr().out
        assert "issue_number" in out
        assert "--project-dir" in out

    def test_missing_positional_exits_2(self) -> None:
        """A missing required argument is still rejected with exit 2."""
        with pytest.raises(SystemExit) as exc_info:
            _parse_args(["create-plan"])
        assert exc_info.value.code == 2

    def test_group_subcommand(self) -> None:
        """A grouped leaf sets its group's subcommand attribute."""
        _, args = _parse_args(["gh-tool", "merge-pr", "7"])
        assert args.command == "gh-tool"
        assert args.gh_tool_subcommand == "merge-pr"
        assert args.issue_number == 7

    @pytest.mark.parametrize(
        "argv", [["check", "--bogus"], ["--bogus"]], ids=["group", "top-level"]
    )
    def test_unknown_option_exits_2(self, argv: list[str]) -> None:
        """Unknown options are rejected for groups and without a command."""
        with pytest.raises(SystemExit) as exc_info:
            _parse_args(argv)
        assert exc_info.value.code == 2

    def test_top_level_help_with_command(self) -> None:
        """--help before a command sets args.help and parses the command."""
        _, args = _parse_args(["--help", "create-plan", "5"])
        assert args.help is True
        assert args.command == "create-plan"
        assert args.issue_number == 5

    def test_unselected_leaf_has_no_help_option(self) -> None:
        """A leaf that was not selected gets neither arguments nor -h."""
        sub = _leaf_parser(build_parser(frozenset()), "create-plan")
        assert "-h" not in sub._option_string_actions
        assert not sub._actions

    @pytest.mark.parametrize(
        "name",
        [e.name for e in COMMANDS if e.kind == "leaf"],
    )
    def test_selected_leaf_help_matches_full_parser(self, name: str) -> None:
        """A leaf configured alone renders the same help as in the full parser."""
        alone = build_parser(frozenset({name}))
        full = create_parser()
        for part in name.split(" "):
            alone = _leaf_parser(alone, part)
            full = _leaf_parser(full, part)
        assert alone.format_help() == full.format_help()

    def test_selected_leaf_has_help_option(self) -> None:
        """A selected leaf gets -h and its configured arguments."""
        sub = _leaf_parser(build_parser(frozenset({"create-plan"})), "create-plan")
        assert "-h" in sub._option_string_actions
        assert "--project-dir" in sub._option_string_actions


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

    @patch("mcp_coder.cli.pipeline.setup_logging")
    @patch("mcp_coder.cli.main._parse_args")
    def test_main_keyboard_interrupt_returns_1(
        self, mock_parse_args: Mock, mock_setup_logging: Mock
    ) -> None:
        """Test that main handles KeyboardInterrupt gracefully."""
        # For KeyboardInterrupt, the exception occurs before we get log_level,
        # so we need to mock the args parsing to succeed first
        mock_parse_args.return_value = (
            MagicMock(),
            argparse.Namespace(command=None, log_level="INFO", help=False),
        )

        # Patch get_help_text to raise KeyboardInterrupt
        with patch("mcp_coder.cli.help.get_help_text", side_effect=KeyboardInterrupt()):
            with patch("builtins.print"):
                result = main()

        assert result == 1
        mock_setup_logging.assert_called_once_with("INFO")

    @patch("mcp_coder.cli.pipeline.setup_logging")
    @patch("mcp_coder.cli.main._parse_args")
    def test_main_unexpected_exception_returns_2(
        self, mock_parse_args: Mock, mock_setup_logging: Mock
    ) -> None:
        """Test that main handles unexpected exceptions."""
        # For unexpected exceptions, the exception occurs after we get log_level,
        # so we need args parsing to succeed first
        mock_parse_args.return_value = (
            MagicMock(),
            argparse.Namespace(command=None, log_level="INFO", help=False),
        )

        # Patch get_help_text to raise an unexpected exception
        with patch(
            "mcp_coder.cli.help.get_help_text", side_effect=Exception("Test error")
        ):
            with patch("builtins.print"):
                result = main()

        assert result == 2
        mock_setup_logging.assert_called_once_with("INFO")

    @patch("mcp_coder.cli.pipeline.setup_logging")
    @patch("mcp_coder.cli.main._parse_args")
    def test_main_custom_log_level(
        self,
        mock_parse_args: Mock,
        mock_setup_logging: Mock,
    ) -> None:
        """Test that main uses custom log level when provided."""
        mock_parse_args.return_value = (
            MagicMock(),
            argparse.Namespace(command=None, log_level="DEBUG", help=False),
        )

        with patch("builtins.print"):
            result = main()

        assert result == 0
        mock_setup_logging.assert_called_once_with("DEBUG")

    @patch("mcp_coder.cli.pipeline.setup_logging")
    @patch("mcp_coder.cli.main._parse_args")
    def test_main_error_log_level(
        self,
        mock_parse_args: Mock,
        mock_setup_logging: Mock,
    ) -> None:
        """Test that main works with ERROR log level."""
        mock_parse_args.return_value = (
            MagicMock(),
            argparse.Namespace(command="help", log_level="ERROR", help=False),
        )

        with patch("builtins.print"):
            result = main()

        assert result == 0
        mock_setup_logging.assert_called_once_with("ERROR")

    def test_main_calls_ensure_truststore(self) -> None:
        """main() activates truststore once before dispatching the command."""
        with (
            stub_handler("verify", return_value=0),
            patch("mcp_coder.utils.ssl_setup.ensure_truststore") as mock_ts,
            patch("sys.argv", ["mcp-coder", "verify"]),
        ):
            rc = main()
        assert rc == 0
        mock_ts.assert_called_once()


class TestTrafficLogContext:
    """Tests for registering the command name with the traffic log."""

    def test_main_sets_context_before_dispatch(self) -> None:
        """main() registers the command name before running the command."""
        parent = MagicMock()
        parent.execute.return_value = 0
        with (
            patch(
                "mcp_coder.mcp_workspace_github.set_traffic_log_context",
                parent.set_context,
            ),
            patch(
                "mcp_coder.cli.commands.coordinator.commands_vscodeclaude"
                ".execute_coordinator_vscodeclaude_status",
                parent.execute,
            ),
            patch("mcp_coder.utils.ssl_setup.ensure_truststore"),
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
                "mcp_coder.cli.commands.implement.execute_implement",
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

        from pathlib import Path

        from mcp_coder.cli.context import CommandContext

        # Workflow commands resolve their context before the handler runs.
        ctx = CommandContext(project_dir=Path("/p"), provider="claude")
        with (
            patch(handler, side_effect=_record),
            patch("mcp_coder.cli.context.resolve_workflow_context", return_value=ctx),
            patch("mcp_coder.mcp_workspace_github.set_traffic_log_context"),
            patch("mcp_coder.utils.ssl_setup.ensure_truststore"),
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
            "mcp_coder.cli.commands.commit.execute_commit_auto", return_value=0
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


@pytest.mark.parametrize(
    "argv",
    [
        ["prompt", "hi", "--execution-dir", "/tmp/x"],
        ["commit", "--execution-dir", "/tmp/x"],
        ["implement", "--execution-dir", "/tmp/x"],
        ["review-plan", "--execution-dir", "/tmp/x"],
        ["review-implementation", "--execution-dir", "/tmp/x"],
        ["create-plan", "123", "--execution-dir", "/tmp/x"],
        ["rebase", "--execution-dir", "/tmp/x"],
        ["create-pr", "--execution-dir", "/tmp/x"],
        ["check", "branch-status", "--execution-dir", "/tmp/x"],
        ["icoder", "--execution-dir", "/tmp/x"],
    ],
)
def test_execution_dir_flag_rejected(argv: list[str]) -> None:
    """The removed flag must fail loudly, not be silently ignored."""
    with pytest.raises(SystemExit):
        create_parser().parse_args(argv)


class TestLlmMethodCopilotChoice:
    """Tests for --llm-method copilot acceptance in parsers."""

    def _parse(self, *args: str) -> argparse.Namespace:
        """Parse CLI args using the full parser."""
        parser = create_parser()
        return parser.parse_args(list(args))

    def test_prompt_parser_accepts_copilot(self) -> None:
        """--llm-method copilot is accepted by prompt parser."""
        args = self._parse("prompt", "hello", "--llm-method", "copilot")
        assert args.llm_method == "copilot"

    def test_prompt_parser_rejects_invalid(self) -> None:
        """--llm-method invalid is rejected by prompt parser."""
        with pytest.raises(SystemExit):
            self._parse("prompt", "hello", "--llm-method", "invalid")

    def test_implement_parser_accepts_copilot(self) -> None:
        """--llm-method copilot is accepted by implement parser."""
        args = self._parse("implement", "--llm-method", "copilot")
        assert args.llm_method == "copilot"


class TestAutoMergeFlag:
    """Tests for the --auto-merge/--no-auto-merge flag."""

    @pytest.mark.parametrize(
        ("flags", "expected"),
        [(["--auto-merge"], True), (["--no-auto-merge"], False), ([], None)],
    )
    def test_create_pr_auto_merge(
        self, flags: list[str], expected: bool | None
    ) -> None:
        """create-pr parses --auto-merge as True / False / None."""
        args = create_parser().parse_args(["create-pr", *flags])
        assert args.auto_merge is expected

    @pytest.mark.parametrize(
        ("flags", "expected"),
        [(["--auto-merge"], True), (["--no-auto-merge"], False), ([], None)],
    )
    def test_fix_ci_auto_merge(self, flags: list[str], expected: bool | None) -> None:
        """fix-ci parses --auto-merge as True / False / None."""
        args = create_parser().parse_args(["fix-ci", *flags])
        assert args.auto_merge is expected

    @pytest.mark.parametrize(
        ("flags", "expected"),
        [([], None), (["--auto-merge"], True), (["--no-auto-merge"], False)],
    )
    def test_fix_conflict_auto_merge(
        self, flags: list[str], expected: bool | None
    ) -> None:
        """fix-conflict parses --auto-merge as True / False / None."""
        args = create_parser().parse_args(["fix-conflict", *flags])
        assert args.auto_merge is expected
