"""Tests for the analyse-issue CLI command handler and its arguments.

Context resolution and the error boundary run in the pipeline; see
``tests/cli/test_context.py`` and ``tests/cli/test_pipeline.py``.
"""

import argparse
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.cli.commands.analyse_issue import (
    configure_analyse_issue,
    execute_analyse_issue,
)
from mcp_coder.cli.context import CommandContext

_WORKFLOW = "mcp_coder.cli.commands.analyse_issue.run_analyse_issue_workflow"


def _ctx(labels: bool, comments: bool) -> CommandContext:
    return CommandContext(
        project_dir=Path("/test/project"),
        provider="claude",
        mcp_config="/test/.mcp.json",
        settings_file="/test/settings.json",
        update_issue_labels=labels,
        post_issue_comments=comments,
    )


class TestExecuteAnalyseIssue:
    """Test execute_analyse_issue CLI command handler."""

    @pytest.mark.parametrize(
        ("labels", "comments"), [(False, True), (True, False), (False, False)]
    )
    def test_refuses_when_a_flag_is_off(
        self, labels: bool, comments: bool, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Labels or comments switched off → exit 1, the workflow never starts."""
        args = argparse.Namespace(issue_number=5, auto_approve=False)
        with patch(_WORKFLOW) as mock_workflow:
            assert execute_analyse_issue(args, _ctx(labels, comments)) == 1

        mock_workflow.assert_not_called()
        assert "update_issue_labels and post_issue_comments" in caplog.text

    @pytest.mark.parametrize("auto_approve", [False, True])
    @patch(_WORKFLOW, return_value=0)
    def test_passes_issue_number_and_context(
        self, mock_workflow: MagicMock, auto_approve: bool
    ) -> None:
        """Both flags on → the workflow gets the issue number, ctx and the mode."""
        args = argparse.Namespace(issue_number=123, auto_approve=auto_approve)

        assert execute_analyse_issue(args, _ctx(True, True)) == 0
        mock_workflow.assert_called_once_with(
            123,
            Path("/test/project"),
            "claude",
            "/test/.mcp.json",
            "/test/settings.json",
            auto_approve=auto_approve,
        )

    @patch(_WORKFLOW, return_value=1)
    def test_returns_workflow_exit_code(self, _mock_workflow: MagicMock) -> None:
        """A failing workflow's exit code is returned unchanged."""
        args = argparse.Namespace(issue_number=7, auto_approve=False)

        assert execute_analyse_issue(args, _ctx(True, True)) == 1


class TestConfigureAnalyseIssue:
    """Test configure_analyse_issue argument setup."""

    @staticmethod
    def _parser() -> argparse.ArgumentParser:
        parser = argparse.ArgumentParser(prog="analyse-issue")
        configure_analyse_issue(parser)
        return parser

    def test_parses_issue_number(self) -> None:
        """The positional issue number is parsed as int."""
        args = self._parser().parse_args(["5"])
        assert args.issue_number == 5

    def test_auto_approve_defaults_to_false(self) -> None:
        """Without the option the normal mode runs."""
        assert self._parser().parse_args(["5"]).auto_approve is False

    def test_auto_approve_parses(self) -> None:
        """``--auto-approve`` switches the auto mode on."""
        assert self._parser().parse_args(["5", "--auto-approve"]).auto_approve is True

    def test_has_no_issue_interaction_flags(self) -> None:
        """Only the repo config switches labels and comments on."""
        options = self._parser()._option_string_actions
        assert "--update-issue-labels" not in options
        assert "--post-issue-comments" not in options
        assert "--project-dir" in options

    def test_epilog_names_config_requirement(self) -> None:
        """The epilog says labels and comments must be on in config.toml."""
        assert "config.toml" in (self._parser().epilog or "")
