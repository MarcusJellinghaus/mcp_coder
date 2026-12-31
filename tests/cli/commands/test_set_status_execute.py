"""Unit tests for the set_status CLI execute function (execute_set_status)."""

import argparse
import logging
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
import requests
from github import GithubException

from mcp_coder.cli.commands.set_status import (
    execute_set_status,
)
from mcp_coder.config.label_config import catalogue_from_config
from tests.github_factories import make_issue_data
from tests.label_data import minimal_labels_config


@pytest.fixture
def mock_issue_manager() -> MagicMock:
    """Mock IssueManager for GitHub operations.

    Returns:
        MagicMock configured to simulate IssueManager behavior
    """
    mock = MagicMock()

    # Configure mock to return issue data
    mock.find_issue.return_value = make_issue_data(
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
    @patch("mcp_coder.cli.commands.set_status.resolve_project_dir")
    def test_execute_set_status_no_args_shows_labels(
        self,
        mock_resolve_dir: MagicMock,
        mock_issue_manager_class: MagicMock,
        mock_is_working_directory_clean: MagicMock,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Test no-args prints available labels and returns 0."""
        project_dir = tmp_path / "project"
        project_dir.mkdir()
        mock_resolve_dir.return_value = project_dir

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
    @patch("mcp_coder.cli.commands.set_status.resolve_project_dir")
    @patch("mcp_coder.cli.commands.set_status.get_current_branch_name")
    @patch("mcp_coder.cli.commands.set_status.extract_issue_number_from_branch")
    def test_execute_success_with_branch_detection(
        self,
        mock_extract_issue: MagicMock,
        mock_get_branch: MagicMock,
        mock_resolve_dir: MagicMock,
        mock_issue_manager_class: MagicMock,
        mock_is_working_directory_clean: MagicMock,
        tmp_path: Path,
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
        mock_issue_manager.find_issue.assert_called_once_with(123)
        mock_issue_manager.set_labels.assert_called_once()

    @patch("mcp_coder.cli.commands.set_status.is_working_directory_clean")
    @patch("mcp_coder.cli.commands.set_status.IssueManager")
    @patch("mcp_coder.cli.commands.set_status.resolve_project_dir")
    def test_execute_success_with_explicit_issue(
        self,
        mock_resolve_dir: MagicMock,
        mock_issue_manager_class: MagicMock,
        mock_is_working_directory_clean: MagicMock,
        tmp_path: Path,
        mock_issue_manager: MagicMock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Test successful execution with --issue flag."""
        # Setup mocks
        project_dir = tmp_path / "project"
        project_dir.mkdir()
        mock_resolve_dir.return_value = project_dir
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
        mock_issue_manager.find_issue.assert_called_once_with(123)
        mock_issue_manager.set_labels.assert_called_once()

    @patch("mcp_coder.cli.commands.set_status.is_working_directory_clean")
    @patch("mcp_coder.cli.commands.set_status.resolve_project_dir")
    def test_execute_invalid_label_returns_one(
        self,
        mock_resolve_dir: MagicMock,
        mock_is_working_directory_clean: MagicMock,
        tmp_path: Path,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Test invalid label name returns exit code 1."""
        # Setup mocks
        project_dir = tmp_path / "project"
        project_dir.mkdir()
        mock_resolve_dir.return_value = project_dir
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
    @patch("mcp_coder.cli.commands.set_status.resolve_project_dir")
    @patch("mcp_coder.cli.commands.set_status.get_current_branch_name")
    @patch("mcp_coder.cli.commands.set_status.extract_issue_number_from_branch")
    def test_execute_no_issue_detected_returns_one(
        self,
        mock_extract_issue: MagicMock,
        mock_get_branch: MagicMock,
        mock_resolve_dir: MagicMock,
        mock_is_working_directory_clean: MagicMock,
        tmp_path: Path,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Test returns 1 when branch doesn't match pattern."""
        # Setup mocks
        project_dir = tmp_path / "project"
        project_dir.mkdir()
        mock_resolve_dir.return_value = project_dir
        mock_get_branch.return_value = "feature-no-issue-number"
        mock_extract_issue.return_value = None  # No issue number in branch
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
    @patch("mcp_coder.cli.commands.set_status.resolve_project_dir")
    def test_execute_set_status_dirty_directory_fails(
        self,
        mock_resolve_dir: MagicMock,
        mock_is_working_directory_clean: MagicMock,
        tmp_path: Path,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Test that set-status fails when working directory has uncommitted changes."""
        # Setup mocks
        project_dir = tmp_path / "project"
        project_dir.mkdir()
        mock_resolve_dir.return_value = project_dir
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
    @patch("mcp_coder.cli.commands.set_status.resolve_project_dir")
    def test_execute_set_status_dirty_directory_with_force_succeeds(
        self,
        mock_resolve_dir: MagicMock,
        mock_issue_manager_class: MagicMock,
        mock_is_working_directory_clean: MagicMock,
        tmp_path: Path,
        mock_issue_manager: MagicMock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Test that set-status succeeds with --force even when directory is dirty."""
        # Setup mocks
        project_dir = tmp_path / "project"
        project_dir.mkdir()
        mock_resolve_dir.return_value = project_dir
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
        mock_issue_manager.find_issue.assert_called_once_with(123)
        mock_issue_manager.set_labels.assert_called_once()

    @patch("mcp_coder.cli.commands.set_status.is_working_directory_clean")
    @patch("mcp_coder.cli.commands.set_status.IssueManager")
    @patch("mcp_coder.cli.commands.set_status.resolve_project_dir")
    def test_execute_set_status_clean_directory_succeeds(
        self,
        mock_resolve_dir: MagicMock,
        mock_issue_manager_class: MagicMock,
        mock_is_working_directory_clean: MagicMock,
        tmp_path: Path,
        mock_issue_manager: MagicMock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Test that set-status succeeds when working directory is clean."""
        # Setup mocks
        project_dir = tmp_path / "project"
        project_dir.mkdir()
        mock_resolve_dir.return_value = project_dir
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
        mock_issue_manager.find_issue.assert_called_once_with(123)
        mock_issue_manager.set_labels.assert_called_once()

    @patch("mcp_coder.cli.commands.set_status.is_working_directory_clean")
    @patch("mcp_coder.cli.commands.set_status.IssueManager")
    @patch("mcp_coder.cli.commands.set_status.resolve_project_dir")
    def test_execute_missing_issue_returns_one(
        self,
        mock_resolve_dir: MagicMock,
        mock_issue_manager_class: MagicMock,
        mock_is_working_directory_clean: MagicMock,
        tmp_path: Path,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """A missing issue is reported as not found and no labels are written."""
        # Setup mocks
        project_dir = tmp_path / "project"
        project_dir.mkdir()
        mock_resolve_dir.return_value = project_dir
        mock_is_working_directory_clean.return_value = True

        mock_issue_manager = MagicMock()
        mock_issue_manager.find_issue.return_value = None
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
        assert "Issue #123 not found." in caplog.text
        mock_issue_manager.set_labels.assert_not_called()

    @pytest.mark.parametrize(
        "error",
        [
            GithubException(502, {"message": "Bad Gateway"}),
            requests.exceptions.ConnectionError("connection refused"),
            RuntimeError("repository not accessible"),
            GithubException(403, {"message": "API rate limit exceeded"}),
        ],
        ids=["bad-gateway", "connection", "runtime", "rate-limit"],
    )
    @patch("mcp_coder.cli.commands.set_status.is_working_directory_clean")
    @patch("mcp_coder.cli.commands.set_status.IssueManager")
    @patch("mcp_coder.cli.commands.set_status.resolve_project_dir")
    def test_execute_read_failure_returns_one(
        self,
        mock_resolve_dir: MagicMock,
        mock_issue_manager_class: MagicMock,
        mock_is_working_directory_clean: MagicMock,
        error: Exception,
        tmp_path: Path,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """A failed read is reported once, without traceback, not as "not found"."""
        mock_resolve_dir.return_value = tmp_path
        mock_is_working_directory_clean.return_value = True
        mock_issue_manager = mock_issue_manager_class.return_value
        mock_issue_manager.find_issue.side_effect = error

        args = argparse.Namespace(
            status_label="status-05:plan-ready",
            issue=123,
            project_dir=str(tmp_path),
            force=False,
            from_status=None,
        )

        with caplog.at_level(logging.DEBUG):
            result = execute_set_status(args)

        assert result == 1
        errors = [r for r in caplog.records if r.levelno >= logging.ERROR]
        assert len(errors) == 1
        assert errors[0].exc_info is None
        assert "Failed to read issue #123 from GitHub" in errors[0].getMessage()
        assert "not found" not in caplog.text.lower()
        mock_issue_manager.set_labels.assert_not_called()


class TestExecuteSetStatusCatalogue:
    """execute_set_status reads labels through load_label_catalogue."""

    @patch(
        "mcp_coder.cli.commands.set_status.load_label_catalogue",
        lambda: catalogue_from_config(minimal_labels_config()),
    )
    def test_no_args_lists_catalogue_labels(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """No status label → the catalogue's labels are printed."""
        args = argparse.Namespace(
            status_label=None,
            issue=None,
            project_dir=None,
            force=False,
            from_status=None,
        )

        assert execute_set_status(args) == 0
        out = capsys.readouterr().out
        assert "status-02:awaiting-planning" in out
        assert "status-05:plan-ready" not in out

    @patch(
        "mcp_coder.cli.commands.set_status.load_label_catalogue",
        lambda: catalogue_from_config(minimal_labels_config()),
    )
    @patch("mcp_coder.cli.commands.set_status.IssueManager")
    @patch("mcp_coder.cli.commands.set_status.resolve_project_dir")
    def test_label_missing_from_catalogue_returns_one(
        self,
        mock_resolve_dir: MagicMock,
        mock_issue_manager_class: MagicMock,
        tmp_path: Path,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """A label the catalogue lacks is rejected before GitHub is touched."""
        mock_resolve_dir.return_value = tmp_path
        args = argparse.Namespace(
            status_label="status-05:plan-ready",
            issue=123,
            project_dir=str(tmp_path),
            force=True,
            from_status=None,
        )

        with caplog.at_level(logging.DEBUG):
            result = execute_set_status(args)

        assert result == 1
        assert "'status-05:plan-ready' is not a valid status label" in caplog.text
        mock_issue_manager_class.assert_not_called()
