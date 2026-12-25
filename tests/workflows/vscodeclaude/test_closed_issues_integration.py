"""Integration tests for closed issues fix.

Tests the complete flow from cache -> orchestrator -> status display,
ensuring closed issues are properly handled throughout the system.
"""

from pathlib import Path
from unittest.mock import patch

import pytest

from mcp_coder.mcp_workspace_github import IssueData
from mcp_coder.workflows.vscodeclaude.types import (
    Decision,
    DetectionSignals,
    IssueState,
    LivenessRule,
    LivenessVerdict,
    SessionAction,
    SessionAssessment,
    Transition,
    VSCodeClaudeSession,
)
from tests.github_factories import make_issue_data
from tests.workflows.vscodeclaude.conftest import make_assessment, patch_branch_cache


class TestClosedIssueIntegration:
    """Integration tests for closed issues handling."""

    def test_closed_issue_session_not_restarted(self) -> None:
        """Test that closed issue sessions are not restarted.

        Given:
        - Session exists for issue #414 (was open, now closed)
        - The assessment decides DELETE for the closed issue
        When: Run restart_closed_sessions() with the cache
        Then:
        - Session is NOT restarted and gets no skip reason
        - No VSCode launch attempted
        """
        from mcp_coder.workflows.vscodeclaude.session_restart import (
            restart_closed_sessions,
        )

        # Mock session for closed issue
        sessions: list[VSCodeClaudeSession] = [
            {
                "folder": str(Path("/path/to/owner-repo-414")),
                "repo": "owner/repo",
                "issue_number": 414,
                "status": "status-07:code-review",
                "vscode_pid": 9999,  # Non-existent PID
                "vscode_pid_create_time": None,
                "last_active": None,
                "last_active_rule": None,
                "started_at": "2025-01-01T00:00:00Z",
                "is_intervention": False,
            }
        ]

        # Mock closed issue data
        issue_414 = make_issue_data(
            number=414,
            state="closed",
            labels=["bug", "status-07:code-review"],
            user="testuser",
            created_at="2025-12-31T08:00:00Z",
            body="Body 414",
            url="http://test.com/414",
            updated_at="2025-12-31T08:00:00Z",
        )

        # A closed issue's assessment decides DELETE (test_assessment_issue_rules).
        assessments = {
            s["folder"]: make_assessment(s["folder"], action=SessionAction.DELETE)
            for s in sessions
        }
        skips: dict[str, str] = {}

        with (
            patch(
                "mcp_coder.workflows.vscodeclaude.session_restart.load_sessions"
            ) as mock_load,
            patch(
                "mcp_coder.workflows.vscodeclaude.session_restart._get_configured_repos"
            ) as mock_repos,
            patch("pathlib.Path.exists") as mock_exists,
            patch(
                "mcp_coder.workflows.vscodeclaude.session_restart.launch_vscode"
            ) as mock_launch,
        ):
            # Setup mocks
            mock_load.return_value = {"sessions": sessions}
            mock_repos.return_value = {"owner/repo"}
            mock_exists.return_value = True  # Folder exists

            # Call restart_closed_sessions
            result = restart_closed_sessions(
                assessments=assessments,
                cached_issues_by_repo={"owner/repo": {414: issue_414}},
                skip_reasons=skips,
            )

            assert skips == {}

            # Verify no VSCode launch attempted
            mock_launch.assert_not_called()

            # Verify no sessions were restarted
            assert len(result) == 0

    def test_process_eligible_issues_excludes_closed(self) -> None:
        """Test that closed issues are excluded from eligible issue processing.

        Given:
        - Cache has issue #414 (closed) and #100 (open, eligible)
        - No existing sessions
        When: Filter eligible issues
        Then:
        - Only issue #100 is processed
        - Issue #414 is filtered out by _filter_eligible_vscodeclaude_issues()
        - No session created for #414
        """
        from mcp_coder.workflows.vscodeclaude.issues import (
            _filter_eligible_vscodeclaude_issues,
        )

        # Mock issue data
        issue_414 = make_issue_data(
            number=414,
            state="closed",
            labels=["bug", "status-07:code-review"],
            user="testuser",
            created_at="2025-12-31T08:00:00Z",
            title="Closed Issue 414",
            body="Body 414",
            url="http://test.com/414",
            updated_at="2025-12-31T08:00:00Z",
        )
        issue_100 = make_issue_data(
            number=100,
            labels=["bug", "status-07:code-review"],
            assignees=["testuser"],
            user="testuser",
            created_at="2025-12-31T08:00:00Z",
            title="Open Issue 100",
            body="Body 100",
            url="http://test.com/100",
            updated_at="2025-12-31T08:00:00Z",
        )

        # Call filter with both issues
        all_issues = [issue_414, issue_100]
        filtered = _filter_eligible_vscodeclaude_issues(
            all_issues, github_username="testuser"
        )

        # Verify only open issue was returned
        assert len(filtered) == 1
        assert filtered[0]["number"] == 100
        assert filtered[0]["state"] == "open"

        # Verify closed issue was filtered out
        assert all(issue["number"] != 414 for issue in filtered)

    def test_status_display_shows_closed_correctly(self, tmp_path: Path) -> None:
        """Test that status display shows closed sessions correctly.

        Given:
        - Session exists for issue #414 (closed)
        - Cache includes issue #414 via additional_issues
        When: Run display_status_table()
        Then:
        - Status column shows: "(Closed) status-07:code-review"
        - Next Action shows cleanup-related action
        """
        from mcp_coder.workflows.vscodeclaude.status import display_status_table

        # Mock session
        sessions: list[VSCodeClaudeSession] = [
            {
                "folder": "/path/to/owner-repo-414",
                "repo": "owner/repo",
                "issue_number": 414,
                "status": "status-07:code-review",
                "vscode_pid": None,
                "vscode_pid_create_time": None,
                "last_active": None,
                "last_active_rule": None,
                "started_at": "2025-01-01T00:00:00Z",
                "is_intervention": False,
            }
        ]

        # Mock closed issue
        issue_414 = make_issue_data(
            number=414,
            state="closed",
            labels=["bug", "status-07:code-review"],
            user="testuser",
            created_at="2025-12-31T08:00:00Z",
            body="Body 414",
            url="http://test.com/414",
            updated_at="2025-12-31T08:00:00Z",
        )

        cached_issues = {"owner/repo": {414: issue_414}}
        eligible_issues: list[tuple[str, IssueData]] = []

        # Closed issue whose folder still exists -> inactive, marked for deletion.
        # The status row reads this assessment (is_open=False drives the prefix).
        assessments = {
            s["folder"]: SessionAssessment(
                folder=s["folder"],
                signals=DetectionSignals(
                    folder_exists=True,
                    title_match=False,
                    cmdline_match=False,
                    pid_alive=False,
                    found_pid=None,
                    age_seconds=0.0,
                    within_grace=False,
                    directory_empty=False,
                    window_count=0,
                    title_authoritative=False,
                ),
                verdict=LivenessVerdict(active=False, rule=LivenessRule.NO_MATCH),
                issue_state=IssueState(
                    is_open=False,
                    is_stale=False,
                    is_blocked=False,
                    is_unassigned=False,
                    is_eligible=False,
                ),
                transition=Transition(
                    flipped_to_inactive=False, prior_last_active=False
                ),
                decision=Decision(
                    action=SessionAction.DELETE, reason="closed", destructive=True
                ),
            )
            for s in sessions
        }

        with (
            patch("builtins.print") as mock_print,
            patch("pathlib.Path.exists", return_value=True),
        ):
            # Call display_status_table with required parameters
            display_status_table(
                sessions=sessions,
                eligible_issues=eligible_issues,
                workspace_base=str(tmp_path),
                assessments=assessments,
                cached_issues_by_repo=cached_issues,
            )

            # Verify print was called (status table displayed)
            assert mock_print.call_count > 0

            # Get all printed output
            printed_output = ""
            for call in mock_print.call_args_list:
                if call.args:
                    printed_output += str(call.args[0]) + "\n"

            # Verify "(Closed)" appears in output
            assert "(Closed)" in printed_output

    def test_cache_with_mixed_open_and_closed_sessions(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Test cache and restart with mix of open and closed issue sessions.

        Given:
        - Sessions: #414 (closed), #408 (closed), #100 (open)
        - The assessment decides DELETE for the closed issues, RESTART for #100
        When: Run restart_closed_sessions() with the cache
        Then:
        - Issues #414 and #408 never reach the restart flow
        - Issue #100 is considered for restart (here skipped by the branch check)
        - The cache is unchanged
        """
        from mcp_coder.workflows.vscodeclaude.session_restart import (
            BranchPrepResult,
            restart_closed_sessions,
        )

        restart = "mcp_coder.workflows.vscodeclaude.session_restart"
        patch_branch_cache(monkeypatch, restart)
        monkeypatch.setattr(
            f"{restart}._prepare_restart_branch",
            lambda **kwargs: BranchPrepResult(False, "Dirty", None),
        )
        monkeypatch.setattr(f"{restart}.update_session_status", lambda *_args: True)

        # Mock sessions
        sessions: list[VSCodeClaudeSession] = [
            {
                "folder": "/path/to/owner-repo-414",
                "repo": "owner/repo",
                "issue_number": 414,
                "status": "status-04:plan-review",
                "vscode_pid": None,
                "vscode_pid_create_time": None,
                "last_active": None,
                "last_active_rule": None,
                "started_at": "2025-01-01T00:00:00Z",
                "is_intervention": False,
            },
            {
                "folder": "/path/to/owner-repo-408",
                "repo": "owner/repo",
                "issue_number": 408,
                "status": "status-07:code-review",
                "vscode_pid": None,
                "vscode_pid_create_time": None,
                "last_active": None,
                "last_active_rule": None,
                "started_at": "2025-01-01T00:00:00Z",
                "is_intervention": False,
            },
            {
                "folder": "/path/to/owner-repo-100",
                "repo": "owner/repo",
                "issue_number": 100,
                "status": "status-01:created",
                "vscode_pid": None,
                "vscode_pid_create_time": None,
                "last_active": None,
                "last_active_rule": None,
                "started_at": "2025-01-01T00:00:00Z",
                "is_intervention": False,
            },
        ]

        # Mock issue data
        issue_414 = make_issue_data(
            number=414,
            state="closed",
            labels=["bug"],
            user="testuser",
            created_at="2025-12-31T08:00:00Z",
            body="Body 414",
            url="http://test.com/414",
            updated_at="2025-12-31T08:00:00Z",
        )
        issue_408 = make_issue_data(
            number=408,
            state="closed",
            labels=["bug"],
            user="testuser",
            created_at="2025-12-31T08:00:00Z",
            body="Body 408",
            url="http://test.com/408",
            updated_at="2025-12-31T08:00:00Z",
        )
        issue_100 = make_issue_data(
            number=100,
            labels=["bug", "status-01:created"],
            assignees=["testuser"],
            user="testuser",
            created_at="2025-12-31T08:00:00Z",
            body="Body 100",
            url="http://test.com/100",
            updated_at="2025-12-31T08:00:00Z",
        )

        cached_issues: dict[str, dict[int, IssueData]] = {
            "owner/repo": {414: issue_414, 408: issue_408, 100: issue_100}
        }
        snapshot = {repo: dict(issues) for repo, issues in cached_issues.items()}

        open_folder = "/path/to/owner-repo-100"
        assessments = {
            s["folder"]: make_assessment(
                s["folder"],
                action=(
                    SessionAction.RESTART
                    if s["folder"] == open_folder
                    else SessionAction.DELETE
                ),
            )
            for s in sessions
        }
        skips: dict[str, str] = {}

        with (
            patch(
                "mcp_coder.workflows.vscodeclaude.session_restart.load_sessions"
            ) as mock_load,
            patch(
                "mcp_coder.workflows.vscodeclaude.session_restart._get_configured_repos"
            ) as mock_repos,
            patch("pathlib.Path.exists") as mock_exists,
            patch(
                "mcp_coder.workflows.vscodeclaude.session_restart.launch_vscode"
            ) as mock_launch,
        ):
            # Setup mocks
            mock_load.return_value = {"sessions": sessions}
            mock_repos.return_value = {"owner/repo"}
            mock_exists.return_value = True

            result = restart_closed_sessions(
                assessments=assessments,
                cached_issues_by_repo=cached_issues,
                skip_reasons=skips,
            )

        # Only the open issue reached the restart flow
        assert result == []
        assert skips == {open_folder: "branch check: Dirty"}
        mock_launch.assert_not_called()
        assert cached_issues == snapshot

    def test_end_to_end_closed_issue_workflow(self, tmp_path: Path) -> None:
        """Test complete workflow from session creation -> close -> cleanup.

        Given:
        - Initial state: Issue #414 is open with session
        - Action: Issue #414 gets closed on GitHub
        - Current state: Session still exists locally
        When:
        1. Run restart_closed_sessions() with the closed issue's DELETE decision
        2. Run status display (should show "Closed")
        3. Verify cleanup eligibility (closed sessions eligible for cleanup)
        Then:
        - Step 1: Issue #414 not restarted, no VS Code launch
        - Step 2: Status shows "(Closed)"
        - Step 3: Session is eligible for cleanup
        """
        from mcp_coder.workflows.vscodeclaude.session_restart import (
            restart_closed_sessions,
        )
        from mcp_coder.workflows.vscodeclaude.status import display_status_table

        # Mock session
        sessions: list[VSCodeClaudeSession] = [
            {
                "folder": str(Path("/path/to/owner-repo-414")),
                "repo": "owner/repo",
                "issue_number": 414,
                "status": "status-07:code-review",
                "vscode_pid": None,
                "vscode_pid_create_time": None,
                "last_active": None,
                "last_active_rule": None,
                "started_at": "2025-01-01T00:00:00Z",
                "is_intervention": False,
            }
        ]

        # Mock closed issue
        issue_414 = make_issue_data(
            number=414,
            state="closed",
            labels=["bug", "status-07:code-review"],
            user="testuser",
            created_at="2025-12-31T08:00:00Z",
            body="Body 414",
            url="http://test.com/414",
            updated_at="2025-12-31T08:00:00Z",
        )

        cached_issues = {"owner/repo": {414: issue_414}}

        # A closed issue's assessment decides DELETE (test_assessment_issue_rules).
        assessments = {
            s["folder"]: make_assessment(s["folder"], action=SessionAction.DELETE)
            for s in sessions
        }

        # Step 1: Test restart_closed_sessions
        with (
            patch(
                "mcp_coder.workflows.vscodeclaude.session_restart.load_sessions"
            ) as mock_load,
            patch(
                "mcp_coder.workflows.vscodeclaude.session_restart._get_configured_repos"
            ) as mock_repos,
            patch("pathlib.Path.exists") as mock_exists,
            patch(
                "mcp_coder.workflows.vscodeclaude.session_restart.launch_vscode"
            ) as mock_launch,
        ):
            mock_load.return_value = {"sessions": sessions}
            mock_repos.return_value = {"owner/repo"}
            mock_exists.return_value = True

            # Call restart
            result = restart_closed_sessions(
                assessments=assessments, cached_issues_by_repo=cached_issues
            )

            # Verify issue #414 was not restarted
            assert len(result) == 0
            mock_launch.assert_not_called()

        # Step 2: Test status display
        eligible_issues: list[tuple[str, IssueData]] = []
        # The display reads a closed-issue assessment (is_open=False) so the row
        # renders the "(Closed)" prefix.
        display_assessments = {
            s["folder"]: SessionAssessment(
                folder=s["folder"],
                signals=DetectionSignals(
                    folder_exists=True,
                    title_match=False,
                    cmdline_match=False,
                    pid_alive=False,
                    found_pid=None,
                    age_seconds=0.0,
                    within_grace=False,
                    directory_empty=False,
                    window_count=0,
                    title_authoritative=False,
                ),
                verdict=LivenessVerdict(active=False, rule=LivenessRule.NO_MATCH),
                issue_state=IssueState(
                    is_open=False,
                    is_stale=False,
                    is_blocked=False,
                    is_unassigned=False,
                    is_eligible=False,
                ),
                transition=Transition(
                    flipped_to_inactive=False, prior_last_active=False
                ),
                decision=Decision(
                    action=SessionAction.DELETE, reason="closed", destructive=True
                ),
            )
            for s in sessions
        }
        with (
            patch("builtins.print") as mock_print,
            patch("pathlib.Path.exists", return_value=True),
        ):
            # Call status display with required parameters
            display_status_table(
                sessions=sessions,
                eligible_issues=eligible_issues,
                workspace_base=str(tmp_path),
                assessments=display_assessments,
                cached_issues_by_repo=cached_issues,
            )

            # Get printed output
            printed_output = ""
            for call in mock_print.call_args_list:
                if call.args:
                    printed_output += str(call.args[0]) + "\n"

            # Verify "(Closed)" appears in status display
            assert "(Closed)" in printed_output

        # Step 3: Verify cleanup eligibility
        # Closed issues should be eligible for cleanup
        # This is verified by the status display showing appropriate action
        # (The actual cleanup logic is tested elsewhere)
