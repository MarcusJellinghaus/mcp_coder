"""Tests for the dispatch lock held by run_dispatch_cycle."""

import logging
import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.jenkins_operations.client_base import JenkinsError
from mcp_coder.mcp_workspace import file_lock
from mcp_coder.mcp_workspace_github import GitHubRateLimitError
from mcp_coder.workflows.coordinator import DispatchCycleResult, DispatchResult
from mcp_coder.workflows.coordinator.cycle import run_dispatch_cycle
from mcp_coder.workflows.coordinator.dispatch_lock import (
    LockHolder,
    dispatch_lock,
    read_lock_holder,
)
from tests.github_factories import make_issue_data

_CYCLE = "mcp_coder.workflows.coordinator.cycle"
_COORDINATOR_LOGGERS = "mcp_coder.workflows.coordinator"

PLAN_READY = "status-05:plan-ready"
JOB_A = "Jobs/A"
URL_A = "https://jenkins.example.com/job/Jobs/job/A/"


class _Env:
    """Patched collaborators of run_dispatch_cycle for repo_a."""

    def __init__(
        self, client: MagicMock, get_cached: MagicMock, dispatch: MagicMock
    ) -> None:
        self.client = client
        self.get_cached = get_cached
        self.dispatch = dispatch

    def run(self, *, delay: int = 0, **kwargs: Any) -> DispatchCycleResult:
        return run_dispatch_cycle(
            ["repo_a"],
            self.client,
            force_refresh=False,
            log_level="INFO",
            delay=delay,
            **kwargs,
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
        patch(f"{_CYCLE}.update_issue_labels_in_cache"),
    ):
        client = MagicMock()
        client.get_job_url.return_value = URL_A
        client.get_recent_builds.return_value = []
        dispatch.return_value = DispatchResult.STARTED
        get_cached.return_value = [make_issue_data(number=1, labels=[PLAN_READY])]
        yield _Env(client, get_cached, dispatch)


def _coordinator_messages(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [
        record.getMessage()
        for record in caplog.records
        if record.name.startswith(_COORDINATOR_LOGGERS)
    ]


def _lock_acquires(path: Path) -> bool:
    with dispatch_lock(path, "x") as state:
        return state.acquired


class TestSkip:
    """A cycle that cannot take the lock does nothing and reports the holder."""

    def test_skip_reports_holder(
        self,
        env: _Env,
        _dispatch_lock_in_tmp: Path,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        path = _dispatch_lock_in_tmp

        with dispatch_lock(path, "hub") as outer:
            assert outer.acquired is True
            with caplog.at_level(logging.DEBUG):
                result = env.run()

        assert result.lock_skipped is True
        assert result.holder is not None
        assert result.holder.owner == "hub"
        assert result.holder.pid == os.getpid()
        assert result.started == 0
        assert result.failed is False
        assert result.stopped is False
        env.client.get_job_url.assert_not_called()
        env.get_cached.assert_not_called()
        messages = _coordinator_messages(caplog)
        assert len(messages) == 1
        assert "dispatch lock held by hub" in messages[0]
        assert str(os.getpid()) in messages[0]
        assert str(path) in messages[0]

    def test_skip_with_unknown_holder(
        self,
        env: _Env,
        _dispatch_lock_in_tmp: Path,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        path = _dispatch_lock_in_tmp

        with file_lock(path, 0):
            with caplog.at_level(logging.DEBUG):
                result = env.run()

        assert result.lock_skipped is True
        assert result.holder is None
        env.dispatch.assert_not_called()
        messages = _coordinator_messages(caplog)
        assert len(messages) == 1
        assert "dispatch lock held by unknown" in messages[0]
        assert str(path) in messages[0]


class TestAcquire:
    """A cycle that takes the lock runs normally and holds the lock throughout."""

    def test_acquire_logs_lock_path(
        self,
        env: _Env,
        _dispatch_lock_in_tmp: Path,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        with caplog.at_level(logging.INFO):
            result = env.run()

        assert result.lock_skipped is False
        assert result.holder is None
        assert result.started == 1
        assert any(
            str(_dispatch_lock_in_tmp) in message
            for message in _coordinator_messages(caplog)
        )

    @pytest.mark.parametrize(
        ("kwargs", "owner"),
        [({"owner": "hub"}, "hub"), ({}, "coordinator")],
    )
    def test_owner_written_to_holder_line(
        self,
        env: _Env,
        _dispatch_lock_in_tmp: Path,
        kwargs: dict[str, str],
        owner: str,
    ) -> None:
        seen: list[LockHolder | None] = []

        def dispatch(**_kwargs: Any) -> DispatchResult:
            seen.append(read_lock_holder(_dispatch_lock_in_tmp))
            return DispatchResult.STARTED

        env.dispatch.side_effect = dispatch

        if "owner" in kwargs:
            env.run(owner=kwargs["owner"])
        else:
            env.run()

        assert len(seen) == 1
        assert seen[0] is not None
        assert seen[0].owner == owner
        assert seen[0].pid == os.getpid()

    def test_lock_held_during_hold_after_last_start(
        self,
        env: _Env,
        _dispatch_lock_in_tmp: Path,
        _no_dispatch_sleep: MagicMock,
    ) -> None:
        path = _dispatch_lock_in_tmp
        held: list[LockHolder | None] = []
        _no_dispatch_sleep.side_effect = lambda _s: held.append(read_lock_holder(path))

        result = env.run(delay=15)

        assert result.started == 1
        _no_dispatch_sleep.assert_called_once_with(15)
        assert len(held) == 1
        assert held[0] is not None
        assert read_lock_holder(path) is None
        assert _lock_acquires(path) is True


class TestRelease:
    """An exception from the cycle propagates and releases the lock."""

    def test_rate_limit_from_fetch_releases_lock(
        self, env: _Env, _dispatch_lock_in_tmp: Path
    ) -> None:
        env.get_cached.side_effect = GitHubRateLimitError("limited")

        with pytest.raises(GitHubRateLimitError):
            env.run()

        assert _lock_acquires(_dispatch_lock_in_tmp) is True

    def test_jenkins_error_from_job_lookup_releases_lock(
        self, env: _Env, _dispatch_lock_in_tmp: Path
    ) -> None:
        env.client.get_job_url.side_effect = JenkinsError("down")

        with pytest.raises(JenkinsError):
            env.run()

        assert _lock_acquires(_dispatch_lock_in_tmp) is True
