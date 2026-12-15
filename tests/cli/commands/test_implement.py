"""Tests for implement command functionality.

Context resolution and the error boundary run in the pipeline; see
``tests/cli/test_context.py`` and ``tests/cli/test_pipeline.py``.
"""

import argparse
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from mcp_coder.cli.commands.implement import execute_implement
from mcp_coder.cli.context import CommandContext
from mcp_coder.cli.main import create_parser

_WORKFLOW = "mcp_coder.cli.commands.implement.run_implement_workflow"


class TestExecuteImplement:
    """Tests for execute_implement: ctx fields reach the workflow."""

    @pytest.mark.parametrize(
        ("provider", "labels", "comments"),
        [("claude", False, False), ("langchain", True, True), ("claude", True, False)],
    )
    @patch(_WORKFLOW)
    def test_passes_context_fields(
        self, mock_run_workflow: Mock, provider: str, labels: bool, comments: bool
    ) -> None:
        """Every ctx field is passed to the workflow."""
        mock_run_workflow.return_value = 0
        ctx = CommandContext(
            project_dir=Path("/test/project"),
            provider=provider,
            mcp_config="/test/.mcp.json",
            settings_file="/test/settings.json",
            update_issue_labels=labels,
            post_issue_comments=comments,
        )

        result = execute_implement(argparse.Namespace(), ctx)

        assert result == 0
        mock_run_workflow.assert_called_once_with(
            Path("/test/project"),
            provider,
            "/test/.mcp.json",
            "/test/settings.json",
            labels,
            comments,
        )

    @patch(_WORKFLOW, return_value=1)
    def test_returns_workflow_exit_code(self, mock_run_workflow: Mock) -> None:
        """A failing workflow's exit code is returned unchanged."""
        ctx = CommandContext(project_dir=Path("/p"), provider="claude")

        assert execute_implement(argparse.Namespace(), ctx) == 1
        mock_run_workflow.assert_called_once_with(
            Path("/p"), "claude", None, None, False, False
        )


class TestImplementCommandError:
    """Test error handling scenarios for implement command."""

    def test_implement_command_is_implemented(self) -> None:
        """Test that implement command is now implemented in main CLI.

        This test verifies that the implement command has been successfully added to the CLI.
        """
        parser = create_parser()

        # Check if implement subcommand exists in parser
        subparsers_actions = [
            action
            for action in parser._actions
            if isinstance(action, argparse._SubParsersAction)
        ]

        assert subparsers_actions, "No subparsers found in CLI parser"

        subparser = subparsers_actions[0]
        # Check if 'implement' is in the choices
        assert "implement" in subparser.choices, (
            "implement command should be implemented in main.py"
        )

        # Verify the implement parser has the expected arguments
        implement_parser = subparser.choices["implement"]

        # Parse a test argument to verify structure
        test_args = implement_parser.parse_args(["--llm-method", "claude"])
        assert hasattr(test_args, "project_dir")
        assert hasattr(test_args, "llm_method")
        assert test_args.llm_method == "claude"

    @patch("mcp_coder.cli.context.resolve_project_dir")
    @patch("sys.argv", ["mcp-coder", "implement", "--project-dir", "/nonexistent"])
    def test_implement_command_with_invalid_project_dir(
        self, mock_resolve_dir: Mock
    ) -> None:
        """A SystemExit from project dir resolution passes through main()."""
        from mcp_coder.cli.main import main

        # Mock resolve_project_dir to raise SystemExit for invalid path
        mock_resolve_dir.side_effect = SystemExit(1)

        with pytest.raises(SystemExit) as exc_info:
            main()

        # Should exit with code 1 for invalid project directory
        assert exc_info.value.code == 1

        mock_resolve_dir.assert_called_once_with("/nonexistent")


class TestBooleanOptionalFlags:
    """Tests for --update-issue-labels and --post-issue-comments flags."""

    def _parse(self, *args: str) -> argparse.Namespace:
        """Parse CLI args using the full parser."""
        parser = create_parser()
        return parser.parse_args(list(args))

    def test_update_issue_labels_default_none(self) -> None:
        """implement with no flag gives update_issue_labels=None."""
        args = self._parse("implement")
        assert args.update_issue_labels is None

    def test_update_issue_labels_true(self) -> None:
        """--update-issue-labels sets True."""
        args = self._parse("implement", "--update-issue-labels")
        assert args.update_issue_labels is True

    def test_update_issue_labels_false(self) -> None:
        """--no-update-issue-labels sets False."""
        args = self._parse("implement", "--no-update-issue-labels")
        assert args.update_issue_labels is False

    def test_post_issue_comments_default_none(self) -> None:
        """implement with no flag gives post_issue_comments=None."""
        args = self._parse("implement")
        assert args.post_issue_comments is None

    def test_post_issue_comments_true(self) -> None:
        """--post-issue-comments sets True."""
        args = self._parse("implement", "--post-issue-comments")
        assert args.post_issue_comments is True

    def test_post_issue_comments_false(self) -> None:
        """--no-post-issue-comments sets False."""
        args = self._parse("implement", "--no-post-issue-comments")
        assert args.post_issue_comments is False

    def test_old_update_labels_flag_removed(self) -> None:
        """--update-labels is no longer recognized."""
        with pytest.raises(SystemExit):
            self._parse("implement", "--update-labels")

    def test_flags_present_on_all_three_parsers(self) -> None:
        """implement, create-plan, and create-pr all have both flags."""
        for cmd_args in (
            ["implement"],
            ["create-plan", "42"],
            ["create-pr"],
        ):
            args = self._parse(*cmd_args)
            assert hasattr(args, "update_issue_labels"), (
                f"{cmd_args[0]} missing update_issue_labels"
            )
            assert hasattr(args, "post_issue_comments"), (
                f"{cmd_args[0]} missing post_issue_comments"
            )
            assert args.update_issue_labels is None
            assert args.post_issue_comments is None
