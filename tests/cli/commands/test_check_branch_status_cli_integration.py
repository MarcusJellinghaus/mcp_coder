"""Tests for check_branch_status CLI integration functionality."""

import argparse
import logging
from unittest.mock import Mock, patch

import pytest

from mcp_coder.cli.main import create_parser, main
from mcp_coder.workflow_steps.constants import CI_MAX_FIX_ATTEMPTS


class TestCheckBranchStatusParserEnhancements:
    """Test new parser parameters for CI waiting and fix retry."""

    def test_ci_timeout_parameter_defaults_to_zero(self) -> None:
        """Test --ci-timeout parameter defaults to 0."""
        from mcp_coder.cli.main import create_parser

        parser = create_parser()
        args = parser.parse_args(["check", "branch-status"])

        assert args.ci_timeout == 0

    def test_ci_timeout_accepts_integer_value(self) -> None:
        """Test --ci-timeout accepts integer values."""
        from mcp_coder.cli.main import create_parser

        parser = create_parser()
        args = parser.parse_args(["check", "branch-status", "--ci-timeout", "180"])

        assert args.ci_timeout == 180

    def test_ci_timeout_rejects_negative_values(self) -> None:
        """Test --ci-timeout rejects negative values."""
        from mcp_coder.cli.main import create_parser

        parser = create_parser()

        with pytest.raises(SystemExit):  # argparse exits on validation error
            parser.parse_args(["check", "branch-status", "--ci-timeout", "-60"])

    def test_fix_without_argument_defaults_to_max_fix_attempts(self) -> None:
        """Test --fix without argument equals CI_MAX_FIX_ATTEMPTS fix attempts."""
        from mcp_coder.cli.main import create_parser

        parser = create_parser()
        args = parser.parse_args(["check", "branch-status", "--fix"])

        assert args.fix == CI_MAX_FIX_ATTEMPTS

    def test_fix_rejects_negative_values(self) -> None:
        """Test --fix rejects negative values."""
        from mcp_coder.cli.main import create_parser

        parser = create_parser()

        with pytest.raises(SystemExit):  # argparse exits on validation error
            parser.parse_args(["check", "branch-status", "--fix", "-1"])

    def test_fix_with_integer_argument(self) -> None:
        """Test --fix with integer argument."""
        from mcp_coder.cli.main import create_parser

        parser = create_parser()
        args = parser.parse_args(["check", "branch-status", "--fix", "3"])

        assert args.fix == 3

    def test_fix_zero_means_no_fix(self) -> None:
        """Test --fix 0 means no fix (same as not providing --fix)."""
        from mcp_coder.cli.main import create_parser

        parser = create_parser()
        args = parser.parse_args(["check", "branch-status", "--fix", "0"])

        assert args.fix == 0

    def test_fix_not_provided_defaults_to_zero(self) -> None:
        """Test --fix not provided defaults to 0 (no fix)."""
        from mcp_coder.cli.main import create_parser

        parser = create_parser()
        args = parser.parse_args(["check", "branch-status"])

        assert args.fix == 0

    def test_all_parameters_together(self) -> None:
        """Test --ci-timeout and --fix together."""
        from mcp_coder.cli.main import create_parser

        parser = create_parser()
        args = parser.parse_args(
            [
                "check",
                "branch-status",
                "--ci-timeout",
                "300",
                "--fix",
                "2",
                "--llm-truncate",
            ]
        )

        assert args.ci_timeout == 300
        assert args.fix == 2
        assert args.llm_truncate is True


class TestCheckBranchStatusCommandIntegration:
    """Test check_branch_status command CLI integration."""

    @patch("mcp_coder.cli.commands.check_branch_status.execute_check_branch_status")
    @patch("sys.argv", ["mcp-coder", "check", "branch-status"])
    def test_check_branch_status_command_calls_function(
        self, mock_execute: Mock
    ) -> None:
        """Test that the check branch-status CLI command calls the execution function."""
        from mcp_coder.cli.main import main

        mock_execute.return_value = 0  # Success

        result = main()

        assert result == 0
        mock_execute.assert_called_once()

        # Check that the function was called with proper arguments
        call_args = mock_execute.call_args[0][0]  # First positional argument (args)
        assert isinstance(call_args, argparse.Namespace)
        assert hasattr(call_args, "project_dir")
        assert hasattr(call_args, "fix")
        assert hasattr(call_args, "llm_truncate")

    @patch("mcp_coder.cli.commands.check_branch_status.execute_check_branch_status")
    @patch("sys.argv", ["mcp-coder", "check", "branch-status", "--fix"])
    def test_check_branch_status_command_with_fix_flag(
        self, mock_execute: Mock
    ) -> None:
        """Test check branch-status command with --fix flag."""
        from mcp_coder.cli.main import main

        mock_execute.return_value = 0  # Success

        result = main()

        assert result == 0
        mock_execute.assert_called_once()

        # Check that fix flag was parsed correctly
        call_args = mock_execute.call_args[0][0]
        assert call_args.fix == CI_MAX_FIX_ATTEMPTS

    @patch("mcp_coder.cli.commands.check_branch_status.execute_check_branch_status")
    @patch("sys.argv", ["mcp-coder", "check", "branch-status", "--llm-truncate"])
    def test_check_branch_status_command_with_llm_truncate_flag(
        self, mock_execute: Mock
    ) -> None:
        """Test check branch-status command with --llm-truncate flag."""
        from mcp_coder.cli.main import main

        mock_execute.return_value = 0  # Success

        result = main()

        assert result == 0
        mock_execute.assert_called_once()

        # Check that llm_truncate flag was parsed correctly
        call_args = mock_execute.call_args[0][0]
        assert call_args.llm_truncate is True

    @patch("mcp_coder.cli.commands.check_branch_status.execute_check_branch_status")
    @patch("sys.argv", ["mcp-coder", "check", "branch-status"])
    def test_check_branch_status_command_propagates_return_code(
        self, mock_execute: Mock
    ) -> None:
        """Test that check branch-status command propagates the return code."""
        from mcp_coder.cli.main import main

        mock_execute.return_value = 1  # Error

        result = main()

        assert result == 1
        mock_execute.assert_called_once()

    def test_check_branch_status_command_is_implemented(self) -> None:
        """Test that check branch-status command is implemented in main CLI.

        This test verifies that the check branch-status command has been successfully
        added to the CLI.
        """
        from mcp_coder.cli.main import create_parser

        parser = create_parser()

        # Check if check command exists in parser
        subparsers_actions = [
            action
            for action in parser._actions
            if isinstance(action, argparse._SubParsersAction)
        ]

        assert subparsers_actions, "No subparsers found in CLI parser"

        subparser = subparsers_actions[0]
        # Check if 'check' is in the choices
        assert "check" in subparser.choices, (
            "check command should be implemented in main.py"
        )

        # Verify the check parser has branch-status subcommand
        check_parser = subparser.choices["check"]

        # Get the branch-status subparser
        check_subparsers = [
            action
            for action in check_parser._actions
            if isinstance(action, argparse._SubParsersAction)
        ]
        assert check_subparsers, "No subparsers found in check parser"

        branch_status_subparser = check_subparsers[0]
        assert "branch-status" in branch_status_subparser.choices, (
            "branch-status subcommand should be implemented under check"
        )

        # Parse test arguments to verify structure
        branch_status_parser = branch_status_subparser.choices["branch-status"]
        test_args = branch_status_parser.parse_args(["--fix", "--llm-truncate"])
        assert hasattr(test_args, "project_dir")
        assert hasattr(test_args, "fix")
        assert hasattr(test_args, "llm_truncate")
        assert test_args.fix == CI_MAX_FIX_ATTEMPTS
        assert test_args.llm_truncate is True


class TestCheckBranchStatusCommand:
    """Tests for check branch-status CLI integration."""

    def test_check_branch_status_parser_creation(self) -> None:
        """Test that check branch-status parser is created correctly."""
        parser = create_parser()

        # Test basic parsing with minimal args
        args = parser.parse_args(["check", "branch-status"])
        assert args.command == "check"
        assert args.check_subcommand == "branch-status"

    def test_check_branch_status_default_args(self) -> None:
        """Test check branch-status command with default arguments."""
        parser = create_parser()
        args = parser.parse_args(["check", "branch-status"])

        assert args.command == "check"
        assert args.check_subcommand == "branch-status"
        assert args.project_dir is None
        assert args.fix == 0
        assert args.llm_truncate is False
        assert args.llm_method is None  # None = resolve at runtime from config
        assert args.mcp_config is None

    def test_check_branch_status_with_fix_flag(self) -> None:
        """Test check branch-status command with --fix flag."""
        parser = create_parser()
        args = parser.parse_args(["check", "branch-status", "--fix"])

        assert args.command == "check"
        assert args.check_subcommand == "branch-status"
        assert args.fix == CI_MAX_FIX_ATTEMPTS
        assert args.llm_truncate is False

    def test_check_branch_status_with_llm_truncate(self) -> None:
        """Test check branch-status command with --llm-truncate flag."""
        parser = create_parser()
        args = parser.parse_args(["check", "branch-status", "--llm-truncate"])

        assert args.command == "check"
        assert args.check_subcommand == "branch-status"
        assert args.llm_truncate is True
        assert args.fix == 0

    def test_check_branch_status_with_project_dir(self) -> None:
        """Test check branch-status command with custom project directory."""
        parser = create_parser()
        args = parser.parse_args(
            ["check", "branch-status", "--project-dir", "/path/to/project"]
        )

        assert args.command == "check"
        assert args.check_subcommand == "branch-status"
        assert args.project_dir == "/path/to/project"

    def test_check_branch_status_with_llm_method(self) -> None:
        """Test check branch-status command with different LLM methods."""
        parser = create_parser()

        # Test claude
        args = parser.parse_args(["check", "branch-status", "--llm-method", "claude"])
        assert args.llm_method == "claude"

    def test_check_branch_status_with_mcp_config(self) -> None:
        """Test check branch-status command with MCP config path."""
        parser = create_parser()
        args = parser.parse_args(
            ["check", "branch-status", "--mcp-config", ".mcp.linux.json"]
        )

        assert args.command == "check"
        assert args.check_subcommand == "branch-status"
        assert args.mcp_config == ".mcp.linux.json"

    def test_check_branch_status_with_all_flags(self) -> None:
        """Test check branch-status command with all flags combined."""
        parser = create_parser()
        args = parser.parse_args(
            [
                "check",
                "branch-status",
                "--project-dir",
                "/path/to/project",
                "--fix",
                "--llm-truncate",
                "--llm-method",
                "claude",
                "--mcp-config",
                ".mcp.test.json",
            ]
        )

        assert args.command == "check"
        assert args.check_subcommand == "branch-status"
        assert args.project_dir == "/path/to/project"
        assert args.fix == CI_MAX_FIX_ATTEMPTS
        assert args.llm_truncate is True
        assert args.llm_method == "claude"
        assert args.mcp_config == ".mcp.test.json"

    @patch("mcp_coder.cli.commands.check_branch_status.execute_check_branch_status")
    def test_check_branch_status_routing(self, mock_execute: Mock) -> None:
        """Test that check branch-status command routes to correct handler."""
        # Setup
        mock_execute.return_value = 0

        # Execute
        with patch("sys.argv", ["mcp-coder", "check", "branch-status"]):
            result = main()

        # Verify
        assert result == 0
        mock_execute.assert_called_once()

        # Check args passed to handler
        call_args = mock_execute.call_args[0][0]
        assert call_args.command == "check"
        assert call_args.check_subcommand == "branch-status"
        assert call_args.fix == 0
        assert call_args.llm_truncate is False

    @patch("mcp_coder.cli.commands.check_branch_status.execute_check_branch_status")
    def test_check_branch_status_routing_with_flags(self, mock_execute: Mock) -> None:
        """Test routing with all command flags."""
        # Setup
        mock_execute.return_value = 0

        # Execute
        with patch(
            "sys.argv",
            [
                "mcp-coder",
                "check",
                "branch-status",
                "--fix",
                "--llm-truncate",
                "--project-dir",
                "/test/path",
            ],
        ):
            result = main()

        # Verify
        assert result == 0
        mock_execute.assert_called_once()

        # Check args passed to handler
        call_args = mock_execute.call_args[0][0]
        assert call_args.command == "check"
        assert call_args.check_subcommand == "branch-status"
        assert call_args.fix == CI_MAX_FIX_ATTEMPTS
        assert call_args.llm_truncate is True
        assert call_args.project_dir == "/test/path"

    def test_check_branch_status_invalid_llm_method(self) -> None:
        """Test error when invalid LLM method provided."""
        parser = create_parser()

        # Should raise SystemExit when invalid LLM method is provided
        with pytest.raises(SystemExit):
            parser.parse_args(
                ["check", "branch-status", "--llm-method", "invalid_method"]
            )

    def test_check_no_subcommand_shows_error(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Test that check without subcommand shows error and help hint."""
        with caplog.at_level(logging.DEBUG):
            with patch("sys.argv", ["mcp-coder", "check"]):
                result = main()

        assert result == 1
        assert "Please specify a check subcommand" in caplog.text
        assert "Try 'mcp-coder check --help' for more information." in caplog.text
