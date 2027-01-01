"""Tests for vscodeclaude intervention mode."""

import logging
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.mcp_workspace_github import GithubException, GitHubRateLimitError
from mcp_coder.workflows.vscodeclaude.intervention import run_intervention
from mcp_coder.workflows.vscodeclaude.types import VSCodeClaudeConfig

_MOD = "mcp_coder.workflows.vscodeclaude.intervention"
_STOP_LINE = "GitHub rate limit hit"
_CONFIG: VSCodeClaudeConfig = {"workspace_base": "/tmp", "max_sessions": 3}


def _rest_rate_limit() -> GithubException:
    return GithubException(
        403,
        {"message": "API rate limit exceeded"},
        headers={"x-ratelimit-remaining": "0", "x-ratelimit-reset": "1900000000"},
    )


@pytest.fixture
def issue_manager() -> MagicMock:
    """Issue manager that finds issue 42."""
    manager = MagicMock()
    manager.find_issue.return_value = {
        "number": 42,
        "title": "Test",
        "labels": [],
        "state": "open",
        "url": "",
    }
    return manager


@pytest.fixture
def prepare_mock(
    monkeypatch: pytest.MonkeyPatch, issue_manager: MagicMock
) -> MagicMock:
    """Patch the intervention collaborators; return the launch mock."""
    branch_manager = MagicMock()
    branch_manager.get_branch_with_pr_fallback.return_value = "feature-branch"
    monkeypatch.setattr(
        f"{_MOD}.load_repo_config",
        MagicMock(return_value={"repo_url": "https://github.com/owner/repo.git"}),
    )
    monkeypatch.setattr(f"{_MOD}.IssueManager", MagicMock(return_value=issue_manager))
    monkeypatch.setattr(
        f"{_MOD}.IssueBranchManager", MagicMock(return_value=branch_manager)
    )
    monkeypatch.setattr(
        f"{_MOD}.load_repo_vscodeclaude_config", MagicMock(return_value={})
    )
    prepare = MagicMock(return_value={"issue_number": 42})
    monkeypatch.setattr(f"{_MOD}.prepare_and_launch_session", prepare)
    return prepare


class TestSkipGithubInstallWiring:
    """run_intervention passes skip_github_install through."""

    @patch(f"{_MOD}.prepare_and_launch_session")
    @patch(f"{_MOD}.load_repo_vscodeclaude_config")
    @patch(f"{_MOD}.IssueBranchManager")
    @patch(f"{_MOD}.IssueManager")
    @patch(f"{_MOD}.load_repo_config")
    def test_handle_intervention_mode_passes_skip_github_install(
        self,
        mock_load_repo: MagicMock,
        mock_issue_mgr_cls: MagicMock,
        mock_branch_mgr_cls: MagicMock,
        mock_load_repo_vsc: MagicMock,
        mock_prepare: MagicMock,
    ) -> None:
        """run_intervention passes skip_github_install to prepare_and_launch_session."""
        mock_load_repo.return_value = {
            "repo_url": "https://github.com/owner/repo.git",
        }
        mock_issue_mgr = MagicMock()
        mock_issue_mgr.find_issue.return_value = {
            "number": 42,
            "title": "Test",
            "labels": [],
            "state": "open",
            "url": "",
        }
        mock_issue_mgr_cls.return_value = mock_issue_mgr

        mock_branch_mgr = MagicMock()
        mock_branch_mgr.get_branch_with_pr_fallback.return_value = "feature-branch"
        mock_branch_mgr_cls.return_value = mock_branch_mgr

        mock_load_repo_vsc.return_value = {}
        mock_prepare.return_value = {
            "issue_number": 42,
            "repo": "owner/repo",
            "folder": "/tmp/test",
            "status": "open",
            "vscode_pid": 1234,
            "is_intervention": True,
            "started_at": "2024-01-01",
        }

        vscodeclaude_config: VSCodeClaudeConfig = {
            "workspace_base": "/tmp",
            "max_sessions": 3,
        }

        run_intervention("mcp_coder", 42, vscodeclaude_config, skip_github_install=True)

        mock_prepare.assert_called_once()
        call_kwargs = mock_prepare.call_args[1]
        assert call_kwargs["skip_github_install"] is True


class TestInterventionLaunch:
    """run_intervention launches an intervention session."""

    def test_passes_issue_manager_and_intervention_flag(
        self, issue_manager: MagicMock, prepare_mock: MagicMock
    ) -> None:
        result = run_intervention("repo", 42, _CONFIG, skip_github_install=False)

        assert result == 0
        kwargs = prepare_mock.call_args.kwargs
        assert kwargs["issue_manager"] is issue_manager
        assert kwargs["is_intervention"] is True


class TestInterventionRateLimit:
    """run_intervention converts a rate limit and raises it."""

    def test_rate_limit_raises_without_stop_line(
        self, prepare_mock: MagicMock, caplog: pytest.LogCaptureFixture
    ) -> None:
        prepare_mock.side_effect = _rest_rate_limit()

        with caplog.at_level(logging.DEBUG), pytest.raises(GitHubRateLimitError):
            run_intervention("repo", 42, _CONFIG, skip_github_install=False)

        assert not [r for r in caplog.records if _STOP_LINE in r.getMessage()]

    def test_other_error_is_reraised_unchanged(self, prepare_mock: MagicMock) -> None:
        error = RuntimeError("boom")
        prepare_mock.side_effect = error

        with pytest.raises(RuntimeError) as exc_info:
            run_intervention("repo", 42, _CONFIG, skip_github_install=False)

        assert exc_info.value is error


class TestInterventionIssueRead:
    """A missing issue and a failed read are reported apart."""

    def test_missing_issue_is_not_found(
        self,
        issue_manager: MagicMock,
        prepare_mock: MagicMock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        issue_manager.find_issue.return_value = None

        result = run_intervention("repo", 42, _CONFIG, skip_github_install=False)

        assert result == 1
        assert "Issue #42 not found" in caplog.messages
        prepare_mock.assert_not_called()

    @pytest.mark.parametrize(
        "error",
        [
            GithubException(502, {"message": "Bad Gateway"}),
            ConnectionError("connection refused"),
        ],
    )
    def test_read_failure_is_not_reported_as_missing(
        self,
        issue_manager: MagicMock,
        prepare_mock: MagicMock,
        caplog: pytest.LogCaptureFixture,
        error: Exception,
    ) -> None:
        issue_manager.find_issue.side_effect = error

        result = run_intervention("repo", 42, _CONFIG, skip_github_install=False)

        assert result == 1
        errors = [r for r in caplog.records if r.levelno == logging.ERROR]
        assert [r.getMessage() for r in errors] == [
            f"Could not read issue #42 from GitHub: {error}"
        ]
        assert errors[0].exc_info is None
        assert not [m for m in caplog.messages if "not found" in m]
        prepare_mock.assert_not_called()

    def test_rate_limit_keeps_original_cause(
        self, issue_manager: MagicMock, prepare_mock: MagicMock
    ) -> None:
        error = _rest_rate_limit()
        issue_manager.find_issue.side_effect = error

        with pytest.raises(GitHubRateLimitError) as exc_info:
            run_intervention("repo", 42, _CONFIG, skip_github_install=False)

        assert exc_info.value.__cause__ is error
        prepare_mock.assert_not_called()
