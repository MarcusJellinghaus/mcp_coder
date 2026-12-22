"""CLI tests for coordinator/issue_stats.py - Argument parsing and execute function.

Tests cover:
- Argument parsing for issue-stats subcommand
- execute_coordinator_issue_stats function
"""

import argparse
import logging
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.config.label_config import catalogue_from_config
from mcp_coder.mcp_workspace_github import IssueData
from tests.github_factories import make_issue_data
from tests.label_data import minimal_labels_config

ISSUE_STATS_LOGIC = "mcp_coder.workflows.coordinator.issue_stats"


class TestParseArguments:
    """Test argument parsing for issue-stats (now under gh-tool)."""

    def test_default_values(self) -> None:
        """Test that default values are correctly set."""
        from mcp_coder.cli.main import create_parser

        parser = create_parser()
        args = parser.parse_args(["gh-tool", "issue-stats"])

        assert args.command == "gh-tool"
        assert args.gh_tool_subcommand == "issue-stats"
        assert args.filter == "all"
        assert args.details is False
        assert args.project_dir is None

    def test_filter_human(self) -> None:
        """Test --filter human argument."""
        from mcp_coder.cli.main import create_parser

        parser = create_parser()
        args = parser.parse_args(["gh-tool", "issue-stats", "--filter", "human"])

        assert args.filter == "human"

    def test_filter_bot(self) -> None:
        """Test --filter bot argument."""
        from mcp_coder.cli.main import create_parser

        parser = create_parser()
        args = parser.parse_args(["gh-tool", "issue-stats", "--filter", "bot"])

        assert args.filter == "bot"

    def test_filter_case_insensitive(self) -> None:
        """Test --filter is case insensitive."""
        from mcp_coder.cli.main import create_parser

        parser = create_parser()

        # Test uppercase
        args = parser.parse_args(["gh-tool", "issue-stats", "--filter", "HUMAN"])
        assert args.filter == "human"

        # Test mixed case
        args = parser.parse_args(["gh-tool", "issue-stats", "--filter", "Bot"])
        assert args.filter == "bot"

    def test_details_flag(self) -> None:
        """Test --details flag."""
        from mcp_coder.cli.main import create_parser

        parser = create_parser()
        args = parser.parse_args(["gh-tool", "issue-stats", "--details"])

        assert args.details is True

    def test_project_dir_argument(self) -> None:
        """Test --project-dir argument."""
        from mcp_coder.cli.main import create_parser

        parser = create_parser()
        args = parser.parse_args(
            ["gh-tool", "issue-stats", "--project-dir", "/path/to/project"]
        )

        assert args.project_dir == "/path/to/project"

    def test_combined_arguments(self) -> None:
        """Test combining multiple arguments."""
        from mcp_coder.cli.main import create_parser

        parser = create_parser()
        args = parser.parse_args(
            [
                "gh-tool",
                "issue-stats",
                "--filter",
                "bot",
                "--details",
                "--project-dir",
                "/my/repo",
            ]
        )

        assert args.filter == "bot"
        assert args.details is True
        assert args.project_dir == "/my/repo"


class TestExecuteCoordinatorIssueStats:
    """Test execute_coordinator_issue_stats function."""

    @pytest.fixture
    def test_labels_config(self) -> dict[str, Any]:
        """Create a test labels configuration."""
        return {
            "workflow_labels": [
                {
                    "name": "status-01:created",
                    "category": "human_action",
                    "internal_id": "created",
                },
                {
                    "name": "status-04:plan-review",
                    "category": "human_action",
                    "internal_id": "plan_review",
                },
                {
                    "name": "status-02:awaiting-planning",
                    "category": "bot_pickup",
                    "internal_id": "awaiting_planning",
                },
                {
                    "name": "status-06:implementing",
                    "category": "bot_busy",
                    "internal_id": "implementing",
                },
            ],
            "ignore_labels": [{"name": "on hold"}, {"name": "wontfix"}],
        }

    def test_returns_zero_on_success(
        self, tmp_path: Path, test_labels_config: dict[str, Any]
    ) -> None:
        """Test that function returns 0 on success."""
        from mcp_coder.cli.commands.coordinator.issue_stats import (
            execute_coordinator_issue_stats,
        )

        # Create a mock git repository
        git_dir = tmp_path / ".git"
        git_dir.mkdir()

        args = argparse.Namespace(
            project_dir=str(tmp_path),
            filter="all",
            details=False,
        )

        # Mock the dependencies
        with (
            patch(
                "mcp_coder.workflows.coordinator.issue_stats.get_repository_identifier"
            ) as mock_get_id,
            patch(
                "mcp_coder.workflows.coordinator.issue_stats.get_labels_config_path"
            ) as mock_config_path,
            patch(
                "mcp_coder.workflows.coordinator.issue_stats.load_labels_config"
            ) as mock_load_config,
            patch(
                "mcp_coder.workflows.coordinator.issue_stats.IssueManager"
            ) as mock_issue_manager,
        ):
            mock_get_id.return_value = MagicMock(
                https_url="https://github.com/owner/repo"
            )
            mock_config_path.return_value = Path("/fake/labels.json")
            mock_load_config.return_value = test_labels_config
            mock_issue_manager.return_value.list_issues.return_value = []

            result = execute_coordinator_issue_stats(args)

            assert result == 0

    def test_returns_one_on_error(self, tmp_path: Path) -> None:
        """Test that function returns 1 on error."""
        from mcp_coder.cli.commands.coordinator.issue_stats import (
            execute_coordinator_issue_stats,
        )

        # Non-existent directory
        args = argparse.Namespace(
            project_dir=str(tmp_path / "nonexistent"),
            filter="all",
            details=False,
        )

        result = execute_coordinator_issue_stats(args)

        assert result == 1

    def test_applies_filter_argument(
        self, tmp_path: Path, test_labels_config: dict[str, Any]
    ) -> None:
        """Test that filter argument is applied correctly."""
        from mcp_coder.cli.commands.coordinator.issue_stats import (
            execute_coordinator_issue_stats,
        )

        # Create a mock git repository
        git_dir = tmp_path / ".git"
        git_dir.mkdir()

        args = argparse.Namespace(
            project_dir=str(tmp_path),
            filter="human",
            details=False,
        )

        with (
            patch(
                "mcp_coder.workflows.coordinator.issue_stats.get_repository_identifier"
            ) as mock_get_id,
            patch(
                "mcp_coder.workflows.coordinator.issue_stats.get_labels_config_path"
            ) as mock_config_path,
            patch(
                "mcp_coder.workflows.coordinator.issue_stats.load_labels_config"
            ) as mock_load_config,
            patch(
                "mcp_coder.workflows.coordinator.issue_stats.IssueManager"
            ) as mock_issue_manager,
            patch(
                "mcp_coder.workflows.coordinator.issue_stats.display_statistics"
            ) as mock_display,
        ):
            mock_get_id.return_value = MagicMock(
                https_url="https://github.com/owner/repo"
            )
            mock_config_path.return_value = Path("/fake/labels.json")
            mock_load_config.return_value = test_labels_config
            mock_issue_manager.return_value.list_issues.return_value = []

            execute_coordinator_issue_stats(args)

            # Verify display_statistics was called with correct filter
            mock_display.assert_called_once()
            call_kwargs = mock_display.call_args
            assert call_kwargs[1]["filter_category"] == "human"

    def test_applies_details_argument(
        self, tmp_path: Path, test_labels_config: dict[str, Any]
    ) -> None:
        """Test that details argument is applied correctly."""
        from mcp_coder.cli.commands.coordinator.issue_stats import (
            execute_coordinator_issue_stats,
        )

        # Create a mock git repository
        git_dir = tmp_path / ".git"
        git_dir.mkdir()

        args = argparse.Namespace(
            project_dir=str(tmp_path),
            filter="all",
            details=True,
        )

        with (
            patch(
                "mcp_coder.workflows.coordinator.issue_stats.get_repository_identifier"
            ) as mock_get_id,
            patch(
                "mcp_coder.workflows.coordinator.issue_stats.get_labels_config_path"
            ) as mock_config_path,
            patch(
                "mcp_coder.workflows.coordinator.issue_stats.load_labels_config"
            ) as mock_load_config,
            patch(
                "mcp_coder.workflows.coordinator.issue_stats.IssueManager"
            ) as mock_issue_manager,
            patch(
                "mcp_coder.workflows.coordinator.issue_stats.display_statistics"
            ) as mock_display,
        ):
            mock_get_id.return_value = MagicMock(
                https_url="https://github.com/owner/repo"
            )
            mock_config_path.return_value = Path("/fake/labels.json")
            mock_load_config.return_value = test_labels_config
            mock_issue_manager.return_value.list_issues.return_value = []

            execute_coordinator_issue_stats(args)

            # Verify display_statistics was called with details=True
            mock_display.assert_called_once()
            call_kwargs = mock_display.call_args
            assert call_kwargs[1]["show_details"] is True

    @staticmethod
    def _run(
        tmp_path: Path, labels_config: dict[str, Any], issues: list[IssueData]
    ) -> int:
        """Run execute_coordinator_issue_stats with mocked repo, config and issues."""
        from mcp_coder.cli.commands.coordinator.issue_stats import (
            execute_coordinator_issue_stats,
        )

        (tmp_path / ".git").mkdir()
        args = argparse.Namespace(
            project_dir=str(tmp_path), filter="all", details=False
        )
        catalogue_config = minimal_labels_config()
        catalogue_config["ignore_labels"] = [
            {"name": label["name"], "color": "cccccc", "description": label["name"]}
            for label in labels_config.get("ignore_labels", [])
        ]

        with (
            patch(f"{ISSUE_STATS_LOGIC}.get_repository_identifier") as mock_get_id,
            patch(f"{ISSUE_STATS_LOGIC}.get_labels_config_path") as mock_config_path,
            patch(f"{ISSUE_STATS_LOGIC}.load_labels_config") as mock_load_config,
            patch(
                f"{ISSUE_STATS_LOGIC}.load_label_catalogue",
                lambda: catalogue_from_config(catalogue_config),
            ),
            patch(f"{ISSUE_STATS_LOGIC}.IssueManager") as mock_issue_manager,
            patch(f"{ISSUE_STATS_LOGIC}.display_statistics"),
        ):
            mock_get_id.return_value = MagicMock(
                https_url="https://github.com/owner/repo"
            )
            mock_config_path.return_value = Path("/fake/labels.json")
            mock_load_config.return_value = labels_config
            mock_issue_manager.return_value.list_issues.return_value = issues

            return execute_coordinator_issue_stats(args)

    def test_logs_label_and_native_blocker_counts(
        self,
        tmp_path: Path,
        test_labels_config: dict[str, Any],
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """An issue with both a label and a native blocker counts under labels."""
        issues = [
            make_issue_data(number=1, labels=["status-01:created", "on hold"]),
            make_issue_data(number=2, labels=["status-01:created"], blocked_by_open=1),
            make_issue_data(
                number=3, labels=["status-01:created", "wontfix"], blocked_by_open=2
            ),
            make_issue_data(number=4, labels=["status-01:created"]),
        ]

        with caplog.at_level(logging.INFO, logger=ISSUE_STATS_LOGIC):
            assert self._run(tmp_path, test_labels_config, issues) == 0

        assert (
            "Filtered to 1 issues (ignored 2 with labels: ['on hold', 'wontfix'], "
            "1 blocked by dependency)"
        ) in caplog.text

    def test_logs_native_blocker_count_without_ignore_labels(
        self,
        tmp_path: Path,
        test_labels_config: dict[str, Any],
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """The filter line is logged when only native blockers were filtered."""
        config = {**test_labels_config, "ignore_labels": []}
        issues = [
            make_issue_data(number=1, labels=["status-01:created"], blocked_by_open=1)
        ]

        with caplog.at_level(logging.INFO, logger=ISSUE_STATS_LOGIC):
            assert self._run(tmp_path, config, issues) == 0

        assert "ignored 0 with labels: [], 1 blocked by dependency" in caplog.text

    def test_no_filter_line_without_ignore_labels_or_blockers(
        self,
        tmp_path: Path,
        test_labels_config: dict[str, Any],
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Nothing to filter and no ignore labels configured: no filter line."""
        config = {**test_labels_config, "ignore_labels": []}
        issues = [make_issue_data(number=1, labels=["status-01:created"])]

        with caplog.at_level(logging.INFO, logger=ISSUE_STATS_LOGIC):
            assert self._run(tmp_path, config, issues) == 0

        assert "Filtered to" not in caplog.text
