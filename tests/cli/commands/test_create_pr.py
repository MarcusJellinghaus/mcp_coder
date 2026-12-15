"""Tests for create-pr command functionality.

Context resolution (including ``--auto-merge``) and the error boundary run in
the pipeline; see ``tests/cli/test_context.py`` and ``tests/cli/test_pipeline.py``.
"""

import argparse
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from mcp_coder.cli.commands.create_pr import execute_create_pr
from mcp_coder.cli.context import CommandContext

_WORKFLOW = "mcp_coder.cli.commands.create_pr.run_create_pr_workflow"


class TestExecuteCreatePr:
    """Tests for execute_create_pr: ctx fields reach the workflow."""

    @pytest.mark.parametrize("auto_merge", [True, False])
    @pytest.mark.parametrize("provider", ["claude", "langchain"])
    @patch(_WORKFLOW)
    def test_passes_context_fields(
        self, mock_run_workflow: Mock, provider: str, auto_merge: bool
    ) -> None:
        """Every ctx field, auto_merge included, is passed to the workflow."""
        mock_run_workflow.return_value = 0
        ctx = CommandContext(
            project_dir=Path("/test/project"),
            provider=provider,
            mcp_config="/test/.mcp.json",
            settings_file="/test/settings.json",
            update_issue_labels=True,
            post_issue_comments=False,
            auto_merge=auto_merge,
        )

        result = execute_create_pr(argparse.Namespace(), ctx)

        assert result == 0
        mock_run_workflow.assert_called_once_with(
            Path("/test/project"),
            provider,
            "/test/.mcp.json",
            "/test/settings.json",
            True,
            False,
            auto_merge=auto_merge,
        )

    @patch(_WORKFLOW, return_value=1)
    def test_returns_workflow_exit_code(self, mock_run_workflow: Mock) -> None:
        """A failing workflow's exit code is returned unchanged."""
        ctx = CommandContext(project_dir=Path("/p"), provider="claude")

        assert execute_create_pr(argparse.Namespace(), ctx) == 1
        mock_run_workflow.assert_called_once_with(
            Path("/p"), "claude", None, None, False, False, auto_merge=False
        )


class TestCreatePrCliIntegration:
    """Smoke tests for CLI integration.

    Note: These tests verify that the create-pr command is properly registered
    in the CLI parser. They require the package to be reinstalled after changes
    to src/mcp_coder/cli/main.py.
    """

    def test_create_pr_command_registered(self) -> None:
        """Test that create-pr command is registered in CLI."""
        from mcp_coder.cli.main import create_parser

        parser = create_parser()

        # Parse with create-pr command (without --help to avoid SystemExit)
        args = parser.parse_args(["create-pr"])

        # Should not raise exception
        assert args.command == "create-pr"

    def test_create_pr_command_has_required_arguments(self) -> None:
        """Test that create-pr command has expected arguments."""
        from mcp_coder.cli.main import create_parser

        parser = create_parser()
        args = parser.parse_args(["create-pr"])

        # Check arguments exist
        assert hasattr(args, "project_dir")
        assert hasattr(args, "llm_method")

        # Check defaults
        assert args.project_dir is None
        assert args.llm_method is None  # None = resolve at runtime from config
