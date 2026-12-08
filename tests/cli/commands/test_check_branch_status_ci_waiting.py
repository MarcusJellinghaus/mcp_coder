"""Tests for check_branch_status CI waiting through the upstream poller."""

import argparse
import asyncio
import logging
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, Mock, patch

import pytest
from mcp_workspace.checks.branch_status_rendering import WaitContext
from mcp_workspace.workflows.task_tracker import TaskTrackerStatus

from mcp_coder.checks.branch_status import (
    BranchStatusPollResult,
    BranchStatusReport,
    CIStatus,
)
from mcp_coder.cli.commands.check_branch_status import (
    _ci_heartbeat,
    _poll_ci,
    execute_check_branch_status,
)
from mcp_coder.utils.log_utils import OUTPUT

_MODULE = "mcp_coder.cli.commands.check_branch_status"


def _make_report(**overrides: object) -> BranchStatusReport:
    """Create a sample BranchStatusReport with optional overrides."""
    kwargs: dict[str, object] = {
        "branch_name": "feature/test-branch",
        "base_branch": "main",
        "ci_status": CIStatus.PASSED,
        "ci_details": None,
        "rebase_needed": False,
        "rebase_reason": "Branch is up to date with main",
        "tasks_status": TaskTrackerStatus.COMPLETE,
        "tasks_reason": "All tasks complete",
        "tasks_is_blocking": False,
        "current_github_label": "status-implementation",
        "recommendations": ["Branch is ready for next workflow step"],
    }
    kwargs.update(overrides)
    return BranchStatusReport(**kwargs)  # type: ignore[arg-type]


def _poll_result(
    report: BranchStatusReport | None = None,
    wait_context: WaitContext | None = None,
) -> BranchStatusPollResult:
    """Build a poll result as the patched poller returns it."""
    return BranchStatusPollResult(
        report if report is not None else _make_report(), wait_context
    )


def _make_args(**overrides: object) -> argparse.Namespace:
    """Create a Namespace for a CI wait run."""
    defaults: dict[str, object] = {
        "project_dir": "/test/project",
        "ci_timeout": 180,
        "fix": 0,
        "llm_truncate": False,
    }
    defaults.update(overrides)
    return argparse.Namespace(**defaults)


def _output_messages(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.levelno == OUTPUT]


# ---------------------------------------------------------------------------
# _ci_heartbeat
# ---------------------------------------------------------------------------


class TestCIHeartbeat:
    """The ticker logs every interval and stops before the timeout."""

    def test_heartbeat_logs_each_interval_before_timeout(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        with (
            patch.object(asyncio, "sleep", AsyncMock()),
            caplog.at_level(logging.DEBUG),
        ):
            asyncio.run(_ci_heartbeat(180))

        assert _output_messages(caplog) == [
            "Still waiting for CI... (60s elapsed)",
            "Still waiting for CI... (120s elapsed)",
        ]

    def test_heartbeat_silent_when_timeout_is_one_interval(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        with (
            patch.object(asyncio, "sleep", AsyncMock()),
            caplog.at_level(logging.DEBUG),
        ):
            asyncio.run(_ci_heartbeat(60))

        assert not _output_messages(caplog)


# ---------------------------------------------------------------------------
# _poll_ci
# ---------------------------------------------------------------------------


class TestPollCI:
    """_poll_ci wraps the poller with a start line and a cancelled ticker."""

    def test_human_mode_logs_start_and_cancels_ticker(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        result = _poll_result()

        async def fake_poll(*_args: Any, **_kwargs: Any) -> BranchStatusPollResult:
            # Yield once so the ticker task starts and parks in its sleep.
            await asyncio.sleep(0)
            return result

        async def run() -> BranchStatusPollResult:
            got = await _poll_ci(Path("/p"), 180, llm_mode=False)
            await asyncio.sleep(0)
            others = [t for t in asyncio.all_tasks() if t is not asyncio.current_task()]
            assert all(t.done() for t in others)
            return got

        with (
            patch(
                f"{_MODULE}.poll_branch_status",
                new_callable=AsyncMock,
                side_effect=fake_poll,
            ) as mock_poll,
            caplog.at_level(logging.DEBUG),
        ):
            got = asyncio.run(run())

        assert got is result
        mock_poll.assert_awaited_once_with(Path("/p"), ci_timeout=180, pr_timeout=0)
        messages = _output_messages(caplog)
        assert "Waiting for CI completion (timeout: 180s)..." in messages
        assert not any("Still waiting" in m for m in messages)

    def test_llm_mode_logs_nothing(self, caplog: pytest.LogCaptureFixture) -> None:
        result = _poll_result()
        with (
            patch(
                f"{_MODULE}.poll_branch_status",
                new_callable=AsyncMock,
                return_value=result,
            ) as mock_poll,
            caplog.at_level(logging.DEBUG),
        ):
            got = asyncio.run(_poll_ci(Path("/p"), 180, llm_mode=True))

        assert got is result
        mock_poll.assert_awaited_once_with(Path("/p"), ci_timeout=180, pr_timeout=0)
        assert not _output_messages(caplog)


# ---------------------------------------------------------------------------
# execute_check_branch_status with --ci-timeout
# ---------------------------------------------------------------------------


@patch(f"{_MODULE}.collect_branch_status")
@patch(f"{_MODULE}.get_github_token", return_value="ghp_dummy")
@patch(f"{_MODULE}.get_current_branch_name", return_value="feature-branch")
@patch(f"{_MODULE}.resolve_project_dir", return_value=Path("/test/project"))
class TestExecuteCIWait:
    """The CI wait goes through the poller and reuses its report."""

    @pytest.mark.parametrize(
        ("ci_status", "expected"),
        [
            (CIStatus.PASSED, 0),
            (CIStatus.FAILED, 1),
            (CIStatus.PENDING, 0),  # timed out
            (CIStatus.UNKNOWN, 2),  # poll errors
        ],
    )
    def test_exit_code_follows_polled_report(
        self,
        _mock_resolve: Mock,
        _mock_branch: Mock,
        _mock_token: Mock,
        mock_collect: Mock,
        ci_status: CIStatus,
        expected: int,
    ) -> None:
        result = _poll_result(_make_report(ci_status=ci_status))
        with patch(
            f"{_MODULE}.poll_branch_status",
            new_callable=AsyncMock,
            return_value=result,
        ) as mock_poll:
            code = execute_check_branch_status(_make_args(llm_truncate=True))

        assert code == expected
        mock_poll.assert_awaited_once()
        assert mock_poll.await_args is not None
        assert mock_poll.await_args.kwargs["ci_timeout"] == 180
        assert mock_poll.await_args.kwargs["pr_timeout"] == 0
        mock_collect.assert_not_called()

    def test_wait_context_reaches_formatter(
        self,
        _mock_resolve: Mock,
        _mock_branch: Mock,
        _mock_token: Mock,
        mock_collect: Mock,
    ) -> None:
        report = _make_report()
        ctx = WaitContext(ci_elapsed=42.0, ci_timeout=180)
        with (
            patch(
                f"{_MODULE}.poll_branch_status",
                new_callable=AsyncMock,
                return_value=_poll_result(report, ctx),
            ),
            patch(f"{_MODULE}._ci_heartbeat", new_callable=AsyncMock),
            patch.object(
                BranchStatusReport,
                "format_for_human",
                autospec=True,
                return_value="OUT",
            ) as mock_fmt,
        ):
            code = execute_check_branch_status(_make_args())

        assert code == 0
        mock_fmt.assert_called_once()
        assert mock_fmt.call_args.args[0] is report
        assert mock_fmt.call_args.kwargs == {
            "fail_on_reviews": False,
            "wait_context": ctx,
        }
        mock_collect.assert_not_called()

    def test_no_wait_context_when_poller_skipped_wait(
        self,
        _mock_resolve: Mock,
        _mock_branch: Mock,
        _mock_token: Mock,
        _mock_collect: Mock,
    ) -> None:
        with (
            patch(
                f"{_MODULE}.poll_branch_status",
                new_callable=AsyncMock,
                return_value=_poll_result(wait_context=None),
            ),
            patch(f"{_MODULE}._ci_heartbeat", new_callable=AsyncMock),
            patch.object(
                BranchStatusReport,
                "format_for_human",
                autospec=True,
                return_value="OUT",
            ) as mock_fmt,
        ):
            code = execute_check_branch_status(_make_args())

        assert code == 0
        assert mock_fmt.call_args.kwargs == {"fail_on_reviews": False}

    def test_poller_error_returns_2(
        self,
        _mock_resolve: Mock,
        _mock_branch: Mock,
        _mock_token: Mock,
        _mock_collect: Mock,
    ) -> None:
        with patch(
            f"{_MODULE}.poll_branch_status",
            new_callable=AsyncMock,
            side_effect=RuntimeError("manager construction failed"),
        ):
            code = execute_check_branch_status(_make_args(llm_truncate=True))

        assert code == 2
