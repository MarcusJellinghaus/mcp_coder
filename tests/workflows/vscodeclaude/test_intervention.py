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
def prepare_mock(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    """Patch the intervention collaborators; return the launch mock."""
    issue_manager = MagicMock()
    issue_manager.get_issue.return_value = {
        "number": 42,
        "title": "Test",
        "labels": [],
        "state": "open",
        "url": "",
    }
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
        mock_issue_mgr.get_issue.return_value = {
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
