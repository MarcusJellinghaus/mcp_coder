"""Tests for check_branch_status auto-fixes functionality."""

import logging
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

import pytest
from mcp_workspace.workflows.task_tracker import TaskTrackerStatus

from mcp_coder.checks.branch_status import BranchStatusReport, CIStatus
from mcp_coder.workflow_steps import commit
from mcp_coder.workflow_steps.constants import CI_MAX_FIX_ATTEMPTS
from tests.ci_fix_drive import patch_ci_fix_externals

# The CI fix drive reaches the real workflow_steps.ci.run_formatters.
pytestmark = pytest.mark.real_formatters


@pytest.fixture
def failed_ci_report() -> BranchStatusReport:
    """Create a BranchStatusReport with failed CI for testing."""
    return BranchStatusReport(
        branch_name="feature/test-branch",
        base_branch="main",
        ci_status=CIStatus.FAILED,
        ci_details="Test failure: AssertionError in test_example",
        rebase_needed=False,
        rebase_reason="Branch is up to date with main",
        tasks_status=TaskTrackerStatus.COMPLETE,
        tasks_reason="All tasks complete",
        tasks_is_blocking=False,
        current_github_label="status-implementation",
        recommendations=[
            "Fix CI failures before proceeding",
            "Check CI error details above",
        ],
    )


@pytest.fixture
def sample_report() -> BranchStatusReport:
    """Create a sample BranchStatusReport for testing."""
    return BranchStatusReport(
        branch_name="feature/test-branch",
        base_branch="main",
        ci_status=CIStatus.PASSED,
        ci_details=None,
        rebase_needed=False,
        rebase_reason="Branch is up to date with main",
        tasks_status=TaskTrackerStatus.COMPLETE,
        tasks_reason="All tasks complete",
        tasks_is_blocking=False,
        current_github_label="status-implementation",
        recommendations=["Branch is ready for next workflow step"],
    )


class TestRunAutoFixes:
    """Tests for _run_auto_fixes function."""

    @patch("mcp_coder.cli.commands.check_branch_status.get_current_branch_name")
    @patch("mcp_coder.cli.commands.check_branch_status.check_and_fix_ci")
    def test_run_auto_fixes_ci_only_success(
        self,
        mock_check_ci: Mock,
        mock_get_branch: Mock,
        failed_ci_report: BranchStatusReport,
    ) -> None:
        """Test auto-fixes that only handles CI failures."""
        from mcp_coder.cli.commands.check_branch_status import _run_auto_fixes

        # Setup mocks
        project_dir = Path("/test/project")
        mock_get_branch.return_value = "feature/test-branch"
        mock_check_ci.return_value = True  # Success

        result = _run_auto_fixes(project_dir, failed_ci_report, "claude", None)

        assert result is True
        mock_check_ci.assert_called_once_with(
            project_dir,
            "feature/test-branch",
            "claude",
            None,
            None,
            max_fix_attempts=CI_MAX_FIX_ATTEMPTS,
        )

    @patch("mcp_coder.cli.commands.check_branch_status.get_current_branch_name")
    @patch("mcp_coder.cli.commands.check_branch_status.check_and_fix_ci")
    def test_run_auto_fixes_ci_failure(
        self,
        mock_check_ci: Mock,
        mock_get_branch: Mock,
        failed_ci_report: BranchStatusReport,
    ) -> None:
        """Test auto-fixes when CI fix fails."""
        from mcp_coder.cli.commands.check_branch_status import _run_auto_fixes

        # Setup mocks
        project_dir = Path("/test/project")
        mock_get_branch.return_value = "feature/test-branch"
        mock_check_ci.return_value = False  # Failure

        result = _run_auto_fixes(project_dir, failed_ci_report, "claude", None)

        assert result is False
        mock_check_ci.assert_called_once()

    def test_run_auto_fixes_no_fixes_needed(
        self, sample_report: BranchStatusReport
    ) -> None:
        """Test auto-fixes when no fixes are needed."""
        from mcp_coder.cli.commands.check_branch_status import _run_auto_fixes

        project_dir = Path("/test/project")

        result = _run_auto_fixes(project_dir, sample_report, "claude", None, None)

        assert result is True  # Success when no fixes needed

    @patch("mcp_coder.cli.commands.check_branch_status.get_current_branch_name")
    @patch("mcp_coder.cli.commands.check_branch_status.check_and_fix_ci")
    def test_run_auto_fixes_exception_handling(
        self,
        mock_check_ci: Mock,
        mock_get_branch: Mock,
        failed_ci_report: BranchStatusReport,
    ) -> None:
        """Test auto-fixes with exception during CI fix."""
        from mcp_coder.cli.commands.check_branch_status import _run_auto_fixes

        # Setup mocks
        project_dir = Path("/test/project")
        mock_get_branch.return_value = "feature/test-branch"
        mock_check_ci.side_effect = Exception("Unexpected CI error")

        result = _run_auto_fixes(project_dir, failed_ci_report, "claude", None)

        assert result is False

    @patch("mcp_coder.cli.commands.check_branch_status.check_and_fix_ci")
    @patch("mcp_coder.cli.commands.check_branch_status.check_formatter_config")
    def test_run_auto_fixes_formatter_config_error(
        self,
        mock_check_formatter: Mock,
        mock_check_ci: Mock,
        failed_ci_report: BranchStatusReport,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Unresolvable formatter → False, error logged, no CI fix."""
        from mcp_coder.cli.commands.check_branch_status import _run_auto_fixes

        project_dir = Path("/test/project")
        mock_check_formatter.return_value = "No formatter declared: X"

        with caplog.at_level(logging.ERROR):
            result = _run_auto_fixes(project_dir, failed_ci_report, "claude", None)

        assert result is False
        mock_check_formatter.assert_called_once_with(project_dir, warn_legacy_key=True)
        assert any(
            r.levelno == logging.ERROR and r.getMessage() == "No formatter declared: X"
            for r in caplog.records
        )
        mock_check_ci.assert_not_called()

    @patch("mcp_coder.cli.commands.check_branch_status.check_formatter_config")
    def test_run_auto_fixes_ci_not_failed_skips_formatter_check(
        self, mock_check_formatter: Mock, sample_report: BranchStatusReport
    ) -> None:
        """CI not failed → formatter config is not checked."""
        from mcp_coder.cli.commands.check_branch_status import _run_auto_fixes

        result = _run_auto_fixes(Path("/test/project"), sample_report, "claude", None)

        assert result is True
        mock_check_formatter.assert_not_called()

    @pytest.mark.parametrize("fix_attempts", [1, 3])
    @patch("mcp_coder.cli.commands.check_branch_status.get_current_branch_name")
    @patch("mcp_coder.cli.commands.check_branch_status.check_and_fix_ci")
    def test_run_auto_fixes_push_rejected_stops_without_retry(
        self,
        mock_check_ci: Mock,
        mock_get_branch: Mock,
        fix_attempts: int,
        failed_ci_report: BranchStatusReport,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Rejected push → False, one call, error and next step logged."""
        from mcp_coder.cli.commands.check_branch_status import _run_auto_fixes

        mock_get_branch.return_value = "feature/test-branch"
        mock_check_ci.side_effect = commit.PushRejectedError("branch moved text")

        with caplog.at_level(logging.ERROR):
            result = _run_auto_fixes(
                Path("/test/project"),
                failed_ci_report,
                "claude",
                None,
                fix_attempts=fix_attempts,
            )

        assert result is False
        mock_check_ci.assert_called_once()
        assert mock_check_ci.call_args.kwargs["max_fix_attempts"] == fix_attempts
        assert "branch moved text" in caplog.text
        assert commit.BRANCH_MOVED_NEXT_STEP in caplog.text


def test_auto_fix_format_code_false_skips_formatter(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    failed_ci_report: BranchStatusReport,
) -> None:
    """``format_code = false`` → ``--fix`` commits without calling the formatter."""
    from mcp_coder.cli.commands.check_branch_status import _run_auto_fixes

    (tmp_path / "pyproject.toml").write_text(
        "[tool.mcp-coder]\nformat_code = false\n", encoding="utf-8"
    )
    commit_changes = patch_ci_fix_externals(monkeypatch)
    wrapper = MagicMock(return_value=[])
    monkeypatch.setattr(commit, "run_binding", wrapper)

    with patch(
        "mcp_coder.cli.commands.check_branch_status.get_current_branch_name",
        return_value="feature/test-branch",
    ):
        result = _run_auto_fixes(tmp_path, failed_ci_report, "claude", None)

    assert result is True
    commit_changes.assert_called_once()
    wrapper.assert_not_called()
