"""Tests for the review-plan / review-implementation CLI commands.

These verify the thin command layer over ``run_review_workflow``: both verbs
forward the right :class:`ReviewConfig` plus the resolved context fields and
propagate the workflow return code. Context resolution and the error boundary
run in the pipeline; see ``tests/cli/test_context.py`` and
``tests/cli/test_pipeline.py``.
"""

import argparse
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from mcp_coder.cli.commands.review import (
    execute_review_implementation,
    execute_review_plan,
)
from mcp_coder.cli.context import CommandContext
from mcp_coder.cli.main import create_parser
from mcp_coder.cli.registry import ENTRIES
from mcp_coder.workflows.review.config import (
    REVIEW_IMPLEMENTATION,
    REVIEW_PLAN,
    ReviewConfig,
)

_WORKFLOW = "mcp_coder.cli.commands.review.run_review_workflow"


def _make_ctx(*, labels: bool = False, comments: bool = False) -> CommandContext:
    """Build a resolved context for the review handlers."""
    return CommandContext(
        project_dir=Path("/test/project"),
        provider="claude",
        mcp_config="/test/.mcp.json",
        settings_file="/test/settings.json",
        update_issue_labels=labels,
        post_issue_comments=comments,
    )


class TestExecuteReview:
    """Tests for execute_review_plan / execute_review_implementation."""

    @patch(_WORKFLOW)
    def test_execute_review_plan_forwards_config_and_params(
        self, mock_run_workflow: Mock
    ) -> None:
        """review-plan passes REVIEW_PLAN and the ctx fields; return propagates."""
        mock_run_workflow.return_value = 0

        result = execute_review_plan(argparse.Namespace(), _make_ctx())

        assert result == 0
        mock_run_workflow.assert_called_once_with(
            REVIEW_PLAN,
            Path("/test/project"),
            "claude",
            "/test/.mcp.json",
            "/test/settings.json",
            False,
            False,
        )

    @patch(_WORKFLOW)
    def test_execute_review_implementation_forwards_config(
        self, mock_run_workflow: Mock
    ) -> None:
        """review-implementation passes REVIEW_IMPLEMENTATION; return propagates."""
        mock_run_workflow.return_value = 1

        ctx = _make_ctx(labels=True, comments=True)
        result = execute_review_implementation(argparse.Namespace(), ctx)

        assert result == 1
        mock_run_workflow.assert_called_once_with(
            REVIEW_IMPLEMENTATION,
            Path("/test/project"),
            "claude",
            "/test/.mcp.json",
            "/test/settings.json",
            True,
            True,
        )

    @pytest.mark.parametrize(
        ("config", "handler"),
        [
            (REVIEW_PLAN, "execute_review_plan"),
            (REVIEW_IMPLEMENTATION, "execute_review_implementation"),
        ],
    )
    def test_registry_name_matches_review_config(
        self, config: ReviewConfig, handler: str
    ) -> None:
        """The registry entry named ``config.name`` runs the matching handler.

        The pipeline logs startup, crash logging and errors under the registry
        name, so it must equal ``ReviewConfig.name``.
        """
        entry = ENTRIES[config.name]
        assert entry.handler == f"mcp_coder.cli.commands.review:{handler}"
        assert entry.context == "workflow"


class TestReviewParsers:
    """Tests for the review-plan / review-implementation argument parsers."""

    def _parse(self, *args: str) -> argparse.Namespace:
        """Parse CLI args using the full parser."""
        parser = create_parser()
        return parser.parse_args(list(args))

    def test_review_plan_parses(self) -> None:
        """`mcp-coder review-plan` parses with the shared defaults."""
        args = self._parse("review-plan")
        assert args.command == "review-plan"
        assert args.project_dir is None
        assert args.llm_method is None
        assert args.update_issue_labels is None
        assert args.post_issue_comments is None

    def test_review_implementation_parses(self) -> None:
        """`mcp-coder review-implementation` parses with the shared defaults."""
        args = self._parse("review-implementation")
        assert args.command == "review-implementation"
        assert args.update_issue_labels is None
        assert args.post_issue_comments is None

    def test_no_update_issue_labels_flag(self) -> None:
        """--no-update-issue-labels sets the flag to False."""
        args = self._parse("review-plan", "--no-update-issue-labels")
        assert args.update_issue_labels is False

    def test_post_issue_comments_flag(self) -> None:
        """--post-issue-comments sets the flag to True."""
        args = self._parse("review-implementation", "--post-issue-comments")
        assert args.post_issue_comments is True

    def test_review_verbs_have_no_issue_positional(self) -> None:
        """The review verbs take no issue_number positional (branch-derived)."""
        with pytest.raises(SystemExit):
            self._parse("review-plan", "42")

    def test_shared_args_present(self) -> None:
        """Both verbs expose the shared project/llm/mcp/settings args."""
        for verb in ("review-plan", "review-implementation"):
            args = self._parse(verb, "--llm-method", "claude")
            assert args.llm_method == "claude"
            assert hasattr(args, "project_dir")
            assert hasattr(args, "mcp_config")
            assert hasattr(args, "settings")
