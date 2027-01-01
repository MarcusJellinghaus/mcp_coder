"""Tests for the hub API of run_dispatch_cycle: the records sink and the stop event."""

import logging
import threading
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.jenkins_operations.client_base import JenkinsError
from mcp_coder.jenkins_operations.models import BuildInfo
from mcp_coder.mcp_workspace_github import (
    BodyTrust,
    BodyTrustResult,
    GitHubRateLimitError,
    RepoIdentifier,
)
from mcp_coder.workflows.coordinator import DispatchRecord, DispatchResult
from mcp_coder.workflows.coordinator.cycle import (
    _recheck_after_delay,
    _Repo,
    _wait,
    run_dispatch_cycle,
)
from tests.github_factories import make_issue_data

_CYCLE = "mcp_coder.workflows.coordinator.cycle"

PLAN_READY = "status-05:plan-ready"
JOB_A = "Jobs/A"
URL_A = "https://jenkins.example.com/job/Jobs/job/A/"
REPO_A = "user/repo_a"

UNTRUSTED = BodyTrustResult(status=BodyTrust.UNTRUSTED, reason="author not trusted")


class _Env:
    """Patched collaborators of run_dispatch_cycle for repo_a."""

    def __init__(
        self,
        client: MagicMock,
        get_cached: MagicMock,
        dispatch: MagicMock,
        update_cache: MagicMock,
    ) -> None:
        self.client = client
        self.get_cached = get_cached
        self.dispatch = dispatch
        self.update_cache = update_cache

    def set_issues(self, *numbers: int) -> None:
        self.get_cached.return_value = [
            make_issue_data(number=n, labels=[PLAN_READY]) for n in numbers
        ]

    def run(
        self,
        *,
        stop: threading.Event | None = None,
        records: list[DispatchRecord] | None = None,
        delay: int = 0,
    ) -> Any:
        return run_dispatch_cycle(
            ["repo_a"],
            self.client,
            force_refresh=False,
            log_level="INFO",
            delay=delay,
            stop=stop,
            records=records,
        )


@pytest.fixture
def env() -> Iterator[_Env]:
    """Patch the GitHub side of run_dispatch_cycle and fake the Jenkins client.

    Yields:
        The fake client and the patched callables.
    """
    with (
        patch(
            f"{_CYCLE}.load_repo_config",
            return_value={
                "repo_url": "https://github.com/user/repo_a.git",
                "executor_job_path": JOB_A,
                "github_credentials_id": "github-pat-123",
                "executor_os": "linux",
            },
        ),
        patch(f"{_CYCLE}.validate_repo_config"),
        patch(f"{_CYCLE}.get_cache_refresh_minutes", return_value=1440),
        patch(f"{_CYCLE}.IssueManager"),
        patch(f"{_CYCLE}.IssueBranchManager"),
        patch(f"{_CYCLE}.get_all_cached_issues") as get_cached,
        patch(f"{_CYCLE}.dispatch_workflow") as dispatch,
        patch(f"{_CYCLE}.update_issue_labels_in_cache") as update_cache,
    ):
        client = MagicMock()
        client.get_job_url.return_value = URL_A
        client.get_recent_builds.return_value = []
        dispatch.return_value = DispatchResult.STARTED
        state = _Env(client, get_cached, dispatch, update_cache)
        state.set_issues(1)
        yield state


def _pending_repo() -> _Repo:
    return _Repo(
        config_index=0,
        name="repo_a",
        repo_identifier=RepoIdentifier.from_full_name(REPO_A),
        config={},
        issue_manager=MagicMock(),
        branch_manager=MagicMock(),
        job_url=URL_A,
        job_path=JOB_A,
    )


class TestRecords:
    """One DispatchRecord per dispatch_workflow return, in dispatch order."""

    def test_records_one_per_dispatch_return(self, env: _Env) -> None:
        env.set_issues(1, 2)
        env.dispatch.side_effect = [
            DispatchResult.STARTED,
            DispatchResult.NOT_STARTED,
        ]
        records: list[DispatchRecord] = []

        result = env.run(records=records)

        assert result.failed is False
        assert records == [
            DispatchRecord("dispatch", REPO_A, 1, DispatchResult.STARTED),
            DispatchRecord("dispatch", REPO_A, 2, DispatchResult.NOT_STARTED),
        ]
        assert [r.kind for r in records] == ["dispatch", "dispatch"]
        assert [r.repo for r in records] == [REPO_A, REPO_A]
        assert [r.issue for r in records] == [1, 2]
        assert [r.result for r in records] == [
            DispatchResult.STARTED,
            DispatchResult.NOT_STARTED,
        ]

    def test_record_appended_before_cache_update(self, env: _Env) -> None:
        records: list[DispatchRecord] = []
        seen: list[int] = []
        env.update_cache.side_effect = lambda *_a, **_k: seen.append(len(records))

        env.run(records=records)

        assert seen == [1]

    def test_records_kept_when_later_dispatch_raises_rate_limit(
        self, env: _Env
    ) -> None:
        env.set_issues(1, 2)
        env.dispatch.side_effect = [
            DispatchResult.STARTED,
            GitHubRateLimitError("limited"),
        ]
        records: list[DispatchRecord] = []

        with pytest.raises(GitHubRateLimitError):
            env.run(records=records)

        assert records == [
            DispatchRecord("dispatch", REPO_A, 1, DispatchResult.STARTED)
        ]

    def test_records_kept_when_dispatch_raises_jenkins_error(self, env: _Env) -> None:
        env.set_issues(1, 2)
        env.dispatch.side_effect = [DispatchResult.STARTED, JenkinsError("down")]
        records: list[DispatchRecord] = []

        result = env.run(records=records)

        assert result.failed is True
        assert records == [
            DispatchRecord("dispatch", REPO_A, 1, DispatchResult.STARTED)
        ]

    def test_label_rate_limited_dispatch_is_recorded(self, env: _Env) -> None:
        env.dispatch.return_value = DispatchResult.STARTED_LABEL_NOT_UPDATED
        records: list[DispatchRecord] = []

        result = env.run(records=records)

        assert result.failed is True
        assert records == [
            DispatchRecord(
                "dispatch", REPO_A, 1, DispatchResult.STARTED_LABEL_NOT_UPDATED
            )
        ]

    @pytest.mark.parametrize("reason", ["untrusted", "no_workflow_label"])
    def test_skipped_issue_gets_no_record(
        self, env: _Env, _trusted_issue_bodies: MagicMock, reason: str
    ) -> None:
        records: list[DispatchRecord] = []
        if reason == "untrusted":
            _trusted_issue_bodies.return_value = UNTRUSTED
            env.run(records=records)
        else:
            env.get_cached.return_value = [make_issue_data(number=1, labels=["bug"])]
            with patch(
                f"{_CYCLE}._filter_eligible_issues", side_effect=lambda issues: issues
            ):
                env.run(records=records)

        assert records == []
        env.dispatch.assert_not_called()


class TestStop:
    """The stop event ends the cycle early and sets stopped."""

    def test_stop_set_before_loop_dispatches_nothing(self, env: _Env) -> None:
        stop = threading.Event()
        stop.set()

        result = env.run(stop=stop)

        assert result.stopped is True
        assert result.started == 0
        env.dispatch.assert_not_called()

    def test_recheck_skips_find_waiting_build_when_stopped(
        self, _no_dispatch_sleep: MagicMock
    ) -> None:
        client = MagicMock()
        blocked: set[str] = set()
        stop = threading.Event()
        stop.set()

        _recheck_after_delay(client, _pending_repo(), 15, blocked, stop=stop)

        client.get_recent_builds.assert_not_called()
        _no_dispatch_sleep.assert_not_called()
        assert blocked == set()

    def test_stop_during_wait_skips_recheck_and_remaining_dispatches(
        self, env: _Env
    ) -> None:
        env.set_issues(1, 2, 3)
        stop = threading.Event()

        with patch(f"{_CYCLE}._wait", side_effect=lambda d, s: (s.set(), True)[1]):
            result = env.run(stop=stop)

        assert env.dispatch.call_count == 1
        assert env.client.get_recent_builds.call_count == 1
        assert result.stopped is True
        assert result.started == 1

    def test_no_stop_leaves_stopped_false(self, env: _Env) -> None:
        result = env.run(stop=None)

        assert result.stopped is False
        assert result.started == 1


class TestHold:
    """After the last started build the cycle holds the delay before it ends."""

    def test_one_start_sleeps_once_after_dispatch(
        self, env: _Env, _no_dispatch_sleep: MagicMock
    ) -> None:
        events: list[Any] = []

        def dispatch(**_kwargs: Any) -> DispatchResult:
            events.append("dispatch")
            return DispatchResult.STARTED

        env.dispatch.side_effect = dispatch
        _no_dispatch_sleep.side_effect = lambda s: events.append(("sleep", s))

        result = env.run(delay=15)

        assert events == ["dispatch", ("sleep", 15)]
        assert result.started == 1
        assert result.failed is False

    def test_label_rate_limited_holds_delay_without_cache_update(
        self, env: _Env, _no_dispatch_sleep: MagicMock
    ) -> None:
        env.set_issues(1, 2)
        env.dispatch.return_value = DispatchResult.STARTED_LABEL_NOT_UPDATED

        result = env.run(delay=15)

        assert result.failed is True
        assert result.started == 0
        assert env.dispatch.call_count == 1
        _no_dispatch_sleep.assert_called_once_with(15)
        env.update_cache.assert_not_called()

    def test_not_started_does_not_sleep(
        self, env: _Env, _no_dispatch_sleep: MagicMock
    ) -> None:
        env.set_issues(1, 2)
        env.dispatch.return_value = DispatchResult.NOT_STARTED

        result = env.run(delay=15)

        assert result.failed is False
        assert result.started == 0
        _no_dispatch_sleep.assert_not_called()

    def test_stop_set_during_dispatch_holds_without_waiting(
        self, env: _Env, _no_dispatch_sleep: MagicMock
    ) -> None:
        env.set_issues(1, 2)
        stop = threading.Event()

        def dispatch(**_kwargs: Any) -> DispatchResult:
            stop.set()
            return DispatchResult.STARTED

        env.dispatch.side_effect = dispatch
        returned: list[bool] = []

        def record_wait(delay: int, event: threading.Event | None) -> bool:
            value = _wait(delay, event)
            returned.append(value)
            return value

        with patch(f"{_CYCLE}._wait", side_effect=record_wait) as wait:
            result = env.run(stop=stop, delay=15)

        assert wait.call_args_list == [((15, stop),)]
        assert returned == [True]
        _no_dispatch_sleep.assert_not_called()
        assert result.stopped is True
        assert result.started == 1
        assert env.dispatch.call_count == 1

    def test_fail_fast_after_possible_start_holds_delay(
        self,
        env: _Env,
        _no_dispatch_sleep: MagicMock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        env.set_issues(1, 2)
        env.dispatch.side_effect = RuntimeError("status lookup failed")
        logged_at_sleep: list[bool] = []
        _no_dispatch_sleep.side_effect = lambda _s: logged_at_sleep.append(
            "Failed processing issue #1" in caplog.text
        )

        with caplog.at_level(logging.ERROR, logger=_CYCLE):
            result = env.run(delay=15)

        assert result.failed is True
        assert env.dispatch.call_count == 1
        _no_dispatch_sleep.assert_called_once_with(15)
        assert logged_at_sleep == [True]

    def test_rate_limit_propagating_skips_hold(
        self, env: _Env, _no_dispatch_sleep: MagicMock
    ) -> None:
        env.set_issues(1, 2)
        env.dispatch.side_effect = [
            DispatchResult.STARTED,
            GitHubRateLimitError("limited"),
        ]

        with pytest.raises(GitHubRateLimitError):
            env.run(delay=15)

        assert _no_dispatch_sleep.call_args_list == [((15,),)]


class TestRunningBuildGuard:
    """An issue whose step already runs in Jenkins is not dispatched again."""

    @pytest.fixture(autouse=True)
    def _running_build(self, env: _Env) -> None:
        env.client.get_recent_builds.return_value = [
            BuildInfo(
                job_path=JOB_A,
                folder="Jobs",
                job_name="A",
                number=7,
                status="running",
                timestamp=datetime.now(UTC),
                duration_ms=None,
                url=f"{URL_A}7/",
                display_name="repo_a - #1 - implement - #7",
            )
        ]

    def test_only_the_other_issue_is_dispatched(self, env: _Env) -> None:
        env.set_issues(1, 2)
        records: list[DispatchRecord] = []

        result = env.run(records=records)

        assert result.failed is False
        assert [c.kwargs["issue"]["number"] for c in env.dispatch.call_args_list] == [2]
        assert records == [
            DispatchRecord("dispatch", REPO_A, 2, DispatchResult.STARTED)
        ]

    def test_only_running_issue_dispatches_nothing(
        self, env: _Env, _no_dispatch_sleep: MagicMock
    ) -> None:
        result = env.run(delay=15)

        assert result.failed is False
        assert result.started == 0
        env.dispatch.assert_not_called()
        _no_dispatch_sleep.assert_not_called()


class TestWait:
    """_wait sleeps without a stop event and waits on it otherwise."""

    def test_wait_without_stop_sleeps(self, _no_dispatch_sleep: MagicMock) -> None:
        assert _wait(15, None) is False
        _no_dispatch_sleep.assert_called_once_with(15)

    def test_wait_with_set_stop_returns_true_without_sleep(
        self, _no_dispatch_sleep: MagicMock
    ) -> None:
        stop = threading.Event()
        stop.set()

        assert _wait(15, stop) is True
        _no_dispatch_sleep.assert_not_called()


class TestRepoAlertsFlag:
    """check_repo_alerts reaches log_repo_alerts as ``enabled``, after PR-health."""

    def test_default_passes_enabled_false(
        self, env: _Env, _no_repo_alerts: MagicMock
    ) -> None:
        env.run()

        _no_repo_alerts.assert_called_once()
        assert _no_repo_alerts.call_args.kwargs == {"force": False, "enabled": False}

    def test_flag_and_force_refresh_are_passed(
        self, env: _Env, _no_repo_alerts: MagicMock
    ) -> None:
        with patch(f"{_CYCLE}.IssueManager") as manager_cls:
            run_dispatch_cycle(
                ["repo_a"],
                env.client,
                force_refresh=True,
                log_level="INFO",
                delay=0,
                check_repo_alerts=True,
            )

        identifier, manager = _no_repo_alerts.call_args.args
        assert identifier.full_name == REPO_A
        assert manager is manager_cls.return_value
        assert _no_repo_alerts.call_args.kwargs == {"force": True, "enabled": True}

    def test_called_after_pr_health(
        self, env: _Env, _no_pr_health: MagicMock, _no_repo_alerts: MagicMock
    ) -> None:
        order: list[str] = []

        def pr_health(*_args: Any, **_kwargs: Any) -> dict[int, str]:
            order.append("pr_health")
            return {}

        _no_pr_health.side_effect = pr_health
        _no_repo_alerts.side_effect = lambda *_a, **_k: order.append("alerts")

        env.run()

        assert order == ["pr_health", "alerts"]

    def test_not_called_on_cache_failure(
        self, env: _Env, _no_repo_alerts: MagicMock
    ) -> None:
        env.get_cached.side_effect = RuntimeError("cache broken")

        with patch(f"{_CYCLE}.get_eligible_issues", return_value=[]):
            env.run()

        _no_repo_alerts.assert_not_called()
