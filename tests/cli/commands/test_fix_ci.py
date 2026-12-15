"""Tests for the fix-ci CLI command handler.

Context resolution (including ``--auto-merge``) and the error boundary run in
the pipeline; see ``tests/cli/test_context.py`` and ``tests/cli/test_pipeline.py``.
"""

import argparse
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from mcp_coder.cli.commands.fix_ci import execute_fix_ci
from mcp_coder.cli.context import CommandContext
from mcp_coder.cli.main import create_parser

_WORKFLOW = "mcp_coder.cli.commands.fix_ci.run_fix_ci_workflow"


class TestExecuteFixCi:
    """Tests for execute_fix_ci: ctx fields reach the workflow."""

    @pytest.mark.parametrize("auto_merge", [True, False])
    @patch(_WORKFLOW)
    def test_passes_context_fields(
        self, mock_run_workflow: Mock, auto_merge: bool
    ) -> None:
        """Every ctx field, auto_merge included, is passed to the workflow."""
        mock_run_workflow.return_value = 0
        ctx = CommandContext(
            project_dir=Path("/test/project"),
            provider="claude",
            mcp_config="/test/.mcp.json",
            settings_file="/test/settings.json",
            update_issue_labels=True,
            post_issue_comments=False,
            auto_merge=auto_merge,
        )

        result = execute_fix_ci(argparse.Namespace(), ctx)

        assert result == 0
        mock_run_workflow.assert_called_once_with(
            Path("/test/project"),
            "claude",
            "/test/.mcp.json",
            "/test/settings.json",
            True,
            False,
            auto_merge=auto_merge,
        )

    @patch(_WORKFLOW, return_value=1)
    def test_returns_workflow_exit_code(self, mock_run_workflow: Mock) -> None:
        """A non-zero workflow result is passed through."""
        ctx = CommandContext(project_dir=Path("/p"), provider="claude")

        assert execute_fix_ci(argparse.Namespace(), ctx) == 1
        mock_run_workflow.assert_called_once_with(
            Path("/p"), "claude", None, None, False, False, auto_merge=False
        )


class TestFixCiCliIntegration:
    """Smoke tests for CLI parser registration."""

    def test_fix_ci_command_registered(self) -> None:
        """fix-ci command is registered in the CLI parser."""
        parser = create_parser()
        args = parser.parse_args(["fix-ci"])

        assert args.command == "fix-ci"

    def test_fix_ci_command_has_llm_arguments(self) -> None:
        """fix-ci has --project-dir plus the LLM-related arguments."""
        parser = create_parser()
        args = parser.parse_args(["fix-ci"])

        assert hasattr(args, "project_dir")
        assert hasattr(args, "llm_method")
        assert hasattr(args, "mcp_config")
        assert hasattr(args, "settings")


class TestFixCiParser:
    """Tests for the fix-ci subparser wiring."""

    def _parse(self, *args: str) -> argparse.Namespace:
        """Parse CLI args using the full parser."""
        parser = create_parser()
        return parser.parse_args(list(args))

    def test_fix_ci_parses_with_llm_arguments(self) -> None:
        """fix-ci has --project-dir and the LLM-related arguments."""
        args = self._parse("fix-ci")
        assert args.command == "fix-ci"
        assert hasattr(args, "project_dir")
        assert hasattr(args, "llm_method") is True
