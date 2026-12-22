"""Unit tests for define_labels CLI command module.

Tests cover:
- WORKFLOW_LABELS constant validation and structure
- Color format validation
- Module load-time validation
- Project directory resolution and validation
- execute_define_labels() CLI command function

Note: Additional tests are split into separate modules:
- test_define_labels_validation.py - Validation and staleness detection tests
- test_define_labels_sync.py - Label change calculation tests
- test_define_labels_summary.py - Summary output tests
"""

import argparse
import logging
import re
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.cli.commands.define_labels import (
    execute_define_labels,
)
from mcp_coder.cli.main import create_parser
from mcp_coder.config.label_config import (
    LabelCatalogue,
    catalogue_from_config,
    load_label_catalogue,
)
from mcp_coder.workflows.utils import resolve_project_dir

_ACCESSOR = "mcp_coder.cli.commands.define_labels.load_label_catalogue"


def _one_label_catalogue() -> LabelCatalogue:
    """Return a catalogue holding only the default label ``status-01:created``."""
    return catalogue_from_config(
        {
            "workflow_labels": [
                {
                    "internal_id": "created",
                    "name": "status-01:created",
                    "color": "10b981",
                    "description": "Test",
                    "category": "human_action",
                    "default": True,
                }
            ]
        }
    )


_UNCHANGED: dict[str, list[str]] = {
    "created": [],
    "updated": [],
    "deleted": [],
    "unchanged": ["status-01:created"],
}


def _make_namespace(
    project_dir: str | None = None,
    dry_run: bool = False,
    init: bool = False,
    validate: bool = False,
    all_ops: bool = False,
    generate_github_actions: bool = False,
) -> argparse.Namespace:
    """Build an argparse.Namespace with all define-labels flags."""
    return argparse.Namespace(
        project_dir=project_dir,
        dry_run=dry_run,
        init=init,
        validate=validate,
        all=all_ops,
        generate_github_actions=generate_github_actions,
    )


class TestWorkflowLabelsFromConfig:
    """Test loading workflow labels from JSON config."""

    def test_load_workflow_labels_from_json(self) -> None:
        """Test that workflow labels can be loaded from JSON config."""
        statuses = list(load_label_catalogue().statuses.values())

        # Verify we have exactly 57 labels
        assert len(statuses) == 57, "Config should contain exactly 57 workflow labels"

        for i, label in enumerate(statuses, start=1):
            # Verify name format
            assert label.name.startswith("status-"), (
                f"Label {i} name should start with 'status-'"
            )

            # Verify color format (6-char hex without '#')
            assert len(label.color) == 6, f"Label {i} color should be 6 characters"
            assert re.match(r"^[0-9A-Fa-f]{6}$", label.color), (
                f"Label {i} color should be valid hex code"
            )

            # Verify description
            assert len(label.description) > 0, (
                f"Label {i} description should not be empty"
            )

    def test_workflow_labels_names_from_json(self) -> None:
        """Test that all expected workflow label names are present in JSON."""
        expected_names = [
            "status-01:created",
            "status-01b:analysed-awaiting-blocker",
            "status-02:awaiting-planning",
            "status-03:planning",
            "status-04:plan-review",
            "status-05:plan-ready",
            "status-06:implementing",
            "status-07:code-review",
            "status-08:ready-pr",
            "status-09:pr-creating",
            "status-10:pr-created",
            "status-71:merge-conflict",
            "status-72:fixing-merge-conflict",
            "status-73:merge-conflict-failed",
            "status-74:pr-merge-conflict",
            "status-81:failing-ci",
            "status-82:fixing-ci",
            "status-83:ci-fix-failed",
            "status-84:pr-ci-failed",
            "status-91:pr-review-comments",
            "status-03f-timeout:planning-llm-timeout",
            "status-03f-mcp:planning-mcp-unavailable",
            "status-03f-prereq:planning-prereq-failed",
            "status-03f:planning-failed",
            "status-06f:implementing-failed",
            "status-06f-prep:task-tracker-prep-failed",
            "status-06f-ci:ci-fix-needed",
            "status-06f-timeout:llm-timeout",
            "status-06f-mcp:mcp-unavailable",
            "status-06f-nochange:no-changes-after-retries",
            "status-06f-blocked:implementation-blocked",
            "status-09f-timeout:pr-creating-llm-timeout",
            "status-09f-mcp:pr-creating-mcp-unavailable",
            "status-09f:pr-creating-failed",
            "status-14:plan-review-bot",
            "status-14i:plan-reviewing",
            "status-17:code-review-bot",
            "status-17i:code-reviewing",
            "status-14f:plan-review-failed",
            "status-14f-timeout:plan-review-llm-timeout",
            "status-14f-mcp:plan-review-mcp-unavailable",
            "status-17f:code-review-failed",
            "status-17f-ci:code-review-ci-fix-needed",
            "status-17f-timeout:code-review-llm-timeout",
            "status-17f-mcp:code-review-mcp-unavailable",
            "status-17f-tasks:code-review-open-tasks",
            "status-17f-ci-unknown:code-review-ci-unknown",
            "status-11:issue-analysis-bot",
            "status-11a:issue-analysis-auto-bot",
            "status-11i:issue-analysing",
            "status-11ai:issue-analysing-auto",
            "status-11q:issue-your-turn",
            "status-11f:issue-analysis-failed",
            "status-11f-timeout:issue-analysis-llm-timeout",
            "status-11f-mcp:issue-analysis-mcp-unavailable",
            "status-99:merged",
            "status-99f:merge-failed",
        ]

        actual_names = list(load_label_catalogue().statuses)
        assert actual_names == expected_names, (
            "Workflow label names should match expected sequence"
        )

    def test_workflow_labels_valid_colors_from_json(self) -> None:
        """Test that all workflow label colors in JSON are valid hex."""
        for label in load_label_catalogue().statuses.values():
            assert re.match(r"^[0-9A-Fa-f]{6}$", label.color), (
                f"Label '{label.name}' color '{label.color}' should be valid 6-char hex"
            )


class TestWorkflowLabelsContent:
    """Test specific content and metadata of workflow labels."""

    def test_all_labels_have_descriptions(self) -> None:
        """Test that all labels have non-empty descriptions."""
        for label in load_label_catalogue().statuses.values():
            assert label.description.strip(), (
                f"Label '{label.name}' should have non-empty description"
            )

    def test_status_labels_cover_workflow_stages(self) -> None:
        """Test that labels cover the expected workflow stages."""
        # Check for key workflow stages
        names = list(load_label_catalogue().statuses)

        # Should have creation stage
        assert any("created" in name for name in names), "Should have 'created' stage"

        # Should have planning stages
        assert any("planning" in name for name in names), "Should have 'planning' stage"

        # Should have implementation stage
        assert any("implementing" in name for name in names), (
            "Should have 'implementing' stage"
        )

        # Should have review stage
        assert any("review" in name for name in names), "Should have 'review' stage"

        # Should have PR-related stages
        assert any("pr" in name for name in names), "Should have PR-related stages"

    def test_color_codes_are_github_compatible(self) -> None:
        """Test that all color codes follow GitHub API format (6-char hex without #)."""
        for label in load_label_catalogue().statuses.values():
            name = label.name
            color = label.color

            # GitHub API requires 6-char hex WITHOUT '#' prefix
            assert not color.startswith("#"), (
                f"Label '{name}' color should not have '#' prefix"
            )
            assert len(color) == 6, (
                f"Label '{name}' color should be exactly 6 characters"
            )
            assert color.isalnum(), f"Label '{name}' color should be alphanumeric"


class TestResolveProjectDir:
    """Test project directory resolution and validation."""

    @pytest.mark.git_integration
    def test_resolve_project_dir_current_directory(
        self, git_repo: tuple[Any, Path]
    ) -> None:
        """Test resolve_project_dir with None argument uses current directory."""
        _, project_dir = git_repo

        # Change to project directory and test with None
        with patch("pathlib.Path.cwd", return_value=project_dir):
            result = resolve_project_dir(None)
            assert result == project_dir.resolve(), (
                "Should return current directory when arg is None"
            )

    @pytest.mark.git_integration
    def test_resolve_project_dir_explicit_path(
        self, git_repo: tuple[Any, Path]
    ) -> None:
        """Test resolve_project_dir with explicit path argument."""
        _, project_dir = git_repo

        # Test with explicit path string
        result = resolve_project_dir(str(project_dir))
        assert result == project_dir.resolve(), (
            "Should return resolved path from argument"
        )

    def test_resolve_project_dir_nonexistent_directory(self) -> None:
        """Test resolve_project_dir raises ValueError for nonexistent directory."""
        nonexistent_path = "/nonexistent/path/that/does/not/exist"

        with pytest.raises(ValueError, match="does not exist"):
            resolve_project_dir(nonexistent_path)

    def test_resolve_project_dir_not_git_repository(self, tmp_path: Path) -> None:
        """Test resolve_project_dir raises ValueError for directory without .git."""
        # Create a directory without .git
        non_git_dir = tmp_path / "not_a_git_repo"
        non_git_dir.mkdir()

        with pytest.raises(ValueError, match="not a git repository"):
            resolve_project_dir(str(non_git_dir))

    def test_resolve_project_dir_file_instead_of_directory(
        self, tmp_path: Path
    ) -> None:
        """Test resolve_project_dir raises ValueError when path is a file."""
        # Create a file instead of a directory
        test_file = tmp_path / "test_file.txt"
        test_file.write_text("test content")

        with pytest.raises(ValueError, match="not a directory"):
            resolve_project_dir(str(test_file))

    @pytest.mark.git_integration
    def test_resolve_project_dir_relative_path(
        self, git_repo: tuple[Any, Path]
    ) -> None:
        """Test resolve_project_dir converts relative path to absolute."""
        _, project_dir = git_repo

        # Test with relative path - use explicit relative path to tmp git repo
        # We can't properly test "." because Path.resolve() accesses the real filesystem
        # Instead, test that the function returns an absolute path
        result = resolve_project_dir(str(project_dir))
        assert result.is_absolute(), "Should return absolute path"
        assert result == project_dir.resolve(), (
            "Should resolve to correct absolute path"
        )


class TestExecuteDefineLabels:
    """Test the CLI execute function - minimal tests for wiring."""

    @patch("mcp_coder.cli.commands.define_labels.IssueManager")
    @patch("mcp_coder.cli.commands.define_labels.apply_labels")
    @patch(_ACCESSOR, side_effect=_one_label_catalogue)
    @patch("mcp_coder.cli.commands.define_labels.resolve_project_dir")
    def test_execute_define_labels_dry_run_returns_zero(
        self,
        mock_resolve_dir: MagicMock,
        _mock_load_catalogue: MagicMock,
        mock_apply_labels: MagicMock,
        mock_issue_manager: MagicMock,
        tmp_path: Path,
    ) -> None:
        """Test successful dry-run execution returns 0."""
        # Setup mocks
        project_dir = tmp_path / "project"
        project_dir.mkdir()
        mock_resolve_dir.return_value = project_dir
        mock_apply_labels.return_value = _UNCHANGED
        # Setup IssueManager mock to return empty issues list
        mock_issue_manager_instance = MagicMock()
        mock_issue_manager_instance.list_issues.return_value = []
        mock_issue_manager.return_value = mock_issue_manager_instance

        args = _make_namespace(
            project_dir=str(project_dir),
            dry_run=True,
        )

        result = execute_define_labels(args)

        assert result == 0
        mock_resolve_dir.assert_called_once_with(str(project_dir))
        mock_apply_labels.assert_called_once()
        # Verify dry_run was passed
        call_kwargs = mock_apply_labels.call_args[1]
        assert call_kwargs["dry_run"] is True

    @patch("mcp_coder.cli.commands.define_labels.resolve_project_dir")
    def test_execute_define_labels_invalid_dir_returns_one(
        self,
        mock_resolve_dir: MagicMock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Test invalid project dir returns 1."""
        # Setup mock to raise ValueError (invalid directory)
        mock_resolve_dir.side_effect = ValueError("Project directory does not exist")

        args = _make_namespace(
            project_dir="/invalid/path",
        )

        with caplog.at_level(logging.ERROR):
            result = execute_define_labels(args)

        assert result == 1
        assert "does not exist" in caplog.text


class TestFlagGating:
    """Test that --init, --validate, --all flags gate IssueManager usage."""

    @patch("mcp_coder.cli.commands.define_labels.IssueManager")
    @patch("mcp_coder.cli.commands.define_labels.apply_labels")
    @patch(_ACCESSOR, side_effect=_one_label_catalogue)
    @patch("mcp_coder.cli.commands.define_labels.resolve_project_dir")
    def test_no_flags_skips_issue_manager(
        self,
        mock_resolve_dir: MagicMock,
        _mock_load_catalogue: MagicMock,
        mock_apply_labels: MagicMock,
        mock_issue_manager: MagicMock,
        tmp_path: Path,
    ) -> None:
        """Without --init or --validate, IssueManager is never created."""
        project_dir = tmp_path / "project"
        project_dir.mkdir()
        mock_resolve_dir.return_value = project_dir
        mock_apply_labels.return_value = _UNCHANGED

        args = _make_namespace(project_dir=str(project_dir))
        result = execute_define_labels(args)

        assert result == 0
        mock_issue_manager.assert_not_called()

    @patch("mcp_coder.cli.commands.define_labels.IssueManager")
    @patch("mcp_coder.cli.commands.define_labels.apply_labels")
    @patch(_ACCESSOR, side_effect=_one_label_catalogue)
    @patch("mcp_coder.cli.commands.define_labels.resolve_project_dir")
    def test_init_flag_creates_issue_manager(
        self,
        mock_resolve_dir: MagicMock,
        _mock_load_catalogue: MagicMock,
        mock_apply_labels: MagicMock,
        mock_issue_manager: MagicMock,
        tmp_path: Path,
    ) -> None:
        """With --init, IssueManager is created and initialize_issues called."""
        project_dir = tmp_path / "project"
        project_dir.mkdir()
        mock_resolve_dir.return_value = project_dir
        mock_apply_labels.return_value = _UNCHANGED
        mock_instance = MagicMock()
        mock_instance.list_issues.return_value = []
        mock_issue_manager.return_value = mock_instance

        args = _make_namespace(project_dir=str(project_dir), init=True)
        result = execute_define_labels(args)

        assert result == 0
        mock_issue_manager.assert_called_once_with(project_dir)
        mock_instance.list_issues.assert_called_once()

    @patch("mcp_coder.cli.commands.define_labels.IssueManager")
    @patch("mcp_coder.cli.commands.define_labels.apply_labels")
    @patch(_ACCESSOR, side_effect=_one_label_catalogue)
    @patch("mcp_coder.cli.commands.define_labels.resolve_project_dir")
    def test_validate_flag_creates_issue_manager(
        self,
        mock_resolve_dir: MagicMock,
        _mock_load_catalogue: MagicMock,
        mock_apply_labels: MagicMock,
        mock_issue_manager: MagicMock,
        tmp_path: Path,
    ) -> None:
        """With --validate, IssueManager is created and validate_issues called."""
        project_dir = tmp_path / "project"
        project_dir.mkdir()
        mock_resolve_dir.return_value = project_dir
        mock_apply_labels.return_value = _UNCHANGED
        mock_instance = MagicMock()
        mock_instance.list_issues.return_value = []
        mock_issue_manager.return_value = mock_instance

        args = _make_namespace(project_dir=str(project_dir), validate=True)
        result = execute_define_labels(args)

        assert result == 0
        mock_issue_manager.assert_called_once_with(project_dir)

    @patch("mcp_coder.cli.commands.define_labels.get_repo_flag", return_value=False)
    @patch("mcp_coder.cli.commands.define_labels.write_github_actions")
    @patch("mcp_coder.cli.commands.define_labels.IssueManager")
    @patch("mcp_coder.cli.commands.define_labels.apply_labels")
    @patch(_ACCESSOR, side_effect=_one_label_catalogue)
    @patch("mcp_coder.cli.commands.define_labels.resolve_project_dir")
    def test_all_flag_expands(
        self,
        mock_resolve_dir: MagicMock,
        _mock_load_catalogue: MagicMock,
        mock_apply_labels: MagicMock,
        mock_issue_manager: MagicMock,
        mock_write_actions: MagicMock,
        _mock_get_repo_flag: MagicMock,
        tmp_path: Path,
    ) -> None:
        """--all enables init, validate, and generate_github_actions."""
        project_dir = tmp_path / "project"
        project_dir.mkdir()
        mock_resolve_dir.return_value = project_dir
        mock_apply_labels.return_value = _UNCHANGED
        mock_instance = MagicMock()
        mock_instance.list_issues.return_value = []
        mock_issue_manager.return_value = mock_instance
        mock_write_actions.return_value = []

        args = _make_namespace(project_dir=str(project_dir), all_ops=True)
        result = execute_define_labels(args)

        assert result == 0
        # --all should cause IssueManager to be created (init + validate)
        mock_issue_manager.assert_called_once_with(project_dir)
        mock_instance.list_issues.assert_called_once()
        # --all should trigger write_github_actions
        mock_write_actions.assert_called_once()

    @patch("mcp_coder.cli.commands.define_labels.apply_labels")
    @patch(_ACCESSOR)
    @patch("mcp_coder.cli.commands.define_labels.resolve_project_dir")
    def test_config_validation_always_runs(
        self,
        mock_resolve_dir: MagicMock,
        mock_load_catalogue: MagicMock,
        mock_apply_labels: MagicMock,
        tmp_path: Path,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """A rule break from the accessor stops the run, even without flags."""
        project_dir = tmp_path / "project"
        project_dir.mkdir()
        mock_resolve_dir.return_value = project_dir
        mock_load_catalogue.side_effect = ValueError(
            "Expected exactly one label with 'default': true, found 0"
        )

        args = _make_namespace(project_dir=str(project_dir))
        with caplog.at_level(logging.ERROR):
            result = execute_define_labels(args)

        assert result == 1
        assert "Expected exactly one label" in caplog.text
        mock_apply_labels.assert_not_called()


class TestDefineLabelsParser:
    """Tests for define-labels CLI flags."""

    def _parse(self, *args: str) -> argparse.Namespace:
        """Parse CLI args using the full parser."""
        parser = create_parser()
        return parser.parse_args(list(args))

    def test_default_flags_are_false(self) -> None:
        """All optional flags default to False/None."""
        args = self._parse("gh-tool", "define-labels")
        assert args.init is False
        assert args.validate is False
        assert args.generate_github_actions is False
        assert args.all is False

    def test_init_flag(self) -> None:
        """--init sets args.init=True."""
        args = self._parse("gh-tool", "define-labels", "--init")
        assert args.init is True

    def test_validate_flag(self) -> None:
        """--validate sets args.validate=True."""
        args = self._parse("gh-tool", "define-labels", "--validate")
        assert args.validate is True

    def test_config_flag_is_rejected(self, capsys: pytest.CaptureFixture[str]) -> None:
        """--config is not a define-labels flag."""
        with pytest.raises(SystemExit):
            self._parse("gh-tool", "define-labels", "--config", "x")
        assert "unrecognized arguments" in capsys.readouterr().err

    def test_generate_github_actions_flag(self) -> None:
        """--generate-github-actions sets args.generate_github_actions=True."""
        args = self._parse("gh-tool", "define-labels", "--generate-github-actions")
        assert args.generate_github_actions is True

    def test_all_flag(self) -> None:
        """--all sets args.all=True."""
        args = self._parse("gh-tool", "define-labels", "--all")
        assert args.all is True

    def test_combined_flags(self) -> None:
        """Multiple flags can be combined."""
        args = self._parse(
            "gh-tool",
            "define-labels",
            "--init",
            "--validate",
            "--generate-github-actions",
            "--all",
        )
        assert args.init is True
        assert args.validate is True
        assert args.generate_github_actions is True
        assert args.all is True
