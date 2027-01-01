"""Tests for vscodeclaude intervention mode."""

import logging
from unittest.mock import MagicMock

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


class TestInterventionLaunch:
    """run_intervention launches an intervention session."""

    def test_passes_issue_manager_and_intervention_flag(
        self, issue_manager: MagicMock, prepare_mock: MagicMock
    ) -> None:
        result = run_intervention("repo", 42, _CONFIG)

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
            run_intervention("repo", 42, _CONFIG)

        assert not [r for r in caplog.records if _STOP_LINE in r.getMessage()]

    def test_other_error_is_reraised_unchanged(self, prepare_mock: MagicMock) -> None:
        error = RuntimeError("boom")
        prepare_mock.side_effect = error

        with pytest.raises(RuntimeError) as exc_info:
            run_intervention("repo", 42, _CONFIG)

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

        result = run_intervention("repo", 42, _CONFIG)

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

        result = run_intervention("repo", 42, _CONFIG)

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
            run_intervention("repo", 42, _CONFIG)

        assert exc_info.value.__cause__ is error
        prepare_mock.assert_not_called()
