"""Tests for process_eligible_issues: capacity, outcomes, trust and install flag."""

import logging
from typing import Any
from unittest.mock import MagicMock

import pytest

from mcp_coder.mcp_workspace_github import IssueData
from mcp_coder.workflows.vscodeclaude.eligible_launch import process_eligible_issues
from mcp_coder.workflows.vscodeclaude.types import LaunchOutcome
from tests.github_factories import make_issue_data
from tests.workflows.vscodeclaude.conftest import patch_branch_cache

LAUNCH = "mcp_coder.workflows.vscodeclaude.eligible_launch"


class TestProcessEligibleIssuesMaxSessions:
    """Tests for the max_sessions limit in process_eligible_issues()."""

    def test_process_eligible_issues_respects_max_sessions(
        self,
    ) -> None:
        """Doesn't start sessions beyond max."""
        # Should return empty since already at/above max
        sessions = process_eligible_issues(
            repo_name="test",
            repo_config={"repo_url": "https://github.com/owner/repo.git"},
            vscodeclaude_config={"workspace_base": "/tmp", "max_sessions": 2},
            max_sessions=2,
            current_count=2,
        )

        assert sessions == []

    def test_process_eligible_issues_at_capacity_log_is_debug(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        """The per-repo 'Already at max sessions' line is emitted at DEBUG."""
        with caplog.at_level(logging.DEBUG):
            process_eligible_issues(
                repo_name="test",
                repo_config={"repo_url": "https://github.com/owner/repo.git"},
                vscodeclaude_config={"workspace_base": "/tmp", "max_sessions": 2},
                max_sessions=2,
                current_count=2,
            )

        levels = [
            r.levelno
            for r in caplog.records
            if "Already at max sessions" in r.getMessage()
        ]
        assert levels == [logging.DEBUG]


class TestProcessEligibleIssuesPrefetchedIssues:
    """Tests for pre-fetched issues bypassing get_all_cached_issues."""

    def test_pre_fetched_issues_bypasses_get_all_cached_issues(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When all_cached_issues is passed, get_all_cached_issues is not called."""
        mock_issue = make_issue_data(
            number=101,
            title="Pre-fetched Issue",
            labels=["status-01:created"],
            assignees=["testuser"],
        )

        # Mock IssueManager and IssueBranchManager to avoid token validation
        mock_issue_manager = MagicMock()
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.eligible_launch.IssueManager",
            lambda **kwargs: mock_issue_manager,
        )
        patch_branch_cache(monkeypatch, LAUNCH)

        # get_all_cached_issues must NOT be called — raises AssertionError if invoked
        def _should_not_be_called(*args: Any, **kwargs: Any) -> list[IssueData]:
            raise AssertionError("get_all_cached_issues should not be called")

        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.eligible_launch.get_all_cached_issues",
            _should_not_be_called,
        )
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.eligible_launch._filter_eligible_vscodeclaude_issues",
            lambda *args, **kwargs: [mock_issue],
        )
        mock_launch = MagicMock()
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.eligible_launch.prepare_and_launch_session",
            mock_launch,
        )
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.eligible_launch.get_session_for_issue",
            lambda *args, **kwargs: None,
        )
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.eligible_launch.get_github_username",
            lambda: "testuser",
        )
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.eligible_launch.load_repo_vscodeclaude_config",
            lambda *args, **kwargs: {},
        )

        # Pass pre-fetched issues directly — get_all_cached_issues must not be called
        process_eligible_issues(
            repo_name="test-repo",
            repo_config={"repo_url": "https://github.com/owner/repo"},
            vscodeclaude_config={"workspace_base": "/tmp", "max_sessions": 3},
            max_sessions=3,
            current_count=0,
            all_cached_issues=[mock_issue],
        )

        # The pre-fetched issue was used: session was launched once
        mock_launch.assert_called_once()


class TestProcessEligibleIssuesOutcomes:
    """process_eligible_issues records launch and capacity outcomes."""

    @staticmethod
    def _patch(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
        patch_branch_cache(monkeypatch, LAUNCH, branch="feat")
        launch = MagicMock(
            side_effect=lambda **kw: {"issue_number": kw["issue"]["number"]}
        )
        monkeypatch.setattr(f"{LAUNCH}.IssueManager", lambda **kw: MagicMock())
        monkeypatch.setattr(f"{LAUNCH}.get_github_username", lambda: "testuser")
        monkeypatch.setattr(
            f"{LAUNCH}._filter_eligible_vscodeclaude_issues", lambda i, u: i
        )
        monkeypatch.setattr(f"{LAUNCH}.get_session_for_issue", lambda *a, **kw: None)
        monkeypatch.setattr(
            f"{LAUNCH}.load_repo_vscodeclaude_config", lambda *a, **kw: {}
        )
        monkeypatch.setattr(f"{LAUNCH}.prepare_and_launch_session", launch)
        return launch

    @staticmethod
    def _issues(count: int) -> list[IssueData]:
        return [
            make_issue_data(
                number=n, labels=["status-04:plan-review"], assignees=["testuser"]
            )
            for n in range(1, count + 1)
        ]

    @staticmethod
    def _run(
        issues: list[IssueData],
        max_sessions: int,
        current_count: int,
        outcomes: list[LaunchOutcome] | None,
    ) -> list[Any]:
        return process_eligible_issues(
            repo_name="test-repo",
            repo_config={"repo_url": "https://github.com/owner/repo"},
            vscodeclaude_config={"workspace_base": "/tmp", "max_sessions": 3},
            max_sessions=max_sessions,
            current_count=current_count,
            all_cached_issues=issues,
            outcomes=outcomes,
        )

    def test_one_started_per_launch(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self._patch(monkeypatch)
        outcomes: list[LaunchOutcome] = []

        result = self._run(self._issues(2), 3, 0, outcomes)

        assert result == [{"issue_number": 1}, {"issue_number": 2}]
        assert [(o.repo, o.issue, o.kind, o.reason) for o in outcomes] == [
            ("owner/repo", 1, "started", "status-04:plan-review"),
            ("owner/repo", 2, "started", "status-04:plan-review"),
        ]

    def test_early_return_records_one_repo_level_skip(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        launch = self._patch(monkeypatch)
        outcomes: list[LaunchOutcome] = []

        result = self._run(self._issues(2), 2, 2, outcomes)

        assert result == []
        launch.assert_not_called()
        assert [(o.repo, o.issue, o.kind, o.reason) for o in outcomes] == [
            ("owner/repo", None, "skipped", "at capacity (2/2)")
        ]

    def test_cut_off_records_one_repo_level_skip(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        self._patch(monkeypatch)
        outcomes: list[LaunchOutcome] = []

        result = self._run(self._issues(3), 3, 2, outcomes)

        assert result == [{"issue_number": 1}]
        skipped = [o for o in outcomes if o.kind == "skipped"]
        assert [(o.repo, o.issue, o.reason) for o in skipped] == [
            ("owner/repo", None, "at capacity: 2 eligible issue(s) not started")
        ]
        assert [o.issue for o in outcomes if o.kind == "started"] == [1]

    def test_without_sink_returns_the_same(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        self._patch(monkeypatch)

        result = self._run(self._issues(3), 3, 2, None)

        assert result == [{"issue_number": 1}]


class TestProcessEligibleIssuesTrust:
    """process_eligible_issues hands its issue manager to the launch."""

    def test_passes_issue_manager(self, monkeypatch: pytest.MonkeyPatch) -> None:
        issue = make_issue_data(
            number=123,
            title="Test Issue",
            labels=["status-01:created"],
            assignees=["testuser"],
        )
        issue_manager = MagicMock()
        monkeypatch.setattr(f"{LAUNCH}.IssueManager", lambda **_kw: issue_manager)
        patch_branch_cache(monkeypatch, LAUNCH)
        monkeypatch.setattr(
            f"{LAUNCH}._filter_eligible_vscodeclaude_issues", lambda *_a: [issue]
        )
        monkeypatch.setattr(f"{LAUNCH}.get_session_for_issue", lambda *_a, **_kw: None)
        monkeypatch.setattr(f"{LAUNCH}.get_github_username", lambda: "testuser")
        monkeypatch.setattr(f"{LAUNCH}.load_repo_vscodeclaude_config", lambda _n: {})
        launch = MagicMock()
        monkeypatch.setattr(f"{LAUNCH}.prepare_and_launch_session", launch)

        process_eligible_issues(
            repo_name="test-repo",
            repo_config={"repo_url": "https://github.com/owner/repo"},
            vscodeclaude_config={"workspace_base": "/tmp", "max_sessions": 3},
            max_sessions=3,
            current_count=0,
            all_cached_issues=[issue],
        )

        launch.assert_called_once()
        assert launch.call_args.kwargs["issue_manager"] is issue_manager


class TestSkipGithubInstallThreading:
    """Tests for skip_github_install parameter threading through session launch functions."""

    def test_process_eligible_issues_passes_skip_github_install(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """process_eligible_issues passes skip_github_install=True to prepare_and_launch_session."""
        mock_issue = make_issue_data(
            number=123,
            title="Test Issue",
            labels=["status-01:created"],
            assignees=["testuser"],
        )

        mock_issue_manager = MagicMock()
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.eligible_launch.IssueManager",
            lambda **kwargs: mock_issue_manager,
        )
        patch_branch_cache(
            monkeypatch, "mcp_coder.workflows.vscodeclaude.eligible_launch"
        )
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.eligible_launch.get_all_cached_issues",
            lambda *args, **kwargs: [mock_issue],
        )
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.eligible_launch._filter_eligible_vscodeclaude_issues",
            lambda *args, **kwargs: [mock_issue],
        )
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.eligible_launch.get_session_for_issue",
            lambda *args, **kwargs: None,
        )
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.eligible_launch.get_github_username",
            lambda: "testuser",
        )
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.eligible_launch.load_repo_vscodeclaude_config",
            lambda *args, **kwargs: {},
        )

        mock_launch = MagicMock()
        monkeypatch.setattr(
            "mcp_coder.workflows.vscodeclaude.eligible_launch.prepare_and_launch_session",
            mock_launch,
        )

        process_eligible_issues(
            repo_name="test-repo",
            repo_config={"repo_url": "https://github.com/owner/repo"},
            vscodeclaude_config={"workspace_base": "/tmp", "max_sessions": 3},
            max_sessions=3,
            current_count=0,
            skip_github_install=True,
        )

        mock_launch.assert_called_once()
        assert mock_launch.call_args.kwargs["skip_github_install"] is True
