"""Tests for the vscodeclaude launch cycle and status collection."""

import logging
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from mcp_coder.mcp_workspace_github import (
    GithubException,
    GitHubRateLimitError,
    IssueData,
)
from mcp_coder.workflows.vscodeclaude.cycle import (
    collect_status,
    run_launch_cycle,
)
from mcp_coder.workflows.vscodeclaude.session_restart import RestartResult
from mcp_coder.workflows.vscodeclaude.types import (
    LaunchCycleResult,
    VSCodeClaudeConfig,
    VSCodeClaudeSession,
)

_MOD = "mcp_coder.workflows.vscodeclaude.cycle"
_STOP_LINE = "GitHub rate limit hit"
_CONFIG: VSCodeClaudeConfig = {"workspace_base": "/tmp", "max_sessions": 5}


def _rest_rate_limit() -> GithubException:
    return GithubException(
        403,
        {"message": "API rate limit exceeded"},
        headers={"x-ratelimit-remaining": "0", "x-ratelimit-reset": "1900000000"},
    )


def _assessment(active: bool) -> SimpleNamespace:
    return SimpleNamespace(
        verdict=SimpleNamespace(active=active),
        signals=SimpleNamespace(within_grace=False),
    )


def _session(repo: str, issue_number: int, folder: str) -> VSCodeClaudeSession:
    return VSCodeClaudeSession(
        folder=folder,
        repo=repo,
        issue_number=issue_number,
        status="status-07:code-review",
        vscode_pid=4242,
        vscode_pid_create_time=None,
        started_at="2026-01-01T00:00:00",
        is_intervention=False,
        last_active=None,
        last_active_rule=None,
    )


@pytest.fixture
def cycle_mocks(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """Patch every collaborator of run_launch_cycle with a MagicMock."""
    mocks = SimpleNamespace(
        load_sessions=MagicMock(return_value={"sessions": [], "last_updated": ""}),
        build_cached_issues_by_repo=MagicMock(
            return_value=(
                {"owner/repo1": {1: MagicMock()}, "owner/repo2": {2: MagicMock()}},
                set(),
            )
        ),
        build_assessments=MagicMock(
            return_value={"C:/w/a": _assessment(True), "C:/w/b": _assessment(False)}
        ),
        cleanup_stale_sessions=MagicMock(),
        restart_closed_sessions=MagicMock(return_value=[]),
        apply_assessments=MagicMock(),
        load_repo_config=MagicMock(
            side_effect=lambda name: {"repo_url": f"https://github.com/owner/{name}"}
        ),
        process_eligible_issues=MagicMock(return_value=[]),
    )
    for name, mock in vars(mocks).items():
        monkeypatch.setattr(f"{_MOD}.{name}", mock)
    return mocks


def _run(
    repo_names: list[str] | None = None,
    *,
    max_sessions: int = 5,
    cached_issues_by_repo: dict[str, dict[int, IssueData]] | None = None,
) -> LaunchCycleResult:
    return run_launch_cycle(
        ["repo1", "repo2"] if repo_names is None else repo_names,
        _CONFIG,
        max_sessions=max_sessions,
        cleanup=False,
        repo_filter=None,
        skip_github_install=False,
        cached_issues_by_repo=cached_issues_by_repo,
    )


def _supplied_cache() -> dict[str, dict[int, IssueData]]:
    return {"owner/repo1": {1: MagicMock()}, "owner/repo2": {2: MagicMock()}}


def _stop_lines(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if _STOP_LINE in r.getMessage()]


class TestRunLaunchCycleResult:
    """run_launch_cycle returns the cycle's data."""

    def test_result_fields(self, cycle_mocks: SimpleNamespace) -> None:
        restarted_session = _session("owner/repo1", 7, "C:/w/b")
        started_session = _session("owner/repo1", 9, "C:/w/c")

        def restart_one(**kwargs: object) -> None:
            results = kwargs["results"]
            assert isinstance(results, list)
            results.append(RestartResult("C:/w/b", session=restarted_session))

        cycle_mocks.restart_closed_sessions.side_effect = restart_one
        cycle_mocks.process_eligible_issues.side_effect = [[started_session], []]

        result = _run()

        assert result.restarted == [restarted_session]
        assert result.started == [started_session]
        assert result.current_count == 3
        assert result.max_sessions == 5
        assert result.active_folders == ["C:/w/a"]
        assert result.no_repos_configured is False
        cycle_mocks.apply_assessments.assert_called_once()

    def test_no_repos_configured(
        self, cycle_mocks: SimpleNamespace, caplog: pytest.LogCaptureFixture
    ) -> None:
        with caplog.at_level(logging.DEBUG):
            result = _run([])

        assert result.no_repos_configured is True
        assert result.started == []
        cycle_mocks.process_eligible_issues.assert_not_called()
        errors = [r for r in caplog.records if r.levelno == logging.ERROR]
        assert any("No repositories configured" in r.getMessage() for r in errors)


class TestRunLaunchCycleRateLimit:
    """run_launch_cycle raises the rate limit and never logs the stop line."""

    def test_cache_build_limit_raises(
        self, cycle_mocks: SimpleNamespace, caplog: pytest.LogCaptureFixture
    ) -> None:
        cycle_mocks.build_cached_issues_by_repo.side_effect = GitHubRateLimitError(
            "limited"
        )

        with caplog.at_level(logging.DEBUG), pytest.raises(GitHubRateLimitError):
            _run()

        cycle_mocks.build_assessments.assert_called_once_with([], None)
        cycle_mocks.apply_assessments.assert_called_once()
        cycle_mocks.restart_closed_sessions.assert_not_called()
        cycle_mocks.process_eligible_issues.assert_not_called()
        assert not _stop_lines(caplog)

    def test_restart_limit_raises(
        self, cycle_mocks: SimpleNamespace, caplog: pytest.LogCaptureFixture
    ) -> None:
        cycle_mocks.restart_closed_sessions.side_effect = _rest_rate_limit()

        with caplog.at_level(logging.DEBUG), pytest.raises(GitHubRateLimitError):
            _run()

        cycle_mocks.apply_assessments.assert_called_once()
        cycle_mocks.process_eligible_issues.assert_not_called()
        assert not _stop_lines(caplog)

    def test_launch_limit_logs_started_then_raises(
        self, cycle_mocks: SimpleNamespace, caplog: pytest.LogCaptureFixture
    ) -> None:
        cycle_mocks.process_eligible_issues.side_effect = [
            [_session("owner/repo1", 9, "C:/w/c")],
            _rest_rate_limit(),
        ]

        with caplog.at_level(logging.DEBUG), pytest.raises(GitHubRateLimitError):
            _run()

        cycle_mocks.apply_assessments.assert_called_once()
        assert "Started 1 new session(s):" in caplog.text
        assert not _stop_lines(caplog)

    def test_assessment_limit_assesses_offline_then_raises(
        self, cycle_mocks: SimpleNamespace
    ) -> None:
        cycle_mocks.build_assessments.side_effect = [
            GitHubRateLimitError("limited"),
            {},
        ]

        with pytest.raises(GitHubRateLimitError):
            _run(cached_issues_by_repo=_supplied_cache())

        assert cycle_mocks.build_assessments.call_count == 2
        offline_call = cycle_mocks.build_assessments.call_args_list[1]
        assert offline_call.args == ([], None)
        cycle_mocks.cleanup_stale_sessions.assert_called_once()
        cycle_mocks.apply_assessments.assert_called_once()
        cycle_mocks.restart_closed_sessions.assert_not_called()
        cycle_mocks.process_eligible_issues.assert_not_called()

    def test_restart_limit_logs_restarted_then_raises(
        self, cycle_mocks: SimpleNamespace, caplog: pytest.LogCaptureFixture
    ) -> None:
        def restart_one_then_limit(**kwargs: object) -> None:
            results = kwargs["results"]
            assert isinstance(results, list)
            session = _session("owner/repo1", 7, "C:/w/b")
            results.append(RestartResult("C:/w/b", session=session))
            raise _rest_rate_limit()

        cycle_mocks.restart_closed_sessions.side_effect = restart_one_then_limit

        with caplog.at_level(logging.DEBUG), pytest.raises(GitHubRateLimitError):
            _run(cached_issues_by_repo=_supplied_cache())

        assert "Restarted: repo1 #7 (status-07:code-review) PID:4242" in caplog.text

    def test_wrapped_launch_limit_is_recognised(
        self, cycle_mocks: SimpleNamespace
    ) -> None:
        wrapped = ValueError("could not get user")
        wrapped.__cause__ = _rest_rate_limit()
        cycle_mocks.process_eligible_issues.side_effect = wrapped

        with pytest.raises(GitHubRateLimitError):
            _run(cached_issues_by_repo=_supplied_cache())

        cycle_mocks.process_eligible_issues.assert_called_once()


class TestRunLaunchCycleOtherErrors:
    """Errors that are not rate limits are re-raised unchanged."""

    def test_launch_error_reraised(self, cycle_mocks: SimpleNamespace) -> None:
        error = RuntimeError("boom")
        cycle_mocks.process_eligible_issues.side_effect = error

        with pytest.raises(RuntimeError) as exc_info:
            _run(cached_issues_by_repo=_supplied_cache())

        assert exc_info.value is error

    def test_assessment_error_reraised_before_cleanup(
        self, cycle_mocks: SimpleNamespace
    ) -> None:
        error = RuntimeError("boom")
        cycle_mocks.build_assessments.side_effect = error

        with pytest.raises(RuntimeError) as exc_info:
            _run(cached_issues_by_repo=_supplied_cache())

        assert exc_info.value is error
        cycle_mocks.cleanup_stale_sessions.assert_not_called()


class TestRunLaunchCycleCapacityLog:
    """The line logged when no session was started."""

    def test_at_capacity_names_the_counted_folders(
        self, cycle_mocks: SimpleNamespace, caplog: pytest.LogCaptureFixture
    ) -> None:
        cycle_mocks.build_assessments.return_value = {
            "/w/repo_111": _assessment(True),
            "/w/repo_222": _assessment(True),
        }

        with caplog.at_level(logging.DEBUG):
            _run(max_sessions=2, cached_issues_by_repo=_supplied_cache())

        assert "at capacity (2/2)" in caplog.text
        assert "active=['repo_111', 'repo_222']" in caplog.text

    def test_below_capacity(
        self, cycle_mocks: SimpleNamespace, caplog: pytest.LogCaptureFixture
    ) -> None:
        cycle_mocks.build_assessments.return_value = {}

        with caplog.at_level(logging.DEBUG):
            _run(max_sessions=3, cached_issues_by_repo=_supplied_cache())

        assert "No new sessions started (active: 0/3)" in caplog.text
        assert "at capacity" not in caplog.text


class TestCollectStatus:
    """collect_status gathers the status data."""

    def test_without_launch_preview_skips_branch_check_and_trust(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(
            f"{_MOD}.build_cached_issues_by_repo", MagicMock(return_value=({}, set()))
        )
        monkeypatch.setattr(f"{_MOD}.build_assessments", MagicMock(return_value={}))
        branch_check = MagicMock(return_value=([], set()))
        finder = MagicMock(return_value=set())
        monkeypatch.setattr(
            f"{_MOD}.build_eligible_issues_with_branch_check", branch_check
        )
        monkeypatch.setattr(f"{_MOD}.find_untrusted_launch_keys", finder)

        data = collect_status(
            ["repo1"], [], repo_filter=None, with_launch_preview=False
        )

        branch_check.assert_not_called()
        finder.assert_not_called()
        assert data.eligible_issues == []
        assert data.issues_without_branch == set()
        assert data.untrusted_keys == set()
