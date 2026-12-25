"""Tests for the GitHub budget skip and save in execute_coordinator_run."""

import argparse
import json
import logging
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from github.GithubException import GithubException

from mcp_coder.cli.commands.coordinator.commands import execute_coordinator_run
from mcp_coder.jenkins_operations.client_base import JenkinsError
from mcp_coder.mcp_workspace_github import GitHubRateLimitError, RateLimitStatus
from mcp_coder.workflows.coordinator.cycle import DispatchCycleResult

_COMMANDS = "mcp_coder.cli.commands.coordinator.commands"

LIMIT = 5000
_OK = DispatchCycleResult(started=0, failed=False)
_SKIP_TEXT = "coordinator run skipped"
_NOT_SAVED = "Coordinator budget state not saved"


def _args(*, all_repos: bool = True, force_refresh: bool = False) -> argparse.Namespace:
    return argparse.Namespace(
        command="coordinator",
        repo=None if all_repos else "repo_a",
        all=all_repos,
        log_level="INFO",
        force_refresh=force_refresh,
    )


def _now() -> datetime:
    return datetime.now(UTC)


def _status(
    remaining: int, *, reset_in: timedelta = timedelta(minutes=30)
) -> RateLimitStatus:
    now = _now()
    return RateLimitStatus(
        limit=LIMIT,
        remaining=remaining,
        used=LIMIT - remaining,
        reset_at=now + reset_in,
        observed_at=now,
    )


def _record_json(status: RateLimitStatus) -> dict[str, Any]:
    return {
        "limit": status.limit,
        "remaining": status.remaining,
        "used": status.used,
        "reset_at": status.reset_at.isoformat(),
        "observed_at": status.observed_at.isoformat(),
    }


def _write_state(
    path: Path,
    *,
    started_at: datetime | None = None,
    records: dict[str, RateLimitStatus] | None = None,
    paused_until: datetime | None = None,
) -> None:
    data = {
        "started_at": (started_at or _now()).isoformat(),
        "paused_until": None if paused_until is None else paused_until.isoformat(),
        "records": {name: _record_json(s) for name, s in (records or {}).items()},
    }
    path.write_text(json.dumps(data), encoding="utf-8")


def _read_state(path: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def _paused_until(path: Path) -> datetime | None:
    raw = _read_state(path)["paused_until"]
    return None if raw is None else datetime.fromisoformat(raw)


def _skip_lines(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if _SKIP_TEXT in r.getMessage()]


def _github_rate_limit(reset_at: datetime) -> GithubException:
    return GithubException(
        403,
        {"message": "API rate limit exceeded"},
        headers={
            "x-ratelimit-remaining": "0",
            "x-ratelimit-reset": str(int(reset_at.timestamp())),
        },
    )


def _plain_rate_limit(reset_at: datetime) -> Exception:
    return GitHubRateLimitError("rate limited", reset_at=reset_at)


def _wrapped_rate_limit(reset_at: datetime) -> Exception:
    error = ValueError("could not read the authenticated user")
    error.__cause__ = _github_rate_limit(reset_at)
    return error


@pytest.fixture
def env() -> Iterator[dict[str, MagicMock]]:
    """Patch config, Jenkins and the dispatch cycle of execute_coordinator_run.

    Yields:
        The patched collaborators keyed by name.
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
        ) as credentials,
        patch(f"{_COMMANDS}.JenkinsClient") as jenkins_cls,
        patch(f"{_COMMANDS}.run_dispatch_cycle", return_value=_OK) as cycle,
    ):
        yield {"credentials": credentials, "jenkins_cls": jenkins_cls, "cycle": cycle}


def _seen(records: dict[str, RateLimitStatus]) -> Any:
    return patch(f"{_COMMANDS}.get_rate_limit_status", return_value=records)


class TestRateLimitPause:
    """A rate limit saves a pause; the next ``--all`` run skips."""

    @pytest.mark.parametrize(
        "make_error",
        [_plain_rate_limit, _wrapped_rate_limit, _github_rate_limit],
        ids=["rate_limit_error", "value_error_cause", "unexpected_exception"],
    )
    def test_pause_saved_and_next_run_skipped(
        self,
        env: dict[str, MagicMock],
        _budget_state_in_tmp: Path,
        caplog: pytest.LogCaptureFixture,
        make_error: Callable[[datetime], Exception],
    ) -> None:
        path = _budget_state_in_tmp
        reset_at = _now() + timedelta(minutes=10)
        env["cycle"].side_effect = make_error(reset_at)
        full = {"core": _status(LIMIT), "graphql": _status(LIMIT)}

        with _seen(full), caplog.at_level(logging.DEBUG):
            assert execute_coordinator_run(_args()) == 0

        paused_until = _paused_until(path)
        assert paused_until is not None
        assert abs(paused_until - reset_at) < timedelta(seconds=2)

        for name in ("credentials", "jenkins_cls", "cycle"):
            env[name].reset_mock()
        env["cycle"].side_effect = None
        caplog.clear()

        with _seen(full), caplog.at_level(logging.DEBUG):
            assert execute_coordinator_run(_args()) == 0

        skip_lines = _skip_lines(caplog)
        assert len(skip_lines) == 1
        assert skip_lines[0].startswith("GitHub rate limit pause")
        env["credentials"].assert_not_called()
        env["jenkins_cls"].assert_not_called()
        env["cycle"].assert_not_called()

    def test_rate_limit_without_reset_pauses_five_minutes(
        self, env: dict[str, MagicMock], _budget_state_in_tmp: Path
    ) -> None:
        env["cycle"].side_effect = GitHubRateLimitError("rate limited")
        before = _now()

        assert execute_coordinator_run(_args()) == 0

        paused_until = _paused_until(_budget_state_in_tmp)
        assert paused_until is not None
        expected = before + timedelta(minutes=5)
        assert abs(paused_until - expected) < timedelta(seconds=5)

    def test_expired_pause_runs(
        self, env: dict[str, MagicMock], _budget_state_in_tmp: Path
    ) -> None:
        _write_state(
            _budget_state_in_tmp,
            started_at=_now() - timedelta(minutes=10),
            paused_until=_now() - timedelta(seconds=1),
        )

        assert execute_coordinator_run(_args()) == 0

        env["cycle"].assert_called_once()


class TestBudgetSkip:
    """The saved budget stretches the one-minute schedule."""

    def test_full_budget_does_not_skip(
        self,
        env: dict[str, MagicMock],
        _budget_state_in_tmp: Path,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        with _seen({"core": _status(LIMIT)}), caplog.at_level(logging.DEBUG):
            assert execute_coordinator_run(_args()) == 0
            assert _budget_state_in_tmp.exists()
            assert execute_coordinator_run(_args()) == 0

        assert env["cycle"].call_count == 2
        assert not _skip_lines(caplog)

    def test_low_budget_just_started_skips(
        self,
        env: dict[str, MagicMock],
        _budget_state_in_tmp: Path,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        _write_state(_budget_state_in_tmp, records={"core": _status(500)})

        with caplog.at_level(logging.DEBUG):
            assert execute_coordinator_run(_args()) == 0

        skip_lines = _skip_lines(caplog)
        assert len(skip_lines) == 1
        assert skip_lines[0].startswith("GitHub budget low (core 500/5000)")
        assert "next run not before" in skip_lines[0]
        env["credentials"].assert_not_called()
        env["cycle"].assert_not_called()

    def test_low_budget_started_long_ago_runs(
        self, env: dict[str, MagicMock], _budget_state_in_tmp: Path
    ) -> None:
        _write_state(
            _budget_state_in_tmp,
            started_at=_now() - timedelta(minutes=4),
            records={"core": _status(500)},
        )

        assert execute_coordinator_run(_args()) == 0

        env["cycle"].assert_called_once()

    @pytest.mark.parametrize("content", [None, "not json", "{}", "[]"])
    def test_missing_or_broken_file_runs(
        self,
        env: dict[str, MagicMock],
        _budget_state_in_tmp: Path,
        content: str | None,
    ) -> None:
        if content is not None:
            _budget_state_in_tmp.write_text(content, encoding="utf-8")

        assert execute_coordinator_run(_args()) == 0

        env["cycle"].assert_called_once()


class TestSingleRepo:
    """``--repo`` neither reads nor writes the state file."""

    def test_active_pause_does_not_skip_and_file_unchanged(
        self, env: dict[str, MagicMock], _budget_state_in_tmp: Path
    ) -> None:
        _write_state(_budget_state_in_tmp, paused_until=_now() + timedelta(minutes=10))
        before = _budget_state_in_tmp.read_text(encoding="utf-8")
        env["cycle"].side_effect = GitHubRateLimitError("rate limited")

        with _seen({"core": _status(100)}):
            assert execute_coordinator_run(_args(all_repos=False)) == 0

        env["cycle"].assert_called_once()
        assert _budget_state_in_tmp.read_text(encoding="utf-8") == before

    def test_file_not_created(
        self, env: dict[str, MagicMock], _budget_state_in_tmp: Path
    ) -> None:
        env["cycle"].side_effect = GitHubRateLimitError("rate limited")

        with _seen({"core": _status(100)}):
            assert execute_coordinator_run(_args(all_repos=False)) == 0

        assert not _budget_state_in_tmp.exists()


class TestForceRefresh:
    """``--all --force-refresh`` ignores the skip but still saves."""

    def test_runs_during_pause_and_keeps_old_state(
        self, env: dict[str, MagicMock], _budget_state_in_tmp: Path
    ) -> None:
        paused_until = _now() + timedelta(minutes=10)
        graphql = _status(3000)
        _write_state(
            _budget_state_in_tmp,
            started_at=_now() - timedelta(seconds=30),
            records={"graphql": graphql},
            paused_until=paused_until,
        )

        with _seen({"core": _status(4000)}):
            assert execute_coordinator_run(_args(force_refresh=True)) == 0

        env["cycle"].assert_called_once()
        assert env["cycle"].call_args.kwargs["force_refresh"] is True
        saved = _read_state(_budget_state_in_tmp)
        assert _paused_until(_budget_state_in_tmp) == paused_until
        assert saved["records"]["graphql"]["remaining"] == 3000
        assert saved["records"]["core"]["remaining"] == 4000


class TestSaveOutcomes:
    """What a run saves, and that a failed save keeps the exit code."""

    def test_nothing_seen_leaves_file_untouched(
        self, env: dict[str, MagicMock], _budget_state_in_tmp: Path
    ) -> None:
        env["cycle"].return_value = DispatchCycleResult(
            started=0, failed=False, lock_skipped=True
        )

        assert execute_coordinator_run(_args()) == 0

        assert not _budget_state_in_tmp.exists()

    def test_label_rate_limited_saves_records_without_pause(
        self, env: dict[str, MagicMock], _budget_state_in_tmp: Path
    ) -> None:
        env["cycle"].return_value = DispatchCycleResult(started=1, failed=True)

        with _seen({"core": _status(2000)}):
            assert execute_coordinator_run(_args()) == 1

        saved = _read_state(_budget_state_in_tmp)
        assert saved["paused_until"] is None
        assert saved["records"]["core"]["remaining"] == 2000

    def test_jenkins_error_saves_records(
        self,
        env: dict[str, MagicMock],
        _budget_state_in_tmp: Path,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        env["cycle"].side_effect = JenkinsError("Jenkins job lookup failed")

        with _seen({"core": _status(2000)}), caplog.at_level(logging.DEBUG):
            assert execute_coordinator_run(_args()) == 1

        assert "Jenkins job lookup failed" in caplog.text
        saved = _read_state(_budget_state_in_tmp)
        assert saved["records"]["core"]["remaining"] == 2000
        assert saved["paused_until"] is None

    @pytest.mark.parametrize(
        ("result", "expected"),
        [(_OK, 0), (DispatchCycleResult(started=1, failed=True), 1)],
        ids=["ok", "failed"],
    )
    def test_save_to_directory_keeps_exit_code(
        self,
        env: dict[str, MagicMock],
        tmp_path: Path,
        result: DispatchCycleResult,
        expected: int,
    ) -> None:
        target = tmp_path / "state_dir"
        target.mkdir()
        env["cycle"].return_value = result

        with (
            patch(f"{_COMMANDS}.budget_state_path", return_value=target),
            _seen({"core": _status(2000)}),
        ):
            assert execute_coordinator_run(_args()) == expected

        assert target.is_dir()

    @pytest.mark.parametrize(
        ("error", "expected", "message"),
        [
            (None, 0, "Finished dispatching"),
            (
                GitHubRateLimitError("rate limited"),
                0,
                "GitHub rate limit hit, stopping GitHub work",
            ),
            (JenkinsError("Jenkins is down"), 1, "Jenkins is down"),
        ],
        ids=["ok", "rate_limit", "jenkins_error"],
    )
    def test_status_failure_keeps_outcome(
        self,
        env: dict[str, MagicMock],
        _budget_state_in_tmp: Path,
        caplog: pytest.LogCaptureFixture,
        error: Exception | None,
        expected: int,
        message: str,
    ) -> None:
        env["cycle"].side_effect = error

        with (
            patch(
                f"{_COMMANDS}.get_rate_limit_status",
                side_effect=RuntimeError("status cache broken"),
            ),
            caplog.at_level(logging.DEBUG),
        ):
            assert execute_coordinator_run(_args()) == expected

        assert message in caplog.text
        assert not [
            r
            for r in caplog.records
            if r.levelno >= logging.ERROR and "status cache broken" in r.getMessage()
        ]
        not_saved = [
            r
            for r in caplog.records
            if _NOT_SAVED in r.getMessage() and "status cache broken" in r.getMessage()
        ]
        assert len(not_saved) == 1
        assert not_saved[0].levelno == logging.INFO
        assert not _budget_state_in_tmp.exists()
