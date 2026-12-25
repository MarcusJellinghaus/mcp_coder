"""Tests for restart closed sessions branch handling."""

import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.mcp_workspace_github import IssueData
from mcp_coder.workflows.vscodeclaude.session_restart import (
    BranchPrepResult,
    RestartResult,
    record_restarted,
    restart_closed_sessions,
)
from mcp_coder.workflows.vscodeclaude.types import (
    LaunchOutcome,
    SessionAction,
    VSCodeClaudeSession,
)
from tests.github_factories import make_issue_data
from tests.workflows.vscodeclaude.conftest import make_assessment, patch_branch_cache


class TestRestartClosedSessionsBranchHandling:
    """Tests for branch handling in restart_closed_sessions()."""

    def test_restart_calls_prepare_restart_branch(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """restart_closed_sessions() calls _prepare_restart_branch."""
        sessions_file = tmp_path / "sessions.json"
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.sessions.get_sessions_file_path",
            lambda: sessions_file,
        )
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.session_restart._get_configured_repos",
            lambda: {"owner/repo"},
        )

        # Mock IssueBranchManager to avoid token validation
        patch_branch_cache(
            monkeypatch, "mcp_coder.workflows.vscodeclaude.session_restart"
        )

        # Track calls to _prepare_restart_branch
        prepare_calls: list[dict[str, Any]] = []

        def mock_prepare(
            folder_path: Path,
            current_status: str,
            branch_cache: Any,
            issue: IssueData,
        ) -> BranchPrepResult:
            prepare_calls.append(
                {
                    "folder": folder_path,
                    "status": current_status,
                    "issue": issue["number"],
                }
            )
            return BranchPrepResult(True, None, None)

        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.session_restart._prepare_restart_branch",
            mock_prepare,
        )
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.session_restart.regenerate_session_files",
            lambda session, issue: tmp_path / "script.bat",
        )
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.session_restart.launch_vscode",
            lambda *_args: 9999,
        )

        # Spy on update_session_pid, delegating to the real implementation
        from mcp_coder.workflows.vscodeclaude.sessions import (
            update_session_pid as real_update_pid,
        )

        update_pid_calls: list[dict[str, Any]] = []

        def spy_update_pid(folder: str, pid: int, **kwargs: Any) -> None:
            update_pid_calls.append({"folder": folder, "pid": pid, **kwargs})
            real_update_pid(folder, pid, **kwargs)

        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.session_restart.update_session_pid",
            spy_update_pid,
        )

        # Create working folder and workspace file
        working_folder = tmp_path / "repo_123"
        working_folder.mkdir()
        workspace_file = tmp_path / "repo_123.code-workspace"
        workspace_file.write_text("{}")

        session = {
            "folder": str(working_folder),
            "repo": "owner/repo",
            "issue_number": 123,
            "status": "status-01:created",
            "vscode_pid": None,
            "vscode_pid_create_time": None,
            "last_active": None,
            "last_active_rule": None,
            "started_at": "2024-01-01T00:00:00Z",
            "is_intervention": False,
        }
        store = {"sessions": [session], "last_updated": ""}
        sessions_file.write_text(json.dumps(store))

        cached_issue = make_issue_data(
            number=123,
            title="Test",
            labels=["status-01:created"],
            url="",
        )
        cached_issues: dict[str, dict[int, IssueData]] = {
            "owner/repo": {123: cached_issue}
        }

        restart_closed_sessions(
            assessments={str(working_folder): make_assessment(str(working_folder))},
            cached_issues_by_repo=cached_issues,
        )

        # Verify _prepare_restart_branch was called
        assert len(prepare_calls) == 1
        assert prepare_calls[0]["status"] == "status-01:created"
        assert prepare_calls[0]["issue"] == 123

        # Restart records restarted_at as an aware UTC ISO timestamp
        assert len(update_pid_calls) == 1
        assert update_pid_calls[0]["pid"] == 9999
        restarted_at = datetime.fromisoformat(update_pid_calls[0]["restarted_at"])
        assert restarted_at.utcoffset() == timedelta(0)

    def test_restart_skips_status_04_without_branch(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: Any
    ) -> None:
        """Status-04 without linked branch skips restart."""
        import logging

        sessions_file = tmp_path / "sessions.json"
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.sessions.get_sessions_file_path",
            lambda: sessions_file,
        )
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.session_restart._get_configured_repos",
            lambda: {"owner/repo"},
        )

        # Mock IssueBranchManager to avoid token validation
        patch_branch_cache(
            monkeypatch, "mcp_coder.workflows.vscodeclaude.session_restart"
        )

        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.session_restart._prepare_restart_branch",
            lambda **kwargs: BranchPrepResult(False, "No branch", None),
        )

        working_folder = tmp_path / "repo_456"
        working_folder.mkdir()

        session = {
            "folder": str(working_folder),
            "repo": "owner/repo",
            "issue_number": 456,
            "status": "status-04:plan-review",
            "vscode_pid": None,
            "vscode_pid_create_time": None,
            "last_active": None,
            "last_active_rule": None,
            "started_at": "2024-01-01T00:00:00Z",
            "is_intervention": False,
        }
        store = {"sessions": [session], "last_updated": ""}
        sessions_file.write_text(json.dumps(store))

        cached_issue = make_issue_data(
            number=456,
            title="Test",
            labels=["status-04:plan-review"],
            url="",
        )
        cached_issues: dict[str, dict[int, IssueData]] = {
            "owner/repo": {456: cached_issue}
        }

        with caplog.at_level(logging.WARNING):
            result = restart_closed_sessions(
                assessments={str(working_folder): make_assessment(str(working_folder))},
                cached_issues_by_repo=cached_issues,
            )

        # VSCode should NOT be launched
        assert result == [
            RestartResult(str(working_folder), skip_reason="branch check: No branch")
        ]
        assert "No branch" in caplog.text

    def test_restart_skips_dirty_repo(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: Any
    ) -> None:
        """Dirty repo skips restart with Dirty reason."""
        import logging

        sessions_file = tmp_path / "sessions.json"
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.sessions.get_sessions_file_path",
            lambda: sessions_file,
        )
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.session_restart._get_configured_repos",
            lambda: {"owner/repo"},
        )

        # Mock IssueBranchManager to avoid token validation
        patch_branch_cache(
            monkeypatch, "mcp_coder.workflows.vscodeclaude.session_restart"
        )

        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.session_restart._prepare_restart_branch",
            lambda **kwargs: BranchPrepResult(False, "Dirty", None),
        )

        working_folder = tmp_path / "repo_789"
        working_folder.mkdir()

        session = {
            "folder": str(working_folder),
            "repo": "owner/repo",
            "issue_number": 789,
            "status": "status-07:code-review",
            "vscode_pid": None,
            "vscode_pid_create_time": None,
            "last_active": None,
            "last_active_rule": None,
            "started_at": "2024-01-01T00:00:00Z",
            "is_intervention": False,
        }
        store = {"sessions": [session], "last_updated": ""}
        sessions_file.write_text(json.dumps(store))

        cached_issue = make_issue_data(
            number=789,
            title="Test",
            labels=["status-07:code-review"],
            url="",
        )
        cached_issues: dict[str, dict[int, IssueData]] = {
            "owner/repo": {789: cached_issue}
        }

        with caplog.at_level(logging.WARNING):
            result = restart_closed_sessions(
                assessments={str(working_folder): make_assessment(str(working_folder))},
                cached_issues_by_repo=cached_issues,
            )

        assert result == [
            RestartResult(str(working_folder), skip_reason="branch check: Dirty")
        ]
        assert "Dirty" in caplog.text

    def test_restart_switches_branch_on_status_change(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Status change from 01 to 04 switches branch - status file written once."""
        sessions_file = tmp_path / "sessions.json"
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.sessions.get_sessions_file_path",
            lambda: sessions_file,
        )
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.session_restart._get_configured_repos",
            lambda: {"owner/repo"},
        )

        # Mock IssueBranchManager to avoid token validation
        patch_branch_cache(
            monkeypatch, "mcp_coder.workflows.vscodeclaude.session_restart"
        )

        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.session_restart._prepare_restart_branch",
            lambda **kwargs: BranchPrepResult(True, None, "feat-123"),
        )

        # Track calls to create_status_file across all modules
        status_file_calls: list[dict[str, Any]] = []

        def mock_create_status(**kwargs: Any) -> None:
            status_file_calls.append(kwargs)

        # Patch create_status_file in both orchestrator and status_file modules
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.session_launch.create_status_file",
            mock_create_status,
        )
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.status_file.create_status_file",
            mock_create_status,
        )

        # Mock create_startup_script to avoid Linux NotImplementedError
        mock_script_path = tmp_path / ".vscodeclaude_start.bat"
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.session_launch.create_startup_script",
            lambda **kwargs: mock_script_path,
        )
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.startup_script.create_startup_script",
            lambda **kwargs: mock_script_path,
        )

        # Current branch read after checkout is the branch that was checked out
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.session_launch.get_current_branch_name",
            lambda _path: "feat-123",
        )

        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.session_restart.launch_vscode",
            lambda *_args: 9999,
        )

        working_folder = tmp_path / "repo_123"
        working_folder.mkdir()
        workspace_file = tmp_path / "repo_123.code-workspace"
        workspace_file.write_text("{}")

        session = {
            "folder": str(working_folder),
            "repo": "owner/repo",
            "issue_number": 123,
            "status": "status-01:created",
            "vscode_pid": None,
            "vscode_pid_create_time": None,
            "last_active": None,
            "last_active_rule": None,
            "started_at": "2024-01-01T00:00:00Z",
            "is_intervention": False,
        }
        store = {"sessions": [session], "last_updated": ""}
        sessions_file.write_text(json.dumps(store))

        # Issue is now at status-04
        cached_issue = make_issue_data(
            number=123,
            title="Test Issue",
            labels=["status-04:plan-review"],
        )
        cached_issues: dict[str, dict[int, IssueData]] = {
            "owner/repo": {123: cached_issue}
        }

        result = restart_closed_sessions(
            assessments={str(working_folder): make_assessment(str(working_folder))},
            cached_issues_by_repo=cached_issues,
        )

        # Session should be restarted
        assert len(result) == 1
        assert result[0].folder == str(working_folder)
        assert result[0].session is not None
        assert result[0].skip_reason == ""

        # Status file should be called ONCE (inside regenerate_session_files)
        assert len(status_file_calls) == 1
        assert status_file_calls[0]["branch_name"] == "feat-123"

    def test_intervention_session_follows_same_rules(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: Any
    ) -> None:
        """Intervention sessions follow same branch rules."""
        import logging

        sessions_file = tmp_path / "sessions.json"
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.sessions.get_sessions_file_path",
            lambda: sessions_file,
        )
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.session_restart._get_configured_repos",
            lambda: {"owner/repo"},
        )
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.session_restart._prepare_restart_branch",
            lambda **kwargs: BranchPrepResult(False, "No branch", None),
        )
        patch_branch_cache(
            monkeypatch, "mcp_coder.workflows.vscodeclaude.session_restart"
        )

        working_folder = tmp_path / "repo_999"
        working_folder.mkdir()

        session = {
            "folder": str(working_folder),
            "repo": "owner/repo",
            "issue_number": 999,
            "status": "status-04:plan-review",
            "vscode_pid": None,
            "started_at": "2024-01-01T00:00:00Z",
            "is_intervention": True,  # Intervention session
        }
        store = {"sessions": [session], "last_updated": ""}
        sessions_file.write_text(json.dumps(store))

        cached_issue = make_issue_data(
            number=999,
            title="Test",
            labels=["status-04:plan-review"],
            url="",
        )
        cached_issues: dict[str, dict[int, IssueData]] = {
            "owner/repo": {999: cached_issue}
        }

        with caplog.at_level(logging.WARNING):
            result = restart_closed_sessions(
                assessments={str(working_folder): make_assessment(str(working_folder))},
                cached_issues_by_repo=cached_issues,
            )

        # Should skip even for intervention
        assert result == [
            RestartResult(str(working_folder), skip_reason="branch check: No branch")
        ]

    def test_regenerate_reads_branch_after_checkout(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """regenerate_session_files reads current branch from git after checkout."""

        # Create working folder structure
        working_folder = tmp_path / "repo_123"
        working_folder.mkdir()

        from mcp_coder.workflows.vscodeclaude.types import VSCodeClaudeSession

        session: VSCodeClaudeSession = {
            "folder": str(working_folder),
            "repo": "owner/repo",
            "issue_number": 123,
            "status": "status-04:plan-review",
            "vscode_pid": None,
            "vscode_pid_create_time": None,
            "last_active": None,
            "last_active_rule": None,
            "started_at": "2024-01-01T00:00:00Z",
            "is_intervention": False,
        }

        issue = make_issue_data(
            number=123,
            title="Test Issue",
            labels=["status-04:plan-review"],
        )

        # Track get_current_branch_name calls
        branch_calls: list[Path] = []
        status_file_calls: list[dict[str, Any]] = []

        def mock_get_branch(path: Path) -> str:
            branch_calls.append(path)
            return "feature/test-branch"

        def mock_create_status(**kwargs: Any) -> None:
            status_file_calls.append(kwargs)

        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.session_launch.get_current_branch_name",
            mock_get_branch,
        )
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.session_launch.create_status_file",
            mock_create_status,
        )
        # Also patch in status_file module since that's where it's imported from
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.status_file.create_status_file",
            mock_create_status,
        )

        # Mock create_startup_script to avoid Linux NotImplementedError
        mock_script_path = tmp_path / ".vscodeclaude_start.bat"
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.session_launch.create_startup_script",
            lambda **kwargs: mock_script_path,
        )
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.startup_script.create_startup_script",
            lambda **kwargs: mock_script_path,
        )

        # Call regenerate_session_files
        from mcp_coder.workflows.vscodeclaude.session_launch import (
            regenerate_session_files,
        )

        regenerate_session_files(session, issue)

        # Verify the current branch was read from the session folder
        assert branch_calls == [working_folder]

        # Verify create_status_file was called with branch from git
        assert len(status_file_calls) == 1
        assert status_file_calls[0]["branch_name"] == "feature/test-branch"


class TestRestartClosedSessionsResults:
    """One result per restart tried; REMOVE_MISSING is cleanup's and adds none."""

    @staticmethod
    def _session(folder: Path, issue_number: int) -> dict[str, Any]:
        return {
            "folder": str(folder),
            "repo": "owner/repo",
            "issue_number": issue_number,
            "status": "status-01:created",
            "vscode_pid": None,
            "vscode_pid_create_time": None,
            "last_active": None,
            "last_active_rule": None,
            "started_at": "2024-01-01T00:00:00Z",
            "is_intervention": False,
        }

    @staticmethod
    def _run(
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        results: list[RestartResult] | None = None,
    ) -> list[RestartResult]:
        restart = "mcp_coder.workflows.vscodeclaude.session_restart"
        sessions_file = tmp_path / "sessions.json"
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.sessions.get_sessions_file_path",
            lambda: sessions_file,
        )
        monkeypatch.setattr(f"{restart}._get_configured_repos", lambda: {"owner/repo"})
        patch_branch_cache(monkeypatch, restart)
        monkeypatch.setattr(
            f"{restart}._prepare_restart_branch",
            lambda **kw: BranchPrepResult(True, None, None),
        )
        monkeypatch.setattr(
            f"{restart}.regenerate_session_files",
            lambda session, issue: tmp_path / "script.bat",
        )
        monkeypatch.setattr(f"{restart}.launch_vscode", lambda *_args: 9999)

        live = tmp_path / "repo_123"
        live.mkdir()
        (tmp_path / "repo_123.code-workspace").write_text("{}")
        missing = tmp_path / "repo_456"
        store = {
            "sessions": [
                TestRestartClosedSessionsResults._session(live, 123),
                TestRestartClosedSessionsResults._session(missing, 456),
            ],
            "last_updated": "",
        }
        sessions_file.write_text(json.dumps(store))
        cached_issues: dict[str, dict[int, IssueData]] = {
            "owner/repo": {
                123: make_issue_data(number=123, labels=["status-01:created"])
            }
        }

        return restart_closed_sessions(
            assessments={
                str(live): make_assessment(str(live)),
                str(missing): make_assessment(
                    str(missing), action=SessionAction.REMOVE_MISSING
                ),
            },
            cached_issues_by_repo=cached_issues,
            results=results,
        )

    def test_restarted_result_and_keeps_remove_missing(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        result = self._run(tmp_path, monkeypatch)

        assert [r.folder for r in result] == [str(tmp_path / "repo_123")]
        assert result[0].session is not None
        assert result[0].session["issue_number"] == 123
        assert result[0].skip_reason == ""
        stored = json.loads((tmp_path / "sessions.json").read_text())["sessions"]
        assert str(tmp_path / "repo_456") in [s["folder"] for s in stored]

    def test_fills_and_returns_the_given_list(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        results: list[RestartResult] = []

        result = self._run(tmp_path, monkeypatch, results)

        assert result is results
        assert [r.folder for r in results] == [str(tmp_path / "repo_123")]


def _stored(folder: str, issue_number: int) -> VSCodeClaudeSession:
    return {
        "folder": folder,
        "repo": "owner/repo",
        "issue_number": issue_number,
        "status": "status-07:code-review",
        "vscode_pid": 9999,
        "vscode_pid_create_time": None,
        "last_active": None,
        "last_active_rule": None,
        "started_at": "2024-01-01T00:00:00Z",
        "is_intervention": False,
    }


class TestRecordRestarted:
    """record_restarted records one ``restarted`` outcome per restarted result."""

    def test_one_outcome_per_restarted_none_for_skipped(self) -> None:
        outcomes: list[LaunchOutcome] = []

        record_restarted(
            outcomes,
            [
                RestartResult("C:/w/a", session=_stored("C:/w/a", 1)),
                RestartResult("C:/w/b", skip_reason="branch check: Dirty"),
                RestartResult("C:/w/c", session=_stored("C:/w/c", 3)),
            ],
        )

        assert [(o.repo, o.issue, o.kind, o.reason) for o in outcomes] == [
            ("owner/repo", 1, "restarted", "status-07:code-review"),
            ("owner/repo", 3, "restarted", "status-07:code-review"),
        ]

    def test_none_records_nothing(self) -> None:
        record_restarted(None, [RestartResult("C:/w/a", session=_stored("C:/w/a", 1))])

    def test_no_results_records_nothing(self) -> None:
        outcomes: list[LaunchOutcome] = []

        record_restarted(outcomes, [])

        assert not outcomes
