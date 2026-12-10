"""Tests for the vscodeclaude launch cycle, status collection and cache builder."""

import logging
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from mcp_coder.mcp_workspace_github import GithubException, GitHubRateLimitError
from mcp_coder.workflows.vscodeclaude.cycle import (
    build_cached_issues_by_repo,
    collect_status,
    run_launch_cycle,
)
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


def _run(repo_names: list[str] | None = None) -> LaunchCycleResult:
    return run_launch_cycle(
        ["repo1", "repo2"] if repo_names is None else repo_names,
        _CONFIG,
        max_sessions=5,
        cleanup=False,
        repo_filter=None,
        skip_github_install=False,
    )


def _stop_lines(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if _STOP_LINE in r.getMessage()]


class TestRunLaunchCycleResult:
    """run_launch_cycle returns the cycle's data."""

    def test_result_fields(self, cycle_mocks: SimpleNamespace) -> None:
        restarted_session = _session("owner/repo1", 7, "C:/w/b")
        started_session = _session("owner/repo1", 9, "C:/w/c")

        def restart_one(**kwargs: object) -> None:
            restarted = kwargs["restarted"]
            assert isinstance(restarted, list)
            restarted.append(restarted_session)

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


class TestBuildCachedIssuesRateLimit:
    """build_cached_issues_by_repo stops on the first rate limit."""

    def test_limit_propagates_and_skips_next_repo(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(
            f"{_MOD}.load_repo_config",
            lambda name: {"repo_url": f"https://github.com/owner/{name}"},
        )
        monkeypatch.setattr(f"{_MOD}.IssueManager", MagicMock())
        get_all = MagicMock(side_effect=_rest_rate_limit())
        monkeypatch.setattr(f"{_MOD}.get_all_cached_issues", get_all)

        with pytest.raises(GitHubRateLimitError):
            build_cached_issues_by_repo(["repo1", "repo2"])

        assert get_all.call_count == 1

    def test_other_error_is_swallowed_per_repo(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(
            f"{_MOD}.load_repo_config",
            lambda name: {"repo_url": f"https://github.com/owner/{name}"},
        )
        monkeypatch.setattr(f"{_MOD}.IssueManager", MagicMock())
        get_all = MagicMock(side_effect=RuntimeError("boom"))
        monkeypatch.setattr(f"{_MOD}.get_all_cached_issues", get_all)

        cached, failed = build_cached_issues_by_repo(["repo1", "repo2"])

        assert cached == {}
        assert failed == {"owner/repo1", "owner/repo2"}
        assert get_all.call_count == 2


class TestBuildCachedIssuesForceRefresh:
    """build_cached_issues_by_repo passes force_refresh to the cache."""

    @pytest.fixture
    def get_all(self, monkeypatch: pytest.MonkeyPatch) -> MagicMock:
        monkeypatch.setattr(
            f"{_MOD}.load_repo_config",
            lambda name: {"repo_url": f"https://github.com/owner/{name}"},
        )
        monkeypatch.setattr(f"{_MOD}.IssueManager", MagicMock())
        mock = MagicMock(return_value=[])
        monkeypatch.setattr(f"{_MOD}.get_all_cached_issues", mock)
        return mock

    def test_force_refresh_true_is_passed(self, get_all: MagicMock) -> None:
        build_cached_issues_by_repo(["repo1"], force_refresh=True)

        get_all.assert_called_once()
        assert get_all.call_args.kwargs["force_refresh"] is True

    def test_default_is_false(self, get_all: MagicMock) -> None:
        build_cached_issues_by_repo(["repo1"])

        get_all.assert_called_once()
        assert get_all.call_args.kwargs["force_refresh"] is False


class TestBuildCachedIssuesExtraIssues:
    """build_cached_issues_by_repo passes extra_issues as additional_issues."""

    @pytest.fixture
    def get_all(self, monkeypatch: pytest.MonkeyPatch) -> MagicMock:
        monkeypatch.setattr(
            f"{_MOD}.load_repo_config",
            lambda name: {"repo_url": f"https://github.com/owner/{name}"},
        )
        monkeypatch.setattr(f"{_MOD}.IssueManager", MagicMock())
        mock = MagicMock(return_value=[])
        monkeypatch.setattr(f"{_MOD}.get_all_cached_issues", mock)
        return mock

    def test_extras_without_sessions(self, get_all: MagicMock) -> None:
        build_cached_issues_by_repo(["repo1"], extra_issues={"owner/repo1": [5, 6]})

        assert get_all.call_args.kwargs["additional_issues"] == [5, 6]

    def test_sessions_first_then_extras_without_duplicates(
        self, get_all: MagicMock
    ) -> None:
        sessions = [
            _session("owner/repo1", 3, "/tmp/a"),
            _session("owner/repo1", 5, "/tmp/b"),
        ]

        build_cached_issues_by_repo(
            ["repo1"], sessions, extra_issues={"owner/repo1": [5, 6, 3]}
        )

        assert get_all.call_args.kwargs["additional_issues"] == [3, 5, 6]

    def test_extra_for_another_repo_is_not_passed(self, get_all: MagicMock) -> None:
        build_cached_issues_by_repo(["repo1"], extra_issues={"owner/repo2": [5]})

        assert get_all.call_args.kwargs["additional_issues"] is None

    def test_no_extras_no_sessions_is_none(self, get_all: MagicMock) -> None:
        build_cached_issues_by_repo(["repo1"])

        assert get_all.call_args.kwargs["additional_issues"] is None
