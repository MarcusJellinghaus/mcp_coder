"""Unit tests for the set_status CLI execute function (execute_set_status)."""

import argparse
import logging
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.cli.commands.set_status import (
    execute_set_status,
)
from mcp_coder.mcp_workspace_github import create_empty_issue_data
from tests.github_factories import make_issue_data


@pytest.fixture
def full_labels_config(labels_config_path: Path) -> dict[str, Any]:
    """Load labels configuration from actual config file.

    Args:
        labels_config_path: Path to labels.json from conftest fixture

    Returns:
        Dict with 'workflow_labels' matching the structure from config/labels.json
    """
    from mcp_coder.config.label_config import load_labels_config

    return load_labels_config(labels_config_path)


@pytest.fixture
def mock_issue_manager() -> MagicMock:
    """Mock IssueManager for GitHub operations.

    Returns:
        MagicMock configured to simulate IssueManager behavior
    """
    mock = MagicMock()

    # Configure mock to return issue data
    mock.get_issue.return_value = make_issue_data(
        number=123,
        title="Test Issue",
        body="Test body",
        labels=["status-03:planning", "bug"],
        user="testuser",
        created_at="2024-01-01T00:00:00Z",
        updated_at="2024-01-01T00:00:00Z",
        url="https://github.com/test/repo/issues/123",
    )

    # Configure mock to return success for set_labels
    mock.set_labels.return_value = make_issue_data(
        number=123,
        title="Test Issue",
        body="Test body",
        labels=["status-05:plan-ready", "bug"],
        user="testuser",
        created_at="2024-01-01T00:00:00Z",
        updated_at="2024-01-01T00:00:00Z",
        url="https://github.com/test/repo/issues/123",
    )

    return mock


class TestExecuteSetStatus:
    """Test CLI execute function."""

    @patch("mcp_coder.cli.commands.set_status.is_working_directory_clean")
    @patch("mcp_coder.cli.commands.set_status.IssueManager")
    @patch("mcp_coder.cli.commands.set_status.load_labels_config")
    @patch("mcp_coder.cli.commands.set_status.get_labels_config_path")
    @patch("mcp_coder.cli.commands.set_status.resolve_project_dir")
    def test_execute_set_status_no_args_shows_labels(
        self,
        mock_resolve_dir: MagicMock,
        mock_get_config_path: MagicMock,
        mock_load_config: MagicMock,
        mock_issue_manager_class: MagicMock,
        mock_is_working_directory_clean: MagicMock,
        tmp_path: Path,
        full_labels_config: dict[str, Any],
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Test no-args prints available labels and returns 0."""
        project_dir = tmp_path / "project"
        project_dir.mkdir()
        mock_resolve_dir.return_value = project_dir
        mock_get_config_path.return_value = project_dir / "config" / "labels.json"
        mock_load_config.return_value = full_labels_config

        args = argparse.Namespace(
            status_label=None,
            issue=None,
            project_dir=str(project_dir),
            force=False,
            from_status=None,
        )

        result = execute_set_status(args)

        assert result == 0
        captured = capsys.readouterr()
        assert "Available status labels" in captured.out
        # Verify no side effects occurred
        mock_is_working_directory_clean.assert_not_called()
        mock_issue_manager_class.assert_not_called()

    @patch("mcp_coder.cli.commands.set_status.is_working_directory_clean")
    @patch("mcp_coder.cli.commands.set_status.IssueManager")
    @patch("mcp_coder.cli.commands.set_status.load_labels_config")
    @patch("mcp_coder.cli.commands.set_status.get_labels_config_path")
    @patch("mcp_coder.cli.commands.set_status.resolve_project_dir")
    @patch("mcp_coder.cli.commands.set_status.get_current_branch_name")
    @patch("mcp_coder.cli.commands.set_status.extract_issue_number_from_branch")
    def test_execute_success_with_branch_detection(
        self,
        mock_extract_issue: MagicMock,
        mock_get_branch: MagicMock,
        mock_resolve_dir: MagicMock,
        mock_get_config_path: MagicMock,
        mock_load_config: MagicMock,
        mock_issue_manager_class: MagicMock,
        mock_is_working_directory_clean: MagicMock,
        tmp_path: Path,
        full_labels_config: dict[str, Any],
        mock_issue_manager: MagicMock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Test successful execution with auto-detected issue."""
        # Setup mocks
        project_dir = tmp_path / "project"
        project_dir.mkdir()
        mock_resolve_dir.return_value = project_dir
        mock_get_branch.return_value = "123-feature-name"
        mock_extract_issue.return_value = 123
        mock_get_config_path.return_value = project_dir / "config" / "labels.json"
        mock_load_config.return_value = full_labels_config
        mock_issue_manager_class.return_value = mock_issue_manager
        mock_is_working_directory_clean.return_value = True

        args = argparse.Namespace(
            status_label="status-05:plan-ready",
            issue=None,
            project_dir=str(project_dir),
            force=False,
            from_status=None,
        )

        with caplog.at_level(logging.DEBUG):
            result = execute_set_status(args)

        assert result == 0
        assert "Updated issue #123 to status-05:plan-ready" in caplog.text
        mock_extract_issue.assert_called_once_with("123-feature-name")
        mock_issue_manager.get_issue.assert_called_once_with(123)
        mock_issue_manager.set_labels.assert_called_once()

    @patch("mcp_coder.cli.commands.set_status.is_working_directory_clean")
    @patch("mcp_coder.cli.commands.set_status.IssueManager")
    @patch("mcp_coder.cli.commands.set_status.load_labels_config")
    @patch("mcp_coder.cli.commands.set_status.get_labels_config_path")
    @patch("mcp_coder.cli.commands.set_status.resolve_project_dir")
    def test_execute_success_with_explicit_issue(
        self,
        mock_resolve_dir: MagicMock,
        mock_get_config_path: MagicMock,
        mock_load_config: MagicMock,
        mock_issue_manager_class: MagicMock,
        mock_is_working_directory_clean: MagicMock,
        tmp_path: Path,
        full_labels_config: dict[str, Any],
        mock_issue_manager: MagicMock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Test successful execution with --issue flag."""
        # Setup mocks
        project_dir = tmp_path / "project"
        project_dir.mkdir()
        mock_resolve_dir.return_value = project_dir
        mock_get_config_path.return_value = project_dir / "config" / "labels.json"
        mock_load_config.return_value = full_labels_config
        mock_issue_manager_class.return_value = mock_issue_manager
        mock_is_working_directory_clean.return_value = True

        args = argparse.Namespace(
            status_label="status-05:plan-ready",
            issue=123,
            project_dir=str(project_dir),
            force=False,
            from_status=None,
        )

        with caplog.at_level(logging.DEBUG):
            result = execute_set_status(args)

        assert result == 0
        assert "Updated issue #123 to status-05:plan-ready" in caplog.text
        # Should use explicit issue number, not branch detection
        mock_issue_manager.get_issue.assert_called_once_with(123)
        mock_issue_manager.set_labels.assert_called_once()

    @patch("mcp_coder.cli.commands.set_status.is_working_directory_clean")
    @patch("mcp_coder.cli.commands.set_status.load_labels_config")
    @patch("mcp_coder.cli.commands.set_status.get_labels_config_path")
    @patch("mcp_coder.cli.commands.set_status.resolve_project_dir")
    def test_execute_invalid_label_returns_one(
        self,
        mock_resolve_dir: MagicMock,
        mock_get_config_path: MagicMock,
        mock_load_config: MagicMock,
        mock_is_working_directory_clean: MagicMock,
        tmp_path: Path,
        full_labels_config: dict[str, Any],
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Test invalid label name returns exit code 1."""
        # Setup mocks
        project_dir = tmp_path / "project"
        project_dir.mkdir()
        mock_resolve_dir.return_value = project_dir
        mock_get_config_path.return_value = project_dir / "config" / "labels.json"
        mock_load_config.return_value = full_labels_config
        mock_is_working_directory_clean.return_value = True

        args = argparse.Namespace(
            status_label="invalid-label",
            issue=123,
            project_dir=str(project_dir),
            force=False,
            from_status=None,
        )

        with caplog.at_level(logging.DEBUG):
            result = execute_set_status(args)

        assert result == 1
        assert "invalid-label" in caplog.text.lower()

    @patch("mcp_coder.cli.commands.set_status.is_working_directory_clean")
    @patch("mcp_coder.cli.commands.set_status.load_labels_config")
    @patch("mcp_coder.cli.commands.set_status.get_labels_config_path")
    @patch("mcp_coder.cli.commands.set_status.resolve_project_dir")
    @patch("mcp_coder.cli.commands.set_status.get_current_branch_name")
    @patch("mcp_coder.cli.commands.set_status.extract_issue_number_from_branch")
    def test_execute_no_issue_detected_returns_one(
        self,
        mock_extract_issue: MagicMock,
        mock_get_branch: MagicMock,
        mock_resolve_dir: MagicMock,
        mock_get_config_path: MagicMock,
        mock_load_config: MagicMock,
        mock_is_working_directory_clean: MagicMock,
        tmp_path: Path,
        full_labels_config: dict[str, Any],
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Test returns 1 when branch doesn't match pattern."""
        # Setup mocks
        project_dir = tmp_path / "project"
        project_dir.mkdir()
        mock_resolve_dir.return_value = project_dir
        mock_get_branch.return_value = "feature-no-issue-number"
        mock_extract_issue.return_value = None  # No issue number in branch
        mock_get_config_path.return_value = project_dir / "config" / "labels.json"
        mock_load_config.return_value = full_labels_config
        mock_is_working_directory_clean.return_value = True

        args = argparse.Namespace(
            status_label="status-05:plan-ready",
            issue=None,  # No explicit issue
            project_dir=str(project_dir),
            force=False,
            from_status=None,
        )

        with caplog.at_level(logging.DEBUG):
            result = execute_set_status(args)

        assert result == 1
        assert "issue" in caplog.text.lower()

    @patch("mcp_coder.cli.commands.set_status.is_working_directory_clean")
    @patch("mcp_coder.cli.commands.set_status.load_labels_config")
    @patch("mcp_coder.cli.commands.set_status.get_labels_config_path")
    @patch("mcp_coder.cli.commands.set_status.resolve_project_dir")
    def test_execute_set_status_dirty_directory_fails(
        self,
        mock_resolve_dir: MagicMock,
        mock_get_config_path: MagicMock,
        mock_load_config: MagicMock,
        mock_is_working_directory_clean: MagicMock,
        tmp_path: Path,
        full_labels_config: dict[str, Any],
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Test that set-status fails when working directory has uncommitted changes."""
        # Setup mocks
        project_dir = tmp_path / "project"
        project_dir.mkdir()
        mock_resolve_dir.return_value = project_dir
        mock_get_config_path.return_value = project_dir / "config" / "labels.json"
        mock_load_config.return_value = full_labels_config
        mock_is_working_directory_clean.return_value = False

        args = argparse.Namespace(
            status_label="status-05:plan-ready",
            issue=123,
            project_dir=str(project_dir),
            force=False,
            from_status=None,
        )

        with caplog.at_level(logging.DEBUG):
            result = execute_set_status(args)

        assert result == 1
        assert "uncommitted changes" in caplog.text.lower()

    @patch("mcp_coder.cli.commands.set_status.is_working_directory_clean")
    @patch("mcp_coder.cli.commands.set_status.IssueManager")
    @patch("mcp_coder.cli.commands.set_status.load_labels_config")
    @patch("mcp_coder.cli.commands.set_status.get_labels_config_path")
    @patch("mcp_coder.cli.commands.set_status.resolve_project_dir")
    def test_execute_set_status_dirty_directory_with_force_succeeds(
        self,
        mock_resolve_dir: MagicMock,
        mock_get_config_path: MagicMock,
        mock_load_config: MagicMock,
        mock_issue_manager_class: MagicMock,
        mock_is_working_directory_clean: MagicMock,
        tmp_path: Path,
        full_labels_config: dict[str, Any],
        mock_issue_manager: MagicMock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Test that set-status succeeds with --force even when directory is dirty."""
        # Setup mocks
        project_dir = tmp_path / "project"
        project_dir.mkdir()
        mock_resolve_dir.return_value = project_dir
        mock_get_config_path.return_value = project_dir / "config" / "labels.json"
        mock_load_config.return_value = full_labels_config
        mock_issue_manager_class.return_value = mock_issue_manager
        mock_is_working_directory_clean.return_value = False  # Dirty directory

        args = argparse.Namespace(
            status_label="status-05:plan-ready",
            issue=123,
            project_dir=str(project_dir),
            force=True,  # Force flag bypasses dirty check
            from_status=None,
        )

        with caplog.at_level(logging.DEBUG):
            result = execute_set_status(args)

        assert result == 0
        assert "Updated issue #123 to status-05:plan-ready" in caplog.text
        # With force=True, is_working_directory_clean should NOT be called
        mock_is_working_directory_clean.assert_not_called()
        mock_issue_manager.get_issue.assert_called_once_with(123)
        mock_issue_manager.set_labels.assert_called_once()

    @patch("mcp_coder.cli.commands.set_status.is_working_directory_clean")
    @patch("mcp_coder.cli.commands.set_status.IssueManager")
    @patch("mcp_coder.cli.commands.set_status.load_labels_config")
    @patch("mcp_coder.cli.commands.set_status.get_labels_config_path")
    @patch("mcp_coder.cli.commands.set_status.resolve_project_dir")
    def test_execute_set_status_clean_directory_succeeds(
        self,
        mock_resolve_dir: MagicMock,
        mock_get_config_path: MagicMock,
        mock_load_config: MagicMock,
        mock_issue_manager_class: MagicMock,
        mock_is_working_directory_clean: MagicMock,
        tmp_path: Path,
        full_labels_config: dict[str, Any],
        mock_issue_manager: MagicMock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Test that set-status succeeds when working directory is clean."""
        # Setup mocks
        project_dir = tmp_path / "project"
        project_dir.mkdir()
        mock_resolve_dir.return_value = project_dir
        mock_get_config_path.return_value = project_dir / "config" / "labels.json"
        mock_load_config.return_value = full_labels_config
        mock_issue_manager_class.return_value = mock_issue_manager
        mock_is_working_directory_clean.return_value = True  # Clean directory

        args = argparse.Namespace(
            status_label="status-05:plan-ready",
            issue=123,
            project_dir=str(project_dir),
            force=False,  # No force flag
            from_status=None,
        )

        with caplog.at_level(logging.DEBUG):
            result = execute_set_status(args)

        assert result == 0
        assert "Updated issue #123 to status-05:plan-ready" in caplog.text
        # With clean directory, is_working_directory_clean should be called
        mock_is_working_directory_clean.assert_called_once()
        mock_issue_manager.get_issue.assert_called_once_with(123)
        mock_issue_manager.set_labels.assert_called_once()

    @patch("mcp_coder.cli.commands.set_status.is_working_directory_clean")
    @patch("mcp_coder.cli.commands.set_status.IssueManager")
    @patch("mcp_coder.cli.commands.set_status.load_labels_config")
    @patch("mcp_coder.cli.commands.set_status.get_labels_config_path")
    @patch("mcp_coder.cli.commands.set_status.resolve_project_dir")
    def test_execute_github_error_returns_one(
        self,
        mock_resolve_dir: MagicMock,
        mock_get_config_path: MagicMock,
        mock_load_config: MagicMock,
        mock_issue_manager_class: MagicMock,
        mock_is_working_directory_clean: MagicMock,
        tmp_path: Path,
        full_labels_config: dict[str, Any],
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Test returns 1 on GitHub API error."""
        # Setup mocks
        project_dir = tmp_path / "project"
        project_dir.mkdir()
        mock_resolve_dir.return_value = project_dir
        mock_get_config_path.return_value = project_dir / "config" / "labels.json"
        mock_load_config.return_value = full_labels_config
        mock_is_working_directory_clean.return_value = True

        # Configure mock to return error (number=0 indicates error)
        mock_issue_manager = MagicMock()
        mock_issue_manager.get_issue.return_value = create_empty_issue_data()
        mock_issue_manager_class.return_value = mock_issue_manager

        args = argparse.Namespace(
            status_label="status-05:plan-ready",
            issue=123,
            project_dir=str(project_dir),
            force=False,
            from_status=None,
        )

        with caplog.at_level(logging.DEBUG):
            result = execute_set_status(args)

        assert result == 1
        assert "failed" in caplog.text.lower()
