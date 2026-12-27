"""Tests for the implement workflow steps after the task loop: checks to CI."""

import logging
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from mcp_coder.llm.interface import LLMAuthError, LLMTimeoutError
from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflow_steps.commit import BRANCH_MOVED_NEXT_STEP, PushRejectedError
from mcp_coder.workflow_utils.failure_handling import WorkflowAbort, exception_summary
from mcp_coder.workflow_utils.runtime import RunContext
from mcp_coder.workflows.implement.check_loop import CheckOutcome
from mcp_coder.workflows.implement.definition import IMPLEMENT
from mcp_coder.workflows.implement.steps import (
    check_ci,
    commit_check_fixes,
    final_checks_abort,
    finalise,
    format_after_checks,
    run_final_checks,
)

_STEPS = "mcp_coder.workflows.implement.steps"


def _run(tmp_path: Path) -> RunContext:
    return RunContext(
        project_dir=tmp_path,
        issue_number=None,
        provider="claude",
        mcp_config="mcp.json",
        settings_file="settings.json",
        update_issue_labels=False,
        post_issue_comments=False,
        start_time=0.0,
        definition=IMPLEMENT,
    )


def _status(files: list[str]) -> dict[str, list[str]]:
    return {"staged": [], "modified": files, "untracked": []}


class TestRunFinalChecks:
    """run_final_checks runs the implement_final binding and clears the marker."""

    def test_logs_step_and_returns_outcome(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        caplog.set_level(OUTPUT)
        with (
            patch(f"{_STEPS}.prepare_llm_environment", return_value={"A": "1"}),
            patch(
                f"{_STEPS}.check_and_fix", return_value=CheckOutcome("clean")
            ) as checks,
            patch(f"{_STEPS}.read_and_clear_blocked", return_value=None),
        ):
            outcome = run_final_checks(_run(tmp_path))
        assert outcome == CheckOutcome("clean")
        assert "Implement: final checks" in caplog.messages
        checks.assert_called_once_with(
            tmp_path,
            0,
            "claude",
            {"A": "1"},
            "mcp.json",
            "settings.json",
            entry="implement_final",
        )

    def test_clean_with_marker_is_blocked(self, tmp_path: Path) -> None:
        with (
            patch(f"{_STEPS}.prepare_llm_environment", return_value={}),
            patch(f"{_STEPS}.check_and_fix", return_value=CheckOutcome("clean")),
            patch(f"{_STEPS}.read_and_clear_blocked", return_value="stuck"),
        ):
            assert run_final_checks(_run(tmp_path)) == CheckOutcome("blocked", "stuck")

    def test_marker_ignored_when_not_clean(self, tmp_path: Path) -> None:
        with (
            patch(f"{_STEPS}.prepare_llm_environment", return_value={}),
            patch(
                f"{_STEPS}.check_and_fix", return_value=CheckOutcome("cap", "3 turns")
            ),
            patch(f"{_STEPS}.read_and_clear_blocked", return_value="stuck"),
        ):
            assert run_final_checks(_run(tmp_path)) == CheckOutcome("cap", "3 turns")

    def test_marker_cleared_when_checks_raise(self, tmp_path: Path) -> None:
        with (
            patch(f"{_STEPS}.prepare_llm_environment", return_value={}),
            patch(f"{_STEPS}.check_and_fix", side_effect=RuntimeError("boom")),
            patch(f"{_STEPS}.read_and_clear_blocked", return_value=None) as clear,
            pytest.raises(RuntimeError, match="boom"),
        ):
            run_final_checks(_run(tmp_path))
        clear.assert_called_once_with(tmp_path)


class TestFinalChecksAbort:
    """final_checks_abort maps every non-clean status to its abort."""

    @pytest.mark.parametrize(
        ("checks", "reason", "message"),
        [
            (CheckOutcome("cap", "2 turns"), "checks_exhausted", "2 turns"),
            (CheckOutcome("error", "tool missing"), "check_error", "tool missing"),
            (CheckOutcome("blocked", "stuck"), "blocked", "stuck"),
            (CheckOutcome("auth", "login expired"), "auth", "login expired"),
            (
                CheckOutcome("timeout", "late"),
                "timeout",
                "LLM failure during final checks (agent reported: late)",
            ),
            (
                CheckOutcome("mcp_unavailable"),
                "mcp_unavailable",
                "LLM failure during final checks",
            ),
        ],
    )
    def test_mapping(self, checks: CheckOutcome, reason: str, message: str) -> None:
        abort = final_checks_abort(checks)
        assert (abort.reason, abort.stage, abort.message) == (
            reason,
            "Final checks",
            message,
        )

    def test_blocked_logs_error(self, caplog: pytest.LogCaptureFixture) -> None:
        caplog.set_level(logging.DEBUG)
        final_checks_abort(CheckOutcome("blocked", "stuck"))
        errors = [r.getMessage() for r in caplog.records if r.levelno == logging.ERROR]
        assert errors == ["Implementation blocked: stuck"]


class TestFormatAfterChecks:
    """A formatter failure after the checks aborts the run."""

    def test_success(self, tmp_path: Path) -> None:
        with patch(f"{_STEPS}.run_formatters", return_value=True):
            format_after_checks(_run(tmp_path))

    def test_failure_aborts(self, tmp_path: Path) -> None:
        with (
            patch(f"{_STEPS}.run_formatters", return_value=False),
            pytest.raises(WorkflowAbort) as exc_info,
        ):
            format_after_checks(_run(tmp_path))
        abort = exc_info.value
        assert (abort.reason, abort.stage, abort.message) == (
            "general",
            "Post-implementation formatting",
            "Formatting failed after final checks",
        )


class TestCommitCheckFixes:
    """commit_check_fixes commits and pushes only when the tree changed."""

    def test_no_changes_skips_commit(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        caplog.set_level(logging.INFO)
        with (
            patch(f"{_STEPS}.get_full_status", return_value=_status([])),
            patch(f"{_STEPS}.commit_changes") as commit,
            patch(f"{_STEPS}.push_changes") as push,
        ):
            commit_check_fixes(_run(tmp_path))
        commit.assert_not_called()
        push.assert_not_called()
        assert "No changes from final checks - skipping commit" in caplog.messages

    def test_commit_and_push(self, tmp_path: Path) -> None:
        with (
            patch(f"{_STEPS}.get_full_status", return_value=_status(["a.py"])),
            patch(f"{_STEPS}.commit_changes", return_value=True) as commit,
            patch(f"{_STEPS}.push_changes", return_value=True) as push,
        ):
            commit_check_fixes(_run(tmp_path))
        commit.assert_called_once_with(
            tmp_path, "claude", mcp_config="mcp.json", settings_file="settings.json"
        )
        push.assert_called_once_with(tmp_path)

    @pytest.mark.parametrize(
        ("commit_ok", "message"),
        [
            (False, "Failed to commit final check fixes"),
            (True, "Failed to push final check fixes"),
        ],
    )
    def test_failure_aborts(
        self, tmp_path: Path, commit_ok: bool, message: str
    ) -> None:
        with (
            patch(f"{_STEPS}.get_full_status", return_value=_status(["a.py"])),
            patch(f"{_STEPS}.commit_changes", return_value=commit_ok),
            patch(f"{_STEPS}.push_changes", return_value=False),
            pytest.raises(WorkflowAbort) as exc_info,
        ):
            commit_check_fixes(_run(tmp_path))
        abort = exc_info.value
        assert (abort.reason, abort.stage, abort.message) == (
            "general",
            "Post-implementation commit",
            message,
        )


class TestFinalise:
    """finalise aborts on failure; auth maps to auth."""

    def test_failure_aborts(self, tmp_path: Path) -> None:
        with (
            patch(f"{_STEPS}.run_finalisation", return_value=False) as fin,
            pytest.raises(WorkflowAbort) as exc_info,
        ):
            finalise(_run(tmp_path))
        fin.assert_called_once_with(tmp_path, "claude", "mcp.json", "settings.json")
        abort = exc_info.value
        assert (abort.reason, abort.stage) == ("general", "Finalisation")
        assert "see the log" in abort.message

    def test_auth_aborts(self, tmp_path: Path) -> None:
        error = LLMAuthError("login expired")
        with (
            patch(f"{_STEPS}.run_finalisation", side_effect=error),
            pytest.raises(WorkflowAbort) as exc_info,
        ):
            finalise(_run(tmp_path))
        abort = exc_info.value
        assert (abort.reason, abort.stage, abort.message) == (
            "auth",
            "Finalisation",
            exception_summary(error),
        )

    def test_other_error_propagates(self, tmp_path: Path) -> None:
        with (
            patch(f"{_STEPS}.run_finalisation", side_effect=RuntimeError("boom")),
            pytest.raises(RuntimeError, match="boom"),
        ):
            finalise(_run(tmp_path))


class TestCheckCi:
    """check_ci maps the CI step's failures to aborts."""

    def test_no_branch_skips(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        caplog.set_level(logging.DEBUG)
        with (
            patch(f"{_STEPS}.get_current_branch_name", return_value=None),
            patch(f"{_STEPS}.check_and_fix_ci") as ci,
        ):
            check_ci(_run(tmp_path))
        ci.assert_not_called()
        errors = [r.getMessage() for r in caplog.records if r.levelno == logging.ERROR]
        assert errors == ["Could not determine current branch - skipping CI check"]
        assert "Implement: CI check" not in caplog.messages

    def test_success(self, tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
        caplog.set_level(OUTPUT)
        with (
            patch(f"{_STEPS}.get_current_branch_name", return_value="feat"),
            patch(f"{_STEPS}.check_and_fix_ci", return_value=True) as ci,
        ):
            check_ci(_run(tmp_path))
        assert "Implement: CI check" in caplog.messages
        ci.assert_called_once_with(
            project_dir=tmp_path,
            branch="feat",
            provider="claude",
            mcp_config="mcp.json",
            settings_file="settings.json",
            expected_sha=None,
        )

    def _abort(self, tmp_path: Path, **ci_kwargs: Any) -> WorkflowAbort:
        with (
            patch(f"{_STEPS}.get_current_branch_name", return_value="feat"),
            patch(f"{_STEPS}.check_and_fix_ci", **ci_kwargs),
            pytest.raises(WorkflowAbort) as exc_info,
        ):
            check_ci(_run(tmp_path))
        return exc_info.value

    def test_timeout(self, tmp_path: Path) -> None:
        abort = self._abort(tmp_path, side_effect=LLMTimeoutError("late"))
        assert (abort.reason, abort.stage, abort.message) == (
            "timeout",
            "CI pipeline analysis",
            "LLM failure during CI failure analysis",
        )

    def test_auth(self, tmp_path: Path) -> None:
        error = LLMAuthError("login expired")
        abort = self._abort(tmp_path, side_effect=error)
        assert (abort.reason, abort.stage, abort.message) == (
            "auth",
            "CI pipeline analysis",
            exception_summary(error),
        )

    def test_push_rejected(self, tmp_path: Path) -> None:
        abort = self._abort(tmp_path, side_effect=PushRejectedError("moved"))
        assert (abort.reason, abort.stage, abort.message) == (
            "branch_moved",
            "CI pipeline fix",
            "moved",
        )
        assert abort.next_step is None
        assert abort.fields == (
            ("Next step", f"{BRANCH_MOVED_NEXT_STEP} Then set `status-05:plan-ready`."),
        )

    def test_exhausted(self, tmp_path: Path) -> None:
        abort = self._abort(tmp_path, return_value=False)
        assert (abort.reason, abort.stage, abort.message) == (
            "ci_fix_exhausted",
            "CI pipeline fix",
            "CI check failed after maximum fix attempts",
        )

    def test_other_error_propagates(self, tmp_path: Path) -> None:
        with (
            patch(f"{_STEPS}.get_current_branch_name", return_value="feat"),
            patch(f"{_STEPS}.check_and_fix_ci", side_effect=RuntimeError("boom")),
            pytest.raises(RuntimeError, match="boom"),
        ):
            check_ci(_run(tmp_path))
