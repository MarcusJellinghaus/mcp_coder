"""Tests for the outcomes sink of run_launch_cycle."""

from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import DEFAULT, MagicMock

import pytest

from mcp_coder.mcp_workspace_github import GithubException, GitHubRateLimitError
from mcp_coder.workflows.vscodeclaude import cleanup as cleanup_module
from mcp_coder.workflows.vscodeclaude.cycle import run_launch_cycle
from mcp_coder.workflows.vscodeclaude.session_restart import RestartResult
from mcp_coder.workflows.vscodeclaude.types import (
    LaunchCycleResult,
    LaunchOutcome,
    SessionAction,
    VSCodeClaudeConfig,
    VSCodeClaudeSession,
    record_outcome,
)
from tests.workflows.vscodeclaude.conftest import make_assessment

_MOD = "mcp_coder.workflows.vscodeclaude.cycle"
_CLEANUP = "mcp_coder.workflows.vscodeclaude.cleanup"
_CONFIG: VSCodeClaudeConfig = {"workspace_base": "/tmp", "max_sessions": 5}
_HOLD_REASON = "blocked by open dependency #9"


def _rest_rate_limit() -> GithubException:
    return GithubException(
        403,
        {"message": "API rate limit exceeded"},
        headers={"x-ratelimit-remaining": "0", "x-ratelimit-reset": "1900000000"},
    )


def _assessment(action: SessionAction, reason: str = "") -> SimpleNamespace:
    return SimpleNamespace(
        verdict=SimpleNamespace(active=False),
        signals=SimpleNamespace(within_grace=False),
        decision=SimpleNamespace(action=action, reason=reason),
    )


def _session(folder: str, repo: str, issue_number: int) -> VSCodeClaudeSession:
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
    """One HOLD session per repo, plus a RESTART session of repo1."""
    return [
        _session("C:/w/r1", "owner/repo1", 1),
        _session("C:/w/r2", "owner/repo2", 2),
        _session("C:/w/r1b", "owner/repo1", 3),
    ]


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
        build_assessments=MagicMock(
            return_value={
                "C:/w/r1": _assessment(SessionAction.HOLD, _HOLD_REASON),
                "C:/w/r2": _assessment(SessionAction.HOLD, _HOLD_REASON),
                "C:/w/r1b": _assessment(SessionAction.RESTART, "closed"),
            }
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
    outcomes: list[LaunchOutcome] | None,
    enabled_repos: list[str] | None = None,
    restart_skip_reasons: dict[str, str] | None = None,
) -> LaunchCycleResult:
    kwargs: dict[str, Any] = {}
    if outcomes is not None:
        kwargs["outcomes"] = outcomes
    if enabled_repos is not None:
        kwargs["enabled_repos"] = enabled_repos
    if restart_skip_reasons is not None:
        kwargs["restart_skip_reasons"] = restart_skip_reasons
    return run_launch_cycle(
        ["repo1", "repo2"],
        _CONFIG,
        max_sessions=5,
        cleanup=True,
        repo_filter=None,
        skip_github_install=False,
        **kwargs,
    )


class TestHoldOutcomes:
    """The cycle records one ``skipped`` outcome per HOLD session."""

    def test_hold_of_enabled_repo_recorded(self, launch_mocks: SimpleNamespace) -> None:
        outcomes: list[LaunchOutcome] = []

        _run(outcomes, enabled_repos=["repo1"])

        held = [(o.repo, o.issue, o.kind, o.reason) for o in outcomes]
        assert held == [("owner/repo1", 1, "skipped", _HOLD_REASON)]

    def test_hold_of_every_repo_without_enabled_repos(
        self, launch_mocks: SimpleNamespace
    ) -> None:
        outcomes: list[LaunchOutcome] = []

        _run(outcomes)

        assert [(o.repo, o.issue) for o in outcomes] == [
            ("owner/repo1", 1),
            ("owner/repo2", 2),
        ]

    def test_session_without_assessment_ignored(
        self, launch_mocks: SimpleNamespace
    ) -> None:
        launch_mocks.build_assessments.return_value = {}
        outcomes: list[LaunchOutcome] = []

        _run(outcomes)

        assert not outcomes


class TestPassThrough:
    """The caller's list reaches cleanup and process_eligible_issues.

    Restart gets no outcomes: the cycle records them from restart's results.
    """

    def test_same_list_passed_to_emitters(self, launch_mocks: SimpleNamespace) -> None:
        outcomes: list[LaunchOutcome] = []

        _run(outcomes)

        cleanup_kwargs = launch_mocks.cleanup_stale_sessions.call_args.kwargs
        assert cleanup_kwargs["outcomes"] is outcomes
        restart_kwargs = launch_mocks.restart_closed_sessions.call_args.kwargs
        assert "outcomes" not in restart_kwargs
        assert launch_mocks.process_eligible_issues.call_count == 2
        for call in launch_mocks.process_eligible_issues.call_args_list:
            assert call.kwargs["outcomes"] is outcomes

    def test_none_keeps_cli_call_shapes(self, launch_mocks: SimpleNamespace) -> None:
        _run(None)

        cleanup_kwargs = launch_mocks.cleanup_stale_sessions.call_args.kwargs
        assert "outcomes" not in cleanup_kwargs
        # Always collected: the audit rule counts retry deletes as acting.
        assert cleanup_kwargs["deleted_by_retry"] == set()
        assert "outcomes" not in launch_mocks.restart_closed_sessions.call_args.kwargs
        for call in launch_mocks.process_eligible_issues.call_args_list:
            assert "outcomes" not in call.kwargs


def _retry_deletes(folder: str, repo: str, issue: int) -> Any:
    """Fake cleanup: the queued-delete retry deletes ``folder``."""

    def cleanup(**kwargs: Any) -> dict[str, list[str]]:
        record_outcome(
            kwargs["outcomes"], repo, issue, "deleted", "queued delete retried"
        )
        kwargs["deleted_by_retry"].add(folder)
        return {"deleted": [], "skipped": []}

    return cleanup


def _restart_appends_restarted(**kwargs: Any) -> list[RestartResult]:
    """Fake restart: one restarted result per RESTART folder it is given."""
    for folder, assessment in kwargs["assessments"].items():
        if assessment.decision.action == SessionAction.RESTART:
            kwargs["results"].append(
                RestartResult(folder, session=_session(folder, "owner/repo1", 3))
            )
    return []


class TestRetryDedupe:
    """A folder deleted by the queued-delete retry gets one ``deleted`` outcome."""

    def test_retried_hold_folder_records_only_deleted(
        self, launch_mocks: SimpleNamespace
    ) -> None:
        launch_mocks.cleanup_stale_sessions.side_effect = _retry_deletes(
            "C:/w/r1", "owner/repo1", 1
        )
        outcomes: list[LaunchOutcome] = []

        _run(outcomes)

        for_folder = [(o.kind, o.reason) for o in outcomes if o.issue == 1]
        assert for_folder == [("deleted", "queued delete retried")]

    def test_retried_restart_folder_records_only_deleted(
        self, launch_mocks: SimpleNamespace
    ) -> None:
        launch_mocks.cleanup_stale_sessions.side_effect = _retry_deletes(
            "C:/w/r1b", "owner/repo1", 3
        )
        launch_mocks.restart_closed_sessions.side_effect = _restart_appends_restarted
        outcomes: list[LaunchOutcome] = []

        _run(outcomes)

        for_folder = [(o.kind, o.reason) for o in outcomes if o.issue == 3]
        assert for_folder == [("deleted", "queued delete retried")]
        restart_map = launch_mocks.restart_closed_sessions.call_args.kwargs[
            "assessments"
        ]
        assert "C:/w/r1b" not in restart_map

    def test_restart_folder_not_retried_still_restarts(
        self, launch_mocks: SimpleNamespace
    ) -> None:
        launch_mocks.restart_closed_sessions.side_effect = _restart_appends_restarted
        outcomes: list[LaunchOutcome] = []

        result = _run(outcomes)

        assert [o.kind for o in outcomes if o.issue == 3] == ["restarted"]
        assert [s["folder"] for s in result.restarted] == ["C:/w/r1b"]


class TestRateLimit:
    """Outcomes recorded before a rate limit survive the raise."""

    def test_outcome_kept_after_launch_rate_limit(
        self, launch_mocks: SimpleNamespace
    ) -> None:
        def launch(**kwargs: Any) -> list[VSCodeClaudeSession]:
            record_outcome(kwargs["outcomes"], "owner/repo1", 7, "started", "s")
            raise _rest_rate_limit()

        launch_mocks.process_eligible_issues.side_effect = launch
        outcomes: list[LaunchOutcome] = []

        with pytest.raises(GitHubRateLimitError):
            _run(outcomes)

        assert ("owner/repo1", 7, "started") in [
            (o.repo, o.issue, o.kind) for o in outcomes
        ]

    @pytest.mark.parametrize("cleanup", [True, False])
    def test_orphan_removed_after_cache_rate_limit(
        self,
        launch_mocks: SimpleNamespace,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
        cleanup: bool,
    ) -> None:
        """Cleanup is disk-only: an orphan goes even when the cache build is limited."""
        folder = str(tmp_path / "gone")
        store: dict[str, Any] = {
            "sessions": [_session(folder, "owner/repo1", 5)],
            "last_updated": "",
        }

        def remove_session(path: str) -> bool:
            store["sessions"] = [s for s in store["sessions"] if s["folder"] != path]
            return True

        launch_mocks.load_sessions.return_value = store
        launch_mocks.build_cached_issues_by_repo.side_effect = GitHubRateLimitError(
            "limited"
        )
        launch_mocks.build_assessments.return_value = {
            folder: make_assessment(folder, action=SessionAction.REMOVE_MISSING)
        }
        monkeypatch.setattr(f"{_CLEANUP}.load_sessions", lambda: store)
        monkeypatch.setattr(f"{_CLEANUP}.remove_session", remove_session)
        monkeypatch.setattr(
            f"{_MOD}.cleanup_stale_sessions", cleanup_module.cleanup_stale_sessions
        )
        outcomes: list[LaunchOutcome] = []

        with pytest.raises(GitHubRateLimitError):
            run_launch_cycle(
                ["repo1"],
                {"workspace_base": str(tmp_path), "max_sessions": 5},
                max_sessions=5,
                cleanup=cleanup,
                repo_filter=None,
                skip_github_install=False,
                outcomes=outcomes,
            )

        # Only the offline assessment ran: no cache, so no GitHub calls.
        assert launch_mocks.build_assessments.call_args.args[1] is None
        assert store["sessions"] == []
        assert [(o.repo, o.issue, o.kind) for o in outcomes] == [
            ("owner/repo1", 5, "removed_missing")
        ]
        launch_mocks.restart_closed_sessions.assert_not_called()

    @staticmethod
    def _restart_then_raise(error: Exception) -> Any:
        """Fake restart: one restarted and one skipped result, then ``error``."""

        def restart(**kwargs: Any) -> list[RestartResult]:
            kwargs["results"].append(
                RestartResult(
                    "C:/w/r1b", session=_session("C:/w/r1b", "owner/repo1", 3)
                )
            )
            kwargs["results"].append(
                RestartResult("C:/w/r9", skip_reason="branch check: Dirty")
            )
            raise error

        return restart

    def test_restart_results_kept_after_restart_rate_limit(
        self, launch_mocks: SimpleNamespace
    ) -> None:
        launch_mocks.restart_closed_sessions.side_effect = self._restart_then_raise(
            GitHubRateLimitError("limited")
        )
        outcomes: list[LaunchOutcome] = []
        skips: dict[str, str] = {}

        with pytest.raises(GitHubRateLimitError):
            _run(outcomes, restart_skip_reasons=skips)

        assert [(o.issue, o.kind) for o in outcomes if o.kind == "restarted"] == [
            (3, "restarted")
        ]
        assert skips == {"C:/w/r9": "branch check: Dirty"}
        launch_mocks.process_eligible_issues.assert_not_called()

    def test_restart_results_kept_before_other_error_reraised(
        self, launch_mocks: SimpleNamespace
    ) -> None:
        launch_mocks.restart_closed_sessions.side_effect = self._restart_then_raise(
            RuntimeError("boom")
        )
        outcomes: list[LaunchOutcome] = []
        skips: dict[str, str] = {}

        with pytest.raises(RuntimeError, match="boom"):
            _run(outcomes, restart_skip_reasons=skips)

        assert [(o.issue, o.kind) for o in outcomes if o.kind == "restarted"] == [
            (3, "restarted")
        ]
        assert skips == {"C:/w/r9": "branch check: Dirty"}


class TestRestartResultsRead:
    """The cycle reads its own ``results`` list, not restart's return value."""

    def test_return_value_ignored(self, launch_mocks: SimpleNamespace) -> None:
        def restart(**kwargs: Any) -> Any:
            kwargs["results"].append(
                RestartResult(
                    "C:/w/r1b", session=_session("C:/w/r1b", "owner/repo1", 3)
                )
            )
            return DEFAULT  # the mock returns its return_value, []

        mock = launch_mocks.restart_closed_sessions
        mock.side_effect = restart
        outcomes: list[LaunchOutcome] = []

        result = _run(outcomes)

        assert mock.return_value == []
        assert [s["folder"] for s in result.restarted] == ["C:/w/r1b"]
        assert [o.issue for o in outcomes if o.kind == "restarted"] == [3]


class TestOutcomeShape:
    """Every outcome carries an aware timestamp and an owner/repo name."""

    def test_at_and_repo(self, launch_mocks: SimpleNamespace) -> None:
        def launch(**kwargs: Any) -> list[VSCodeClaudeSession]:
            record_outcome(kwargs["outcomes"], "owner/repo1", None, "skipped", "cap")
            return []

        launch_mocks.process_eligible_issues.side_effect = launch
        outcomes: list[LaunchOutcome] = []

        _run(outcomes)

        assert len(outcomes) == 4
        for outcome in outcomes:
            assert isinstance(outcome.at, datetime)
            assert outcome.at.tzinfo is not None
            owner, _, name = outcome.repo.partition("/")
            assert owner and name and "/" not in name
