"""Tests for the cache, enabled repos, skips and log level of run_launch_cycle."""

import logging
from dataclasses import replace
from types import SimpleNamespace
from typing import Any
from unittest.mock import ANY, MagicMock

import pytest

from mcp_coder.mcp_workspace_github import GitHubRateLimitError, IssueData
from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflows.vscodeclaude.assessment import WindowAsker
from mcp_coder.workflows.vscodeclaude.cycle import run_launch_cycle
from mcp_coder.workflows.vscodeclaude.session_restart import RestartResult
from mcp_coder.workflows.vscodeclaude.types import (
    LaunchCycleResult,
    LaunchOutcome,
    SessionAction,
    VSCodeClaudeConfig,
    VSCodeClaudeSession,
)

from .conftest import make_assessment

_MOD = "mcp_coder.workflows.vscodeclaude.cycle"
_CONFIG: VSCodeClaudeConfig = {"workspace_base": "/tmp", "max_sessions": 5}
_MISSING_REPO2 = "No cached issues available for repo repo2"


def _assessment(active: bool) -> SimpleNamespace:
    return SimpleNamespace(
        verdict=SimpleNamespace(active=active),
        signals=SimpleNamespace(within_grace=False),
        decision=SimpleNamespace(action=SessionAction.SKIP, reason=""),
    )


def _session(
    folder: str = "C:/w/a", repo: str = "owner/repo1", issue_number: int = 1
) -> VSCodeClaudeSession:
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
    """Cache with issues for repo1 only."""
    issue: Any = MagicMock()
    return {"owner/repo1": {1: issue}}


def _full_cache() -> dict[str, dict[int, IssueData]]:
    """Cache with issues for repo1 and repo2."""
    issue: Any = MagicMock()
    return {"owner/repo1": {1: issue}, "owner/repo2": {2: issue}}


def _run(
    cache: dict[str, dict[int, IssueData]] | None = None,
    *,
    repo_names: list[str] | None = None,
    enabled_repos: list[str] | None = None,
    max_sessions: int = 5,
    log_level: int = logging.DEBUG,
    outcomes: list[LaunchOutcome] | None = None,
    skip_issues: frozenset[tuple[str, int]] = frozenset(),
    restart_skip_reasons: dict[str, str] | None = None,
) -> LaunchCycleResult:
    """Run the cycle; every repo is enabled and fully cached unless stated."""
    names = ["repo1", "repo2"] if repo_names is None else repo_names
    return run_launch_cycle(
        names,
        {"workspace_base": _CONFIG["workspace_base"], "max_sessions": max_sessions},
        cached_issues_by_repo=_full_cache() if cache is None else cache,
        enabled_repos=names if enabled_repos is None else enabled_repos,
        log_level=log_level,
        outcomes=[] if outcomes is None else outcomes,
        skip_issues=skip_issues,
        restart_skip_reasons=restart_skip_reasons,
    )


def _records(caplog: pytest.LogCaptureFixture, text: str) -> list[logging.LogRecord]:
    return [r for r in caplog.records if text in r.getMessage()]


class TestSuppliedCache:
    """The cycle works from the caller's cache and never fetches issues."""

    def test_no_fetch(
        self, launch_mocks: SimpleNamespace, sessions: list[VSCodeClaudeSession]
    ) -> None:
        supplied = _supplied_cache()

        _run(supplied)

        launch_mocks.build_assessments.assert_called_once_with(
            sessions, supplied, decision_log_level=logging.DEBUG, window_asker=ANY
        )
        passed = launch_mocks.build_assessments.call_args.args[1]
        assert passed is supplied

    def test_caller_dict_unchanged_by_restart(
        self, launch_mocks: SimpleNamespace
    ) -> None:
        supplied = _supplied_cache()
        snapshot = dict(supplied)
        received: list[object] = []

        def restart(**kwargs: Any) -> None:
            received.append(kwargs["cached_issues_by_repo"])

        launch_mocks.restart_closed_sessions.side_effect = restart

        _run(supplied)

        assert received and received[0] is supplied
        assert supplied == snapshot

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
        assert second.kwargs == {"decision_log_level": logging.DEBUG}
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

    def test_missing_repo_logs_at_debug(
        self, launch_mocks: SimpleNamespace, caplog: pytest.LogCaptureFixture
    ) -> None:
        with caplog.at_level(logging.DEBUG):
            _run(_supplied_cache())

        missing = _records(caplog, _MISSING_REPO2)
        assert missing and all(r.levelno == logging.DEBUG for r in missing)
        assert launch_mocks.process_eligible_issues.call_count == 1


_FOLDERS = {
    "C:/w/r1": "owner/repo1",
    "C:/w/r2": "owner/repo2",
    "C:/w/gone": "owner/gone",
}


def _repo_config(name: str) -> dict[str, str]:
    if name == "bad":
        return {"repo_url": "nonsense"}
    return {"repo_url": f"https://github.com/owner/{name}"}


class TestEnabledRepos:
    """Disabled repos are assessed and counted but not cleaned, restarted or launched."""

    @pytest.fixture
    def sessions(self) -> list[VSCodeClaudeSession]:
        """One session per repo: enabled, disabled and no longer configured."""
        return [
            _session(folder, repo, number)
            for number, (folder, repo) in enumerate(_FOLDERS.items(), start=1)
        ]

    @pytest.fixture
    def hub_mocks(self, launch_mocks: SimpleNamespace) -> SimpleNamespace:
        """Launch mocks with one inactive assessment per session."""
        launch_mocks.load_repo_config.side_effect = _repo_config
        launch_mocks.build_assessments.return_value = {
            folder: _assessment(False) for folder in _FOLDERS
        }
        return launch_mocks

    def test_disabled_repo_excluded_from_cleanup_restart_and_launch(
        self, hub_mocks: SimpleNamespace
    ) -> None:
        full_map = hub_mocks.build_assessments.return_value

        _run(enabled_repos=["repo1"])

        launched = [
            c.kwargs["repo_name"] for c in hub_mocks.process_eligible_issues.mock_calls
        ]
        assert launched == ["repo1"]
        cleanup_call = hub_mocks.cleanup_stale_sessions.call_args
        assert cleanup_call.kwargs["exclude_repos"] == frozenset({"owner/repo2"})
        assert cleanup_call.kwargs["assessments"] == full_map
        assert "C:/w/r2" in cleanup_call.kwargs["assessments"]
        restart_map = hub_mocks.restart_closed_sessions.call_args.kwargs["assessments"]
        assert set(restart_map) == {"C:/w/r1", "C:/w/gone"}
        assert hub_mocks.apply_assessments.call_args.args[0] == full_map

    def test_disabled_repo_sessions_count_against_capacity(
        self,
        hub_mocks: SimpleNamespace,
        sessions: list[VSCodeClaudeSession],
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        sessions[:] = [_session("C:/w/r2", "owner/repo2", 2)]
        hub_mocks.build_assessments.return_value = {"C:/w/r2": _assessment(True)}

        with caplog.at_level(logging.DEBUG):
            result = _run(enabled_repos=["repo1"], max_sessions=1)

        assert result.current_count == 1
        assert _records(caplog, "at capacity (1/1)")

    def test_unconfigured_repo_not_excluded(self, hub_mocks: SimpleNamespace) -> None:
        _run(enabled_repos=["repo1"])

        exclude = hub_mocks.cleanup_stale_sessions.call_args.kwargs["exclude_repos"]
        assert "owner/gone" not in exclude
        restart_map = hub_mocks.restart_closed_sessions.call_args.kwargs["assessments"]
        assert "C:/w/gone" in restart_map

    def test_unparseable_repo_url_not_launched(
        self, hub_mocks: SimpleNamespace
    ) -> None:
        _run(enabled_repos=["bad"], repo_names=["repo1", "bad"])

        hub_mocks.process_eligible_issues.assert_not_called()
        exclude = hub_mocks.cleanup_stale_sessions.call_args.kwargs["exclude_repos"]
        assert exclude == frozenset({"owner/repo1"})

    def test_every_repo_enabled_excludes_nothing(
        self, hub_mocks: SimpleNamespace
    ) -> None:
        _run()

        cleanup_kwargs = hub_mocks.cleanup_stale_sessions.call_args.kwargs
        assert cleanup_kwargs["exclude_repos"] == frozenset()
        restart_map = hub_mocks.restart_closed_sessions.call_args.kwargs["assessments"]
        assert restart_map is hub_mocks.build_assessments.return_value
        assert hub_mocks.process_eligible_issues.call_count == 2


class TestSkipIssues:
    """Issues in ``skip_issues`` are neither restarted nor launched; cleanup is unaffected."""

    @pytest.fixture
    def sessions(self) -> list[VSCodeClaudeSession]:
        """Two sessions of repo1; the first one's repo spelled in another case."""
        return [
            _session("C:/w/a", "Owner/Repo1", 1),
            _session("C:/w/b", "owner/repo1", 2),
        ]

    @pytest.fixture
    def skip_mocks(self, launch_mocks: SimpleNamespace) -> SimpleNamespace:
        """Launch mocks with one inactive assessment per session."""
        launch_mocks.build_assessments.return_value = {
            "C:/w/a": _assessment(False),
            "C:/w/b": _assessment(False),
        }
        return launch_mocks

    def test_skipped_issues_not_restarted_or_launched(
        self, skip_mocks: SimpleNamespace
    ) -> None:
        issues: dict[int, Any] = {n: MagicMock(name=f"issue{n}") for n in (1, 2, 3)}
        supplied: dict[str, dict[int, IssueData]] = {"owner/repo1": issues}

        _run(
            supplied,
            repo_names=["repo1"],
            skip_issues=frozenset({("owner/repo1", 1), ("owner/repo1", 3)}),
        )

        full_map = skip_mocks.build_assessments.return_value
        cleanup_kwargs = skip_mocks.cleanup_stale_sessions.call_args.kwargs
        assert cleanup_kwargs["assessments"] == full_map
        restart_kwargs = skip_mocks.restart_closed_sessions.call_args.kwargs
        assert set(restart_kwargs["assessments"]) == {"C:/w/b"}
        assert set(restart_kwargs["cached_issues_by_repo"]["owner/repo1"]) == {1, 2, 3}
        assert skip_mocks.build_assessments.call_args.args[1] == supplied
        launch_kwargs = skip_mocks.process_eligible_issues.call_args.kwargs
        assert launch_kwargs["all_cached_issues"] == [issues[2]]
        assert skip_mocks.apply_assessments.call_args.args[0] == full_map
        assert set(supplied["owner/repo1"]) == {1, 2, 3}

    def test_restart_skip_reasons_sink_gets_skipped_results(
        self, skip_mocks: SimpleNamespace
    ) -> None:
        def restart(**kwargs: Any) -> None:
            kwargs["results"].append(
                RestartResult("C:/w/b", skip_reason="branch check: Dirty")
            )

        skip_mocks.restart_closed_sessions.side_effect = restart
        # No assessments: the HOLD pass records nothing, so any ``skipped``
        # outcome could only come from the restart results.
        skip_mocks.build_assessments.return_value = {}
        sink: dict[str, str] = {}
        outcomes: list[LaunchOutcome] = []

        _run(
            {"owner/repo1": {}},
            repo_names=["repo1"],
            outcomes=outcomes,
            restart_skip_reasons=sink,
        )

        assert sink == {"C:/w/b": "branch check: Dirty"}
        assert not any(o.kind == "skipped" for o in outcomes)

    def test_default_skips_nothing(self, skip_mocks: SimpleNamespace) -> None:
        issues: dict[int, Any] = {n: MagicMock(name=f"issue{n}") for n in (1, 2)}

        _run({"owner/repo1": issues})

        restart_map = skip_mocks.restart_closed_sessions.call_args.kwargs["assessments"]
        assert restart_map is skip_mocks.build_assessments.return_value
        launch_kwargs = skip_mocks.process_eligible_issues.call_args.kwargs
        assert launch_kwargs["all_cached_issues"] == [issues[1], issues[2]]


class TestWindowAsker:
    """The cycle asks VS Code only for sessions it may act on."""

    def test_may_act_excludes_disabled_repos_and_skipped_restarts(
        self, launch_mocks: SimpleNamespace
    ) -> None:
        _run(
            enabled_repos=["repo1"],
            skip_issues=frozenset({("owner/repo1", 1)}),
        )

        asker = launch_mocks.build_assessments.call_args.kwargs["window_asker"]
        assert isinstance(asker, WindowAsker)

        def wants(session: VSCodeClaudeSession, action: SessionAction) -> bool:
            assessment = make_assessment(session["folder"], action=action)
            assessment = replace(
                assessment,
                signals=replace(assessment.signals, window_check="possibly_open"),
            )
            return asker.wants(session, assessment)

        restart, delete = SessionAction.RESTART, SessionAction.DELETE
        assert not wants(_session("C:/w/b", "owner/repo2", 2), delete)
        assert not wants(_session("C:/w/b", "owner/repo2", 2), restart)
        assert not wants(_session("C:/w/a", "Owner/Repo1", 1), restart)
        assert wants(_session("C:/w/a", "owner/repo1", 1), delete)
        assert wants(_session("C:/w/c", "owner/repo1", 3), restart)


@pytest.mark.parametrize("log_level", [logging.DEBUG, OUTPUT])
class TestLogLevel:
    """log_level sets one level for the decision and summary lines."""

    def test_restarted_and_started_lines(
        self,
        launch_mocks: SimpleNamespace,
        caplog: pytest.LogCaptureFixture,
        log_level: int,
    ) -> None:
        def restart(**kwargs: Any) -> None:
            kwargs["results"].append(
                RestartResult("C:/w/b", session=_session("C:/w/b", "owner/repo1", 3))
            )

        launch_mocks.restart_closed_sessions.side_effect = restart
        launch_mocks.process_eligible_issues.return_value = [
            _session("C:/w/c", "owner/repo1", 4)
        ]

        with caplog.at_level(logging.DEBUG):
            _run(repo_names=["repo1"], log_level=log_level)

        for text in ("Restarted:", "Started 1 new session(s):", "repo1 - #4"):
            records = _records(caplog, text)
            assert records and all(r.levelno == log_level for r in records), text

    def test_at_capacity_line(
        self,
        launch_mocks: SimpleNamespace,
        caplog: pytest.LogCaptureFixture,
        log_level: int,
    ) -> None:
        with caplog.at_level(logging.DEBUG):
            _run(repo_names=["repo1"], max_sessions=1, log_level=log_level)

        records = _records(caplog, "at capacity")
        assert records and all(r.levelno == log_level for r in records)

    def test_no_new_sessions_line(
        self,
        launch_mocks: SimpleNamespace,
        caplog: pytest.LogCaptureFixture,
        log_level: int,
    ) -> None:
        with caplog.at_level(logging.DEBUG):
            _run(repo_names=["repo1"], log_level=log_level)

        records = _records(caplog, "No new sessions started (active")
        assert records and all(r.levelno == log_level for r in records)

    def test_started_line_on_launch_rate_limit(
        self,
        launch_mocks: SimpleNamespace,
        caplog: pytest.LogCaptureFixture,
        log_level: int,
    ) -> None:
        launch_mocks.process_eligible_issues.side_effect = [
            [_session("C:/w/c", "owner/repo1", 4)],
            GitHubRateLimitError("limited"),
        ]

        with caplog.at_level(logging.DEBUG), pytest.raises(GitHubRateLimitError):
            _run(log_level=log_level)

        records = _records(caplog, "Started 1 new session(s):")
        assert records and all(r.levelno == log_level for r in records)

    def test_level_passed_to_collaborators(
        self,
        launch_mocks: SimpleNamespace,
        sessions: list[VSCodeClaudeSession],
        log_level: int,
    ) -> None:
        cache = _full_cache()

        _run(cache, repo_names=["repo1"], log_level=log_level)

        launch_mocks.build_assessments.assert_called_once_with(
            sessions, cache, decision_log_level=log_level, window_asker=ANY
        )
        cleanup_kwargs = launch_mocks.cleanup_stale_sessions.call_args.kwargs
        assert cleanup_kwargs["log_level"] == log_level
        launch_kwargs = launch_mocks.process_eligible_issues.call_args.kwargs
        assert launch_kwargs["log_level"] == log_level
