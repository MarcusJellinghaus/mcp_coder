"""Tests for check_branch_status PR waiting functionality.

Tests PR discovery through the upstream poller, the remote tracking guard,
the CI pending hint, and --wait-for-pr / --pr-timeout CLI arguments.
"""

import argparse
import logging
from pathlib import Path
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
    _pr_wait_outcome,
    execute_check_branch_status,
)

_MODULE = "mcp_coder.cli.commands.check_branch_status"


def _make_base_args(**overrides: object) -> argparse.Namespace:
    """Create a Namespace with sensible defaults for execute_check_branch_status."""
    defaults: dict[str, object] = {
        "project_dir": "/test/project",
        "ci_timeout": 0,
        "fix": 0,
        "llm_truncate": False,
        "llm_method": "claude",
        "mcp_config": None,
        "settings": None,
        "wait_for_pr": False,
        "pr_timeout": 600,
        "fail_on_reviews": False,
    }
    defaults.update(overrides)
    return argparse.Namespace(**defaults)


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
        "recommendations": ["Ready to merge"],
    }
    kwargs.update(overrides)
    return BranchStatusReport(**kwargs)  # type: ignore[arg-type]


_PR_CTX = WaitContext(pr_elapsed=20.0, pr_timeout=600)


def _pr_result(
    pr_found: bool | None, wait_context: WaitContext | None = _PR_CTX
) -> BranchStatusPollResult:
    """Build a PR poll result with the given lookup outcome."""
    if pr_found:
        report = _make_report(
            pr_found=True, pr_number=42, pr_url="https://github.com/org/repo/pull/42"
        )
    else:
        report = _make_report(pr_found=pr_found)
    return BranchStatusPollResult(report, wait_context)


# ---------------------------------------------------------------------------
# Parser tests
# ---------------------------------------------------------------------------


class TestWaitForPrParserArgs:
    """Tests for --wait-for-pr and --pr-timeout CLI arguments."""

    def _parse(self, *cli_args: str) -> argparse.Namespace:
        """Parse CLI args through the real parser and return the Namespace."""
        from mcp_coder.cli.help import HelpHintArgumentParser
        from mcp_coder.cli.parsers import add_check_parsers

        parser = HelpHintArgumentParser(prog="mcp-coder")
        subparsers = parser.add_subparsers(dest="command")
        add_check_parsers(subparsers)
        return parser.parse_args(["check", "branch-status", *cli_args])

    def test_wait_for_pr_flag_default(self) -> None:
        args = self._parse()
        assert args.wait_for_pr is False

    def test_wait_for_pr_flag_set(self) -> None:
        args = self._parse("--wait-for-pr")
        assert args.wait_for_pr is True

    def test_pr_timeout_default(self) -> None:
        args = self._parse()
        assert args.pr_timeout == 600

    def test_pr_timeout_custom(self) -> None:
        args = self._parse("--pr-timeout", "300")
        assert args.pr_timeout == 300

    def test_pr_timeout_negative_rejected(self) -> None:
        with pytest.raises(SystemExit):
            self._parse("--pr-timeout", "-1")


# ---------------------------------------------------------------------------
# has_remote_tracking_branch helper tests
# ---------------------------------------------------------------------------


class TestHasRemoteTrackingBranch:
    """Tests for has_remote_tracking_branch utility."""

    @patch("mcp_workspace.git_operations.branch_queries.safe_repo_context")
    @patch("mcp_workspace.git_operations.branch_queries.is_git_repository")
    def test_has_remote_tracking_branch_true(
        self, mock_is_git: Mock, mock_ctx: Mock
    ) -> None:
        from mcp_coder.mcp_workspace_git import has_remote_tracking_branch

        mock_is_git.return_value = True
        mock_repo = Mock()
        mock_branch = Mock()
        mock_branch.tracking_branch.return_value = Mock()  # non-None = has tracking
        mock_repo.active_branch = mock_branch
        mock_ctx.return_value.__enter__ = Mock(return_value=mock_repo)
        mock_ctx.return_value.__exit__ = Mock(return_value=False)

        assert has_remote_tracking_branch(Path("/test")) is True

    @patch("mcp_workspace.git_operations.branch_queries.safe_repo_context")
    @patch("mcp_workspace.git_operations.branch_queries.is_git_repository")
    def test_has_remote_tracking_branch_false(
        self, mock_is_git: Mock, mock_ctx: Mock
    ) -> None:
        from mcp_coder.mcp_workspace_git import has_remote_tracking_branch

        mock_is_git.return_value = True
        mock_repo = Mock()
        mock_branch = Mock()
        mock_branch.tracking_branch.return_value = None  # None = no tracking
        mock_repo.active_branch = mock_branch
        mock_ctx.return_value.__enter__ = Mock(return_value=mock_repo)
        mock_ctx.return_value.__exit__ = Mock(return_value=False)

        assert has_remote_tracking_branch(Path("/test")) is False


# ---------------------------------------------------------------------------
# Remote tracking guard tests
# ---------------------------------------------------------------------------


class TestRemoteTrackingGuard:
    """Tests for the remote tracking branch guard in PR waiting."""

    @patch("mcp_coder.cli.commands.check_branch_status.get_github_token")
    @patch("mcp_coder.cli.commands.check_branch_status.resolve_project_dir")
    @patch("mcp_coder.cli.commands.check_branch_status.has_remote_tracking_branch")
    @patch("mcp_coder.cli.commands.check_branch_status.get_current_branch_name")
    def test_wait_for_pr_no_remote_tracking(
        self,
        mock_branch: Mock,
        mock_has_remote: Mock,
        mock_resolve: Mock,
        mock_token: Mock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """No upstream → exit code 2, error message."""
        mock_resolve.return_value = Path("/test/project")
        mock_branch.return_value = "feature/xyz"
        mock_has_remote.return_value = False
        # Token present → guard stays open; test exercises the remote-tracking guard.
        mock_token.return_value = "ghp_dummy"

        args = _make_base_args(wait_for_pr=True)
        with caplog.at_level(logging.DEBUG):
            result = execute_check_branch_status(args)

        assert result == 2
        assert any(
            "no remote tracking branch" in r.message.lower() for r in caplog.records
        )


# ---------------------------------------------------------------------------
# _pr_wait_outcome
# ---------------------------------------------------------------------------


class TestPrWaitOutcome:
    """The PR poll result maps to continue / 1 / 2 with one log line."""

    def test_pr_found_continues(self, caplog: pytest.LogCaptureFixture) -> None:
        with caplog.at_level(logging.DEBUG):
            code = _pr_wait_outcome(_pr_result(True), "feature/xyz", 600)

        assert code is None
        assert any("PR #42 found" in r.getMessage() for r in caplog.records)

    def test_lookup_failed_returns_2(self) -> None:
        assert _pr_wait_outcome(_pr_result(None), "feature/xyz", 600) == 2

    def test_not_on_origin_returns_2(self, caplog: pytest.LogCaptureFixture) -> None:
        with caplog.at_level(logging.DEBUG):
            code = _pr_wait_outcome(
                _pr_result(False, wait_context=None), "feature/xyz", 600
            )

        assert code == 2
        assert any("Push first" in r.getMessage() for r in caplog.records)

    def test_no_pr_by_timeout_returns_1(self, caplog: pytest.LogCaptureFixture) -> None:
        with caplog.at_level(logging.DEBUG):
            code = _pr_wait_outcome(_pr_result(False), "feature/xyz", 600)

        assert code == 1
        assert any("No PR found" in r.getMessage() for r in caplog.records)


# ---------------------------------------------------------------------------
# execute_check_branch_status with --wait-for-pr
# ---------------------------------------------------------------------------


@patch(f"{_MODULE}.collect_branch_status")
@patch(f"{_MODULE}.get_github_token", return_value="ghp_dummy")
@patch(f"{_MODULE}.has_remote_tracking_branch", return_value=True)
@patch(f"{_MODULE}.get_current_branch_name", return_value="feature/xyz")
@patch(f"{_MODULE}.resolve_project_dir", return_value=Path("/test/project"))
class TestExecuteWaitForPr:
    """--wait-for-pr goes through the poller; its report is reused."""

    def test_pr_found_reuses_report(
        self,
        _mock_resolve: Mock,
        _mock_branch: Mock,
        _mock_has_remote: Mock,
        _mock_token: Mock,
        mock_collect: Mock,
    ) -> None:
        pr_poll = _pr_result(True)
        with (
            patch(
                f"{_MODULE}.poll_branch_status",
                new_callable=AsyncMock,
                return_value=pr_poll,
            ) as mock_poll,
            patch.object(
                BranchStatusReport,
                "format_for_human",
                autospec=True,
                return_value="OUT",
            ) as mock_fmt,
        ):
            code = execute_check_branch_status(_make_base_args(wait_for_pr=True))

        assert code == 0
        mock_poll.assert_awaited_once()
        assert mock_poll.await_args is not None
        assert mock_poll.await_args.kwargs == {"pr_timeout": 600, "ci_timeout": 0}
        mock_collect.assert_not_called()
        assert mock_fmt.call_args.args[0] is pr_poll.report
        assert mock_fmt.call_args.kwargs == {"fail_on_reviews": False}

    def test_pr_found_without_wait_context_recollects_report(
        self,
        _mock_resolve: Mock,
        _mock_branch: Mock,
        _mock_has_remote: Mock,
        _mock_token: Mock,
        mock_collect: Mock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        skip_msg = "Push branch to remote before waiting for PR or CI"
        pr_fields: dict[str, object] = {
            "pr_found": True,
            "pr_number": 42,
            "pr_url": "https://github.com/org/repo/pull/42",
        }
        skipped = _make_report(
            recommendations=[skip_msg, "Ready to merge"], **pr_fields
        )
        clean = _make_report(recommendations=["Ready to merge"], **pr_fields)
        mock_collect.return_value = clean
        with patch(
            f"{_MODULE}.poll_branch_status",
            new_callable=AsyncMock,
            return_value=BranchStatusPollResult(skipped, None),
        ) as mock_poll:
            code = execute_check_branch_status(
                _make_base_args(wait_for_pr=True, ci_timeout=0)
            )

        assert code == 0
        mock_poll.assert_awaited_once()
        mock_collect.assert_called_once()
        out = capsys.readouterr().out
        assert skip_msg not in out
        assert "- Ready to merge" in out

    def test_no_pr_returns_1_without_report(
        self,
        _mock_resolve: Mock,
        _mock_branch: Mock,
        _mock_has_remote: Mock,
        _mock_token: Mock,
        _mock_collect: Mock,
    ) -> None:
        with (
            patch(
                f"{_MODULE}.poll_branch_status",
                new_callable=AsyncMock,
                return_value=_pr_result(False),
            ),
            patch.object(
                BranchStatusReport, "format_for_human", autospec=True
            ) as mock_fmt,
            patch.object(
                BranchStatusReport, "format_for_llm", autospec=True
            ) as mock_llm,
        ):
            code = execute_check_branch_status(_make_base_args(wait_for_pr=True))

        assert code == 1
        mock_fmt.assert_not_called()
        mock_llm.assert_not_called()

    def test_lookup_failed_returns_2(
        self,
        _mock_resolve: Mock,
        _mock_branch: Mock,
        _mock_has_remote: Mock,
        _mock_token: Mock,
        _mock_collect: Mock,
    ) -> None:
        with patch(
            f"{_MODULE}.poll_branch_status",
            new_callable=AsyncMock,
            return_value=_pr_result(None),
        ):
            code = execute_check_branch_status(_make_base_args(wait_for_pr=True))

        assert code == 2

    def test_not_on_origin_returns_2(
        self,
        _mock_resolve: Mock,
        _mock_branch: Mock,
        _mock_has_remote: Mock,
        _mock_token: Mock,
        _mock_collect: Mock,
    ) -> None:
        with patch(
            f"{_MODULE}.poll_branch_status",
            new_callable=AsyncMock,
            return_value=_pr_result(False, wait_context=None),
        ):
            code = execute_check_branch_status(_make_base_args(wait_for_pr=True))

        assert code == 2

    def test_zero_pr_timeout_returns_1_without_polling(
        self,
        _mock_resolve: Mock,
        _mock_branch: Mock,
        _mock_has_remote: Mock,
        _mock_token: Mock,
        _mock_collect: Mock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        with (
            patch(f"{_MODULE}.poll_branch_status", new_callable=AsyncMock) as mock_poll,
            caplog.at_level(logging.DEBUG),
        ):
            code = execute_check_branch_status(
                _make_base_args(wait_for_pr=True, pr_timeout=0)
            )

        assert code == 1
        mock_poll.assert_not_awaited()
        assert any("No PR found" in r.getMessage() for r in caplog.records)

    def test_pr_then_ci_wait_awaits_twice(
        self,
        _mock_resolve: Mock,
        _mock_branch: Mock,
        _mock_has_remote: Mock,
        _mock_token: Mock,
        mock_collect: Mock,
    ) -> None:
        ci_ctx = WaitContext(ci_elapsed=90.0, ci_timeout=180)
        ci_poll = BranchStatusPollResult(_make_report(), ci_ctx)
        with (
            patch(
                f"{_MODULE}.poll_branch_status",
                new_callable=AsyncMock,
                side_effect=[_pr_result(True), ci_poll],
            ) as mock_poll,
            patch(f"{_MODULE}._ci_heartbeat", new_callable=AsyncMock),
            patch.object(
                BranchStatusReport,
                "format_for_human",
                autospec=True,
                return_value="OUT",
            ) as mock_fmt,
        ):
            code = execute_check_branch_status(
                _make_base_args(wait_for_pr=True, ci_timeout=180)
            )

        assert code == 0
        assert mock_poll.await_count == 2
        first, second = mock_poll.await_args_list
        assert first.kwargs == {"pr_timeout": 600, "ci_timeout": 0}
        assert second.kwargs == {"ci_timeout": 180, "pr_timeout": 0}
        mock_collect.assert_not_called()
        assert mock_fmt.call_args.args[0] is ci_poll.report
        assert mock_fmt.call_args.kwargs == {
            "fail_on_reviews": False,
            "wait_context": ci_ctx,
        }


# ---------------------------------------------------------------------------
# CI pending hint tests
# ---------------------------------------------------------------------------


class TestCIPendingHint:
    """Tests for the CI pending hint after report display."""

    @patch("mcp_coder.cli.commands.check_branch_status.get_current_branch_name")
    @patch("mcp_coder.cli.commands.check_branch_status.resolve_project_dir")
    @patch("mcp_coder.cli.commands.check_branch_status.collect_branch_status")
    def test_ci_pending_hint_when_timeout_zero(
        self,
        mock_collect: Mock,
        mock_resolve: Mock,
        mock_branch: Mock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """CI pending + ci_timeout=0 → hint logged."""
        mock_resolve.return_value = Path("/test/project")
        mock_branch.return_value = "feature/xyz"
        mock_collect.return_value = _make_report(
            ci_status=CIStatus.PENDING,
            recommendations=["Wait for CI to complete"],
        )

        args = _make_base_args(ci_timeout=0)
        with caplog.at_level(logging.DEBUG):
            result = execute_check_branch_status(args)

        assert result == 0
        assert any(
            "CI pending. Use --ci-timeout to wait for completion." in r.message
            for r in caplog.records
        )

    @patch("mcp_coder.cli.commands.check_branch_status.get_github_token")
    @patch("mcp_coder.cli.commands.check_branch_status.get_current_branch_name")
    @patch("mcp_coder.cli.commands.check_branch_status.resolve_project_dir")
    def test_no_ci_hint_when_timeout_nonzero(
        self,
        mock_resolve: Mock,
        mock_branch: Mock,
        mock_token: Mock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """CI pending + ci_timeout>0 → no hint."""
        mock_resolve.return_value = Path("/test/project")
        mock_branch.return_value = "feature/xyz"
        mock_token.return_value = "ghp_dummy"
        pending = BranchStatusPollResult(_make_report(ci_status=CIStatus.PENDING), None)

        with (
            patch(
                f"{_MODULE}.poll_branch_status",
                new_callable=AsyncMock,
                return_value=pending,
            ),
            patch(f"{_MODULE}._ci_heartbeat", new_callable=AsyncMock),
            caplog.at_level(logging.DEBUG),
        ):
            args = _make_base_args(ci_timeout=180)
            execute_check_branch_status(args)

        assert not any(
            "CI pending. Use --ci-timeout to wait for completion." in r.message
            for r in caplog.records
        )

    @patch("mcp_coder.cli.commands.check_branch_status.get_current_branch_name")
    @patch("mcp_coder.cli.commands.check_branch_status.resolve_project_dir")
    @patch("mcp_coder.cli.commands.check_branch_status.collect_branch_status")
    def test_no_ci_hint_when_ci_passed(
        self,
        mock_collect: Mock,
        mock_resolve: Mock,
        mock_branch: Mock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """CI passed + ci_timeout=0 → no hint."""
        mock_resolve.return_value = Path("/test/project")
        mock_branch.return_value = "feature/xyz"
        mock_collect.return_value = _make_report(ci_status=CIStatus.PASSED)

        args = _make_base_args(ci_timeout=0)
        with caplog.at_level(logging.DEBUG):
            execute_check_branch_status(args)

        assert not any(
            "CI pending. Use --ci-timeout to wait for completion." in r.message
            for r in caplog.records
        )


# ---------------------------------------------------------------------------
# Existing behaviour preservation
# ---------------------------------------------------------------------------


class TestNoPRWaitingSkipsPolling:
    """Verify that wait_for_pr=False preserves existing behaviour."""

    @patch("mcp_coder.cli.commands.check_branch_status.get_current_branch_name")
    @patch("mcp_coder.cli.commands.check_branch_status.resolve_project_dir")
    @patch("mcp_coder.cli.commands.check_branch_status.collect_branch_status")
    def test_no_wait_for_pr_skips_polling(
        self,
        mock_collect: Mock,
        mock_resolve: Mock,
        mock_branch: Mock,
    ) -> None:
        """wait_for_pr=False → poller not awaited, normal flow."""
        mock_resolve.return_value = Path("/test/project")
        mock_branch.return_value = "feature/xyz"
        report = _make_report()
        mock_collect.return_value = report

        args = _make_base_args(wait_for_pr=False)

        with patch(
            f"{_MODULE}.poll_branch_status", new_callable=AsyncMock
        ) as mock_poll:
            result = execute_check_branch_status(args)

        assert result == 0
        mock_poll.assert_not_awaited()


# ---------------------------------------------------------------------------
# Formatter wiring: flag threaded, report not enriched
# ---------------------------------------------------------------------------


class TestReportFormatterWiring:
    """The report flows unenriched into the formatter, with the review flag."""

    @patch("mcp_coder.cli.commands.check_branch_status.get_current_branch_name")
    @patch("mcp_coder.cli.commands.check_branch_status.resolve_project_dir")
    @patch("mcp_coder.cli.commands.check_branch_status.collect_branch_status")
    def test_formatter_gets_flag_and_unenriched_report(
        self,
        mock_collect: Mock,
        mock_resolve: Mock,
        mock_branch: Mock,
    ) -> None:
        """format_for_human receives fail_on_reviews and the exact mocked report.

        The dropped replace() enrichment means the report object passed to the
        formatter is the very one collect_branch_status returned — not a copy.
        """
        mock_resolve.return_value = Path("/test/project")
        mock_branch.return_value = "feature/xyz"
        report = _make_report(pr_found=True, pr_number=999, pr_url="u")
        mock_collect.return_value = report

        with patch.object(
            BranchStatusReport,
            "format_for_human",
            autospec=True,
            return_value="OUT",
        ) as mock_fmt:
            args = _make_base_args(fail_on_reviews=True)
            result = execute_check_branch_status(args)

        assert result == 0
        mock_fmt.assert_called_once()
        assert mock_fmt.call_args.args[0] is report  # no replace() copy
        assert mock_fmt.call_args.kwargs == {"fail_on_reviews": True}
