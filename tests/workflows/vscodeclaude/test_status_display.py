"""Test status table and display functions for VSCode Claude."""

from pathlib import Path
from typing import Any
from unittest.mock import Mock

import pytest

from mcp_coder.mcp_workspace_github import IssueData, create_empty_issue_data
from mcp_coder.workflows.vscodeclaude.status import (
    ACTION_DISPLAY,
    check_folder_dirty,
    display_status_table,
    get_issue_current_status,
    get_next_action,
    is_issue_closed,
    is_session_stale,
)
from mcp_coder.workflows.vscodeclaude.types import (
    SessionAction,
    VSCodeClaudeSession,
)
from tests.github_factories import make_issue_data


def test_action_display_covers_every_non_skip_action() -> None:
    """The status table indexes ACTION_DISPLAY directly; SKIP renders its reason."""
    assert ACTION_DISPLAY[SessionAction.HOLD] == "Blocked (dependency)"
    assert set(ACTION_DISPLAY) == set(SessionAction) - {SessionAction.SKIP}


class TestStatusDisplay:
    """Test status table and display functions."""

    def test_get_issue_current_status_returns_status(self) -> None:
        """Returns status label and open state when found."""
        mock_manager = Mock()
        mock_manager.get_issue.return_value = make_issue_data(
            number=123, state="open", labels=["status-07:code-review", "other-label"]
        )

        status, is_open = get_issue_current_status(123, issue_manager=mock_manager)

        assert status == "status-07:code-review"
        assert is_open is True
        mock_manager.get_issue.assert_called_once_with(123)

    def test_get_issue_current_status_returns_closed_state(self) -> None:
        """Returns correct closed state."""
        mock_manager = Mock()
        mock_manager.get_issue.return_value = make_issue_data(
            number=123, state="closed", labels=["status-07:code-review"]
        )

        status, is_open = get_issue_current_status(123, issue_manager=mock_manager)

        assert status == "status-07:code-review"
        assert is_open is False

    def test_get_issue_current_status_returns_none_no_status(self) -> None:
        """Returns None status when no status label found."""
        mock_manager = Mock()
        mock_manager.get_issue.return_value = make_issue_data(
            number=123, state="open", labels=["other-label"]
        )

        status, is_open = get_issue_current_status(123, issue_manager=mock_manager)

        assert status is None
        assert is_open is True

    def test_get_issue_current_status_returns_none_on_error(self) -> None:
        """Returns None status and unknown state on API error."""
        mock_manager = Mock()
        mock_manager.get_issue.side_effect = Exception("API error")

        status, is_open = get_issue_current_status(123, issue_manager=mock_manager)

        assert status is None
        assert is_open is None

    def test_get_issue_current_status_returns_none_issue_not_found(self) -> None:
        """Returns None status and unknown state when issue not found."""
        mock_manager = Mock()
        mock_manager.get_issue.return_value = create_empty_issue_data()

        status, is_open = get_issue_current_status(123, issue_manager=mock_manager)

        assert status is None
        assert is_open is None

    def test_is_session_stale_same_status(self) -> None:
        """Returns False when status unchanged."""
        # Use cached_issues instead of mocking _get_coordinator
        cached_issues: dict[int, IssueData] = {
            123: make_issue_data(
                number=123,
                title="Test",
                labels=["status-07:code-review"],
                url="...",
            )
        }

        session: VSCodeClaudeSession = {
            "folder": "/test",
            "repo": "owner/repo",
            "issue_number": 123,
            "status": "status-07:code-review",
            "vscode_pid": None,
            "vscode_pid_create_time": None,
            "last_active": None,
            "last_active_rule": None,
            "started_at": "2024-01-01T00:00:00Z",
            "is_intervention": False,
        }

        assert is_session_stale(session, cached_issues=cached_issues) is False

    def test_is_session_stale_status_changed(self) -> None:
        """Returns True when status changed."""
        # Use cached_issues instead of mocking _get_coordinator
        cached_issues: dict[int, IssueData] = {
            123: make_issue_data(
                number=123,
                title="Test",
                labels=["status-08:ready-pr"],  # Changed from session
                url="...",
            )
        }

        session: VSCodeClaudeSession = {
            "folder": "/test",
            "repo": "owner/repo",
            "issue_number": 123,
            "status": "status-07:code-review",  # Original
            "vscode_pid": None,
            "vscode_pid_create_time": None,
            "last_active": None,
            "last_active_rule": None,
            "started_at": "2024-01-01T00:00:00Z",
            "is_intervention": False,
        }

        assert is_session_stale(session, cached_issues=cached_issues) is True

    def test_is_session_stale_no_status_label(self) -> None:
        """Returns False when open issue has no status label (logs warning)."""
        # Use cached_issues instead of mocking _get_coordinator
        cached_issues: dict[int, IssueData] = {
            123: make_issue_data(
                number=123,
                title="Test",
                labels=["other-label"],  # No status label
                url="...",
            )
        }

        session: VSCodeClaudeSession = {
            "folder": "/test",
            "repo": "owner/repo",
            "issue_number": 123,
            "status": "status-07:code-review",
            "vscode_pid": None,
            "vscode_pid_create_time": None,
            "last_active": None,
            "last_active_rule": None,
            "started_at": "2024-01-01T00:00:00Z",
            "is_intervention": False,
        }

        # Open issue without status label - should NOT be stale
        assert is_session_stale(session, cached_issues=cached_issues) is False

    def test_is_session_stale_returns_false_on_error(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Returns False when status cannot be retrieved (state unknown)."""
        # Mock IssueManager to return empty IssueData (issue not found)
        mock_manager = Mock()
        mock_manager.get_issue.return_value = create_empty_issue_data()

        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.status.IssueManager",
            lambda repo_url: mock_manager,
        )

        session: VSCodeClaudeSession = {
            "folder": "/test",
            "repo": "owner/repo",
            "issue_number": 123,
            "status": "status-07:code-review",
            "vscode_pid": None,
            "vscode_pid_create_time": None,
            "last_active": None,
            "last_active_rule": None,
            "started_at": "2024-01-01T00:00:00Z",
            "is_intervention": False,
        }

        # Without cached_issues, falls back to IssueManager; unknown is not stale
        assert is_session_stale(session) is False

    def test_is_issue_closed_returns_true_when_closed(self) -> None:
        """Returns True when issue is closed."""
        # Use cached_issues instead of mocking _get_coordinator
        cached_issues: dict[int, IssueData] = {
            123: make_issue_data(
                number=123,
                title="Test",
                state="closed",
                labels=["status-07:code-review"],
                url="...",
            )
        }

        session: VSCodeClaudeSession = {
            "folder": "/test",
            "repo": "owner/repo",
            "issue_number": 123,
            "status": "status-07:code-review",
            "vscode_pid": None,
            "vscode_pid_create_time": None,
            "last_active": None,
            "last_active_rule": None,
            "started_at": "2024-01-01T00:00:00Z",
            "is_intervention": False,
        }

        assert is_issue_closed(session, cached_issues=cached_issues) is True

    def test_is_issue_closed_returns_false_when_open(self) -> None:
        """Returns False when issue is open."""
        # Use cached_issues instead of mocking _get_coordinator
        cached_issues: dict[int, IssueData] = {
            123: make_issue_data(
                number=123,
                title="Test",
                labels=["status-07:code-review"],
                url="...",
            )
        }

        session: VSCodeClaudeSession = {
            "folder": "/test",
            "repo": "owner/repo",
            "issue_number": 123,
            "status": "status-07:code-review",
            "vscode_pid": None,
            "vscode_pid_create_time": None,
            "last_active": None,
            "last_active_rule": None,
            "started_at": "2024-01-01T00:00:00Z",
            "is_intervention": False,
        }

        assert is_issue_closed(session, cached_issues=cached_issues) is False

    def test_check_folder_dirty_clean(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Returns False for clean git repo."""
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.status.is_git_repository",
            lambda _path: True,
        )
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.status.get_working_tree_status",
            lambda _path: {"success": True, "clean": True},
        )
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.status.git_status",
            lambda _path, _args: (
                "# branch.oid abc\n# branch.head main\n"
                "# branch.upstream origin/main\n# branch.ab +0 -0"
            ),
        )
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.status.git_branch",
            lambda _path, _args: "  origin/main",
        )

        assert check_folder_dirty(tmp_path) is False

    def test_check_folder_dirty_with_changes(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Returns True when uncommitted changes exist."""
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.status.is_git_repository",
            lambda _path: True,
        )
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.status.get_working_tree_status",
            lambda _path: {"success": True, "clean": False},
        )

        assert check_folder_dirty(tmp_path) is True

    def test_check_folder_dirty_returns_true_on_error(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Returns True (conservative) when git status fails."""
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.status.is_git_repository",
            lambda _path: True,
        )
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.status.get_working_tree_status",
            lambda _path: {"success": False, "clean": False},
        )

        assert check_folder_dirty(tmp_path) is True

    def test_get_next_action_active(self) -> None:
        """Returns (active) when VSCode running."""
        action = get_next_action(is_stale=False, is_dirty=False, is_vscode_running=True)
        assert action == "(active)"

    def test_get_next_action_restart(self) -> None:
        """Returns Restart when closed but not stale."""
        action = get_next_action(
            is_stale=False, is_dirty=False, is_vscode_running=False
        )
        assert "Restart" in action

    def test_get_next_action_delete(self) -> None:
        """Returns Delete when stale and clean."""
        action = get_next_action(is_stale=True, is_dirty=False, is_vscode_running=False)
        assert "Delete" in action

    def test_get_next_action_manual(self) -> None:
        """Returns Manual cleanup when stale and dirty."""
        action = get_next_action(is_stale=True, is_dirty=True, is_vscode_running=False)
        assert "Manual" in action

    def test_display_status_table_empty(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Handles empty sessions and issues."""
        display_status_table(
            sessions=[],
            eligible_issues=[],
            workspace_base=str(tmp_path),
            assessments={},
            repo_filter=None,
        )

        captured = capsys.readouterr()
        assert "No sessions" in captured.out or "Folder" in captured.out

    def test_display_status_table_with_session(
        self,
        tmp_path: Path,
        mock_status_checks: Any,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Displays session information."""
        make_assessments = mock_status_checks(
            is_closed=False, is_running=False, is_dirty=False, is_stale=False
        )

        session: VSCodeClaudeSession = {
            "folder": str(tmp_path / "test_folder"),
            "repo": "owner/repo",
            "issue_number": 123,
            "status": "status-07:code-review",
            "vscode_pid": None,
            "vscode_pid_create_time": None,
            "last_active": None,
            "last_active_rule": None,
            "started_at": "2024-01-01T00:00:00Z",
            "is_intervention": False,
        }

        display_status_table(
            sessions=[session],
            eligible_issues=[],
            workspace_base=str(tmp_path),
            assessments=make_assessments(session),
            repo_filter=None,
        )

        captured = capsys.readouterr()
        assert "#123" in captured.out
        assert ["owner", "repo"][-1] in captured.out  # "repo"

    def test_display_status_table_with_eligible_issue(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Displays eligible issues not yet in sessions."""
        issue = make_issue_data(
            number=456, title="New issue", labels=["status-07:code-review"]
        )

        eligible_issues: list[tuple[str, IssueData]] = [("myrepo", issue)]

        display_status_table(
            sessions=[],
            eligible_issues=eligible_issues,
            workspace_base=str(tmp_path),
            assessments={},
            repo_filter=None,
        )

        captured = capsys.readouterr()
        assert "#456" in captured.out
        assert "Create and start" in captured.out

    def test_pr_created_eligible_issue_shows_awaiting_merge(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Eligible issue with status-10:pr-created shows (awaiting merge) action."""
        issue = make_issue_data(
            number=435, title="PR created issue", labels=["status-10:pr-created"]
        )

        eligible_issues: list[tuple[str, IssueData]] = [("owner/repo", issue)]

        display_status_table(
            sessions=[],
            eligible_issues=eligible_issues,
            workspace_base=str(tmp_path),
            assessments={},
            repo_filter=None,
        )

        captured = capsys.readouterr()
        assert "(awaiting merge)" in captured.out
        assert "-> Create and start" not in captured.out
