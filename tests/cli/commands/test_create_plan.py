"""Tests for create-plan CLI command handler.

Context resolution and the error boundary run in the pipeline; see
``tests/cli/test_context.py`` and ``tests/cli/test_pipeline.py``.
"""

import argparse
from pathlib import Path
from unittest.mock import MagicMock, patch

from mcp_coder.cli.commands.create_plan import execute_create_plan
from mcp_coder.cli.context import CommandContext


class TestExecuteCreatePlan:
    """Test execute_create_plan CLI command handler."""

    @patch("mcp_coder.cli.commands.create_plan.run_create_plan_workflow")
    def test_passes_issue_number_and_context(self, mock_workflow: MagicMock) -> None:
        """The handler passes args.issue_number and every ctx field to the workflow."""
        mock_workflow.return_value = 0
        args = argparse.Namespace(issue_number=123)
        ctx = CommandContext(
            project_dir=Path("/test/project"),
            provider="claude",
            mcp_config="/test/.mcp.json",
            settings_file="/test/settings.json",
            update_issue_labels=True,
            post_issue_comments=False,
        )

        result = execute_create_plan(args, ctx)

        assert result == 0
        mock_workflow.assert_called_once_with(
            123,
            Path("/test/project"),
            "claude",
            "/test/.mcp.json",
            "/test/settings.json",
            True,
            False,
        )

    @patch(
        "mcp_coder.cli.commands.create_plan.run_create_plan_workflow", return_value=1
    )
    def test_returns_workflow_exit_code(self, _mock_workflow: MagicMock) -> None:
        """A failing workflow's exit code is returned unchanged."""
        args = argparse.Namespace(issue_number=7)
        ctx = CommandContext(project_dir=Path("/p"), provider="claude")

        assert execute_create_plan(args, ctx) == 1
