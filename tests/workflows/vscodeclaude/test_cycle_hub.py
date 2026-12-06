"""Tests for the hub keywords of run_launch_cycle."""

import logging
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest

from mcp_coder.mcp_workspace_github import GitHubRateLimitError, IssueData
from mcp_coder.workflows.vscodeclaude.cycle import run_launch_cycle
from mcp_coder.workflows.vscodeclaude.types import (
    LaunchCycleResult,
    VSCodeClaudeConfig,
    VSCodeClaudeSession,
)

_MOD = "mcp_coder.workflows.vscodeclaude.cycle"
_CONFIG: VSCodeClaudeConfig = {"workspace_base": "/tmp", "max_sessions": 5}
_MISSING_REPO2 = "No cached issues available for repo repo2"


def _assessment(active: bool) -> SimpleNamespace:
    return SimpleNamespace(verdict=SimpleNamespace(active=active))


def _session() -> VSCodeClaudeSession:
    return VSCodeClaudeSession(
        folder="C:/w/a",
        repo="owner/repo1",
        issue_number=1,
        status="status-07:code-review",
        vscode_pid=4242,
        vscode_pid_create_time=None,
        started_at="2026-01-01T00:00:00",
        is_intervention=False,
        last_active=None,
        last_active_rule=None,
    )


@pytest.fixture
def sessions() -> list[VSCodeClaudeSession]:
    """Sessions returned by the patched load_sessions."""
    return [_session()]


@pytest.fixture
def launch_mocks(
    monkeypatch: pytest.MonkeyPatch, sessions: list[VSCodeClaudeSession]
) -> SimpleNamespace:
    """Patch every collaborator of run_launch_cycle with a MagicMock."""
    mocks = SimpleNamespace(
        load_sessions=MagicMock(
            return_value={"sessions": sessions, "last_updated": ""}
        ),
        build_cached_issues_by_repo=MagicMock(
            return_value=(
                {"owner/repo1": {1: MagicMock()}, "owner/repo2": {2: MagicMock()}},
                set(),
            )
        ),
        build_assessments=MagicMock(return_value={"C:/w/a": _assessment(True)}),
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


def _supplied_cache() -> dict[str, dict[int, IssueData]]:
    issue: Any = MagicMock()
    return {"owner/repo1": {1: issue}}


def _run(
    cached_issues_by_repo: dict[str, dict[int, IssueData]] | None = None,
) -> LaunchCycleResult:
    if cached_issues_by_repo is None:
        return run_launch_cycle(
            ["repo1", "repo2"],
            _CONFIG,
            max_sessions=5,
            cleanup=False,
            repo_filter=None,
            skip_github_install=False,
        )
    return run_launch_cycle(
        ["repo1", "repo2"],
        _CONFIG,
        max_sessions=5,
        cleanup=False,
        repo_filter=None,
        skip_github_install=False,
        cached_issues_by_repo=cached_issues_by_repo,
    )


def _records(caplog: pytest.LogCaptureFixture, text: str) -> list[logging.LogRecord]:
    return [r for r in caplog.records if text in r.getMessage()]


class TestSuppliedCache:
    """A supplied cache replaces the cache build and the missing-issue fetch."""

    def test_no_cache_build_and_no_fetch(
        self, launch_mocks: SimpleNamespace, sessions: list[VSCodeClaudeSession]
    ) -> None:
        supplied = _supplied_cache()

        _run(supplied)

        launch_mocks.build_cached_issues_by_repo.assert_not_called()
        launch_mocks.build_assessments.assert_called_once_with(
            sessions, supplied, fetch_missing=False
        )
        passed = launch_mocks.build_assessments.call_args.args[1]
        assert passed is not supplied

    def test_caller_dict_unchanged_by_restart(
        self, launch_mocks: SimpleNamespace
    ) -> None:
        supplied = _supplied_cache()
        snapshot = dict(supplied)
        received: list[object] = []

        def restart(**kwargs: Any) -> None:
            received.append(kwargs["cached_issues_by_repo"])
            kwargs["cached_issues_by_repo"]["x/y"] = {}

        launch_mocks.restart_closed_sessions.side_effect = restart

        _run(supplied)

        assert supplied == snapshot
        assert received and received[0] is not supplied

    def test_rate_limit_falls_back_offline_without_fetch(
        self, launch_mocks: SimpleNamespace, sessions: list[VSCodeClaudeSession]
    ) -> None:
        launch_mocks.build_assessments.side_effect = [
            GitHubRateLimitError("limited"),
            {},
        ]

        with pytest.raises(GitHubRateLimitError):
            _run(_supplied_cache())

        assert launch_mocks.build_assessments.call_count == 2
        second = launch_mocks.build_assessments.call_args_list[1]
        assert second.args == (sessions, None)
        assert second.kwargs == {"fetch_missing": False}
        launch_mocks.process_eligible_issues.assert_not_called()

    def test_empty_cache_skips_launch(
        self, launch_mocks: SimpleNamespace, caplog: pytest.LogCaptureFixture
    ) -> None:
        with caplog.at_level(logging.DEBUG):
            result = _run({})

        launch_mocks.process_eligible_issues.assert_not_called()
        assert not [r for r in caplog.records if r.levelno >= logging.ERROR]
        skip = _records(caplog, "No cached issues supplied")
        assert skip and all(r.levelno == logging.DEBUG for r in skip)
        assert result.started == []
        assert result.no_repos_configured is False

    def test_missing_repo_logs_at_debug(
        self, launch_mocks: SimpleNamespace, caplog: pytest.LogCaptureFixture
    ) -> None:
        with caplog.at_level(logging.DEBUG):
            _run(_supplied_cache())

        missing = _records(caplog, _MISSING_REPO2)
        assert missing and all(r.levelno == logging.DEBUG for r in missing)
        assert launch_mocks.process_eligible_issues.call_count == 1


class TestCliPath:
    """Without a supplied cache the cycle behaves as on the CLI."""

    def test_build_assessments_called_without_keywords(
        self, launch_mocks: SimpleNamespace, sessions: list[VSCodeClaudeSession]
    ) -> None:
        cache = launch_mocks.build_cached_issues_by_repo.return_value[0]

        _run()

        launch_mocks.build_cached_issues_by_repo.assert_called_once()
        call = launch_mocks.build_assessments.call_args
        assert call.args == (sessions, cache)
        assert call.kwargs == {}

    def test_missing_repo_logs_at_error(
        self, launch_mocks: SimpleNamespace, caplog: pytest.LogCaptureFixture
    ) -> None:
        launch_mocks.build_cached_issues_by_repo.return_value = (
            _supplied_cache(),
            set(),
        )

        with caplog.at_level(logging.DEBUG):
            _run()

        missing = _records(caplog, _MISSING_REPO2)
        assert missing and all(r.levelno == logging.ERROR for r in missing)
