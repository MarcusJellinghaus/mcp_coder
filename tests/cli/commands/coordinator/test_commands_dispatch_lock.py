"""Tests for the dispatch lock outcomes in execute_coordinator_run."""

import argparse
import logging
from collections.abc import Iterator
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
import requests

from mcp_coder.cli.commands.coordinator.commands import execute_coordinator_run
from mcp_coder.workflows.coordinator.dispatch_lock import dispatch_lock

_COMMANDS = "mcp_coder.cli.commands.coordinator.commands"
_CYCLE = "mcp_coder.workflows.coordinator.cycle"

_REPO_CONFIG = {
    "repo_url": "https://github.com/owner/repo_a.git",
    "executor_job_path": "Jobs/A",
    "github_credentials_id": "cred",
    "executor_os": "linux",
}


def _args() -> argparse.Namespace:
    return argparse.Namespace(
        command="coordinator",
        repo=None,
        all=True,
        log_level="INFO",
        force_refresh=False,
    )


@pytest.fixture
def jenkins() -> Iterator[MagicMock]:
    """Patch the config and Jenkins collaborators of execute_coordinator_run.

    Yields:
        The Jenkins client instance the command creates.
    """
    with (
        patch(f"{_COMMANDS}.create_default_config", return_value=False),
        patch(
            f"{_COMMANDS}.load_config",
            return_value={"coordinator": {"repos": {"repo_a": {}}}},
        ),
        patch(
            f"{_COMMANDS}.get_jenkins_credentials",
            return_value=("https://jenkins.example.com", "u", "t"),
        ),
        patch(f"{_COMMANDS}.JenkinsClient") as jenkins_cls,
    ):
        yield jenkins_cls.return_value


def _error_records(caplog: pytest.LogCaptureFixture) -> list[logging.LogRecord]:
    return [r for r in caplog.records if r.levelno >= logging.ERROR]


class TestLockSkipped:
    """A cycle started while the lock is held."""

    def test_skip_exits_zero_with_one_line(
        self,
        jenkins: MagicMock,
        _dispatch_lock_in_tmp: Path,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        path = _dispatch_lock_in_tmp

        with dispatch_lock(path, "hub") as outer:
            assert outer.acquired is True
            with caplog.at_level(logging.DEBUG):
                exit_code = execute_coordinator_run(_args())

        assert exit_code == 0
        skip_lines = [
            r.getMessage()
            for r in caplog.records
            if "dispatch lock held by hub" in r.getMessage()
        ]
        assert len(skip_lines) == 1
        assert str(path) in skip_lines[0]
        assert "Finished dispatching" not in caplog.text
        jenkins.get_job_url.assert_not_called()


class TestLockFileUnusable:
    """The lock file cannot be opened."""

    def test_unopenable_lock_file_exits_one(
        self,
        jenkins: MagicMock,
        tmp_path: Path,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        regular_file = tmp_path / "not_a_dir"
        regular_file.write_text("x", encoding="utf-8")
        path = regular_file / "coordinator_dispatch.lock"

        with (
            patch(f"{_CYCLE}.dispatch_lock_path", return_value=path),
            caplog.at_level(logging.DEBUG),
        ):
            exit_code = execute_coordinator_run(_args())

        assert exit_code == 1
        errors = _error_records(caplog)
        assert len(errors) == 1
        assert errors[0].name == _COMMANDS
        assert str(path) in errors[0].getMessage()
        assert errors[0].exc_info is None
        jenkins.get_job_url.assert_not_called()


class TestLockAcquired:
    """Runs that get the lock keep their exit codes."""

    def test_normal_run_finishes(
        self,
        jenkins: MagicMock,
        _dispatch_lock_in_tmp: Path,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        with (
            patch(f"{_CYCLE}._collect_work", return_value=[]),
            caplog.at_level(logging.DEBUG),
        ):
            exit_code = execute_coordinator_run(_args())

        assert exit_code == 0
        assert "Finished dispatching" in caplog.text
        assert f"Dispatch lock acquired: {_dispatch_lock_in_tmp}" in caplog.text

    def test_network_error_is_not_a_lock_error(
        self,
        jenkins: MagicMock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        jenkins.get_job_url.side_effect = requests.ConnectionError("unreachable")

        with (
            patch(f"{_CYCLE}.load_repo_config", return_value=dict(_REPO_CONFIG)),
            patch(f"{_CYCLE}.validate_repo_config"),
            caplog.at_level(logging.DEBUG),
            pytest.raises(requests.ConnectionError),
        ):
            execute_coordinator_run(_args())

        jenkins.get_job_url.assert_called_once_with("Jobs/A")
        assert not [
            r
            for r in _error_records(caplog)
            if "dispatch lock" in r.getMessage().lower()
        ]
