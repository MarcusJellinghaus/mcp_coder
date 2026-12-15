"""Tests for the fix-conflict CLI command handler."""

import argparse
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.cli.commands.fix_conflict import execute_fix_conflict
from mcp_coder.cli.context import CommandContext
from mcp_coder.cli.main import create_parser

_CLI = "mcp_coder.cli.commands.fix_conflict"


class TestExecuteFixConflict:
    """Tests for execute_fix_conflict."""

    @pytest.mark.parametrize("auto_merge", [True, False])
    @patch(f"{_CLI}.run_fix_conflict_workflow")
    def test_passes_context_fields(
        self, mock_workflow: MagicMock, auto_merge: bool
    ) -> None:
        """The context fields go to the workflow; its exit code is returned."""
        mock_workflow.return_value = 0
        ctx = CommandContext(
            project_dir=Path("/test/project"),
            provider="claude",
            mcp_config="/abs/.mcp.json",
            settings_file="/abs/x.json",
            auto_merge=auto_merge,
        )

        result = execute_fix_conflict(argparse.Namespace(), ctx)

        assert result == 0
        mock_workflow.assert_called_once_with(
            Path("/test/project"),
            "claude",
            "/abs/.mcp.json",
            "/abs/x.json",
            auto_merge=auto_merge,
        )

    @patch(f"{_CLI}.run_fix_conflict_workflow")
    def test_no_settings_passes_none(self, mock_workflow: MagicMock) -> None:
        """A context without settings passes None to the workflow."""
        mock_workflow.return_value = 0
        ctx = CommandContext(project_dir=Path("/test/project"), provider="claude")

        execute_fix_conflict(argparse.Namespace(), ctx)

        mock_workflow.assert_called_once_with(
            Path("/test/project"), "claude", None, None, auto_merge=False
        )

    @patch(f"{_CLI}.run_fix_conflict_workflow")
    def test_workflow_failure_returns_one(self, mock_workflow: MagicMock) -> None:
        """A non-zero workflow result is passed through."""
        mock_workflow.return_value = 1
        ctx = CommandContext(project_dir=Path("/test/project"), provider="claude")

        result = execute_fix_conflict(argparse.Namespace(), ctx)

        assert result == 1


class TestFixConflictCliIntegration:
    """Smoke tests for CLI parser registration."""

    def test_fix_conflict_command_registered(self) -> None:
        """fix-conflict command is registered in the CLI parser."""
        parser = create_parser()
        args = parser.parse_args(["fix-conflict"])

        assert args.command == "fix-conflict"

    def test_fix_conflict_command_accepts_llm_args(self) -> None:
        """fix-conflict accepts --llm-method, --mcp-config and --settings."""
        parser = create_parser()
        args = parser.parse_args(
            [
                "fix-conflict",
                "--llm-method",
                "claude",
                "--mcp-config",
                ".mcp.json",
                "--settings",
                "s.json",
            ]
        )

        assert args.project_dir is None
        assert args.llm_method == "claude"
        assert args.mcp_config == ".mcp.json"
        assert args.settings == "s.json"


class TestFixConflictParser:
    """Tests for the fix-conflict subparser wiring."""

    def _parse(self, *args: str) -> argparse.Namespace:
        """Parse CLI args using the full parser."""
        parser = create_parser()
        return parser.parse_args(list(args))

    def test_fix_conflict_parses_with_llm_arguments(self) -> None:
        """fix-conflict has --project-dir and the LLM-related arguments."""
        args = self._parse("fix-conflict")
        assert args.command == "fix-conflict"
        assert hasattr(args, "project_dir")
        assert hasattr(args, "llm_method")
        assert hasattr(args, "mcp_config")
        assert hasattr(args, "settings")
