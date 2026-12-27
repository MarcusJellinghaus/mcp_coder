"""Tests for the final check gate in run_implement_workflow."""

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.workflow_steps.constants import BLOCKED_FILE
from mcp_coder.workflow_steps.rebase import RebaseOutcome
from mcp_coder.workflows.implement.check_loop import MAX_FIX_TURNS, CheckOutcome
from mcp_coder.workflows.implement.core import run_implement_workflow
from mcp_coder.workflows.implement.task_processing import TaskOutcome

from .conftest import comment_fields, comment_reason, reported

_STEPS = "mcp_coder.workflows.implement.steps"
_STAGE = "Final checks"
_SAVED = "pushed abc1234"


@dataclass
class _Mocks:
    """Patched collaborators of run_implement_workflow."""

    check: MagicMock
    ci: MagicMock
    fail: MagicMock
    formatters: MagicMock
    finalisation: MagicMock
    process: MagicMock


@pytest.fixture(name="mocks")
def _mocks_fixture(failure_handler: MagicMock) -> Iterator[_Mocks]:
    """One completed task, then the final check; everything else succeeds."""
    with (
        patch(f"{_STEPS}.check_git_clean", return_value=True),
        patch(f"{_STEPS}.check_main_branch", return_value=True),
        patch(f"{_STEPS}.check_prerequisites", return_value=True),
        patch(f"{_STEPS}.attempt_rebase_and_push", return_value=RebaseOutcome("ok")),
        patch(
            "mcp_coder.workflow_steps.commit.check_formatter_config",
            return_value=None,
        ),
        patch(f"{_STEPS}.prepare_task_tracker"),
        patch(f"{_STEPS}.log_progress_summary"),
        patch(f"{_STEPS}.count_tracker_tasks", return_value=0),
        patch(
            f"{_STEPS}.process_task_with_retry",
            side_effect=[
                TaskOutcome(True, "completed"),
                TaskOutcome(False, "no_tasks"),
            ],
        ) as process,
        patch(f"{_STEPS}.prepare_llm_environment", return_value={}),
        patch(f"{_STEPS}.check_and_fix", return_value=CheckOutcome("clean")) as check,
        patch(f"{_STEPS}.rescue_commit", return_value="pushed abc1234"),
        patch(f"{_STEPS}.run_formatters", return_value=True) as formatters,
        patch(
            f"{_STEPS}.get_full_status",
            return_value={"staged": [], "modified": [], "untracked": []},
        ),
        patch(f"{_STEPS}.run_finalisation", return_value=True) as finalisation,
        patch(f"{_STEPS}.get_current_branch_name", return_value="feat"),
        patch(f"{_STEPS}.check_and_fix_ci", return_value=True) as ci,
        patch(
            "mcp_coder.workflows.implement.definition.get_diff_stat", return_value=""
        ),
    ):
        yield _Mocks(check, ci, failure_handler, formatters, finalisation, process)


def _failure(mocks: _Mocks) -> tuple[str, str, str, str | None]:
    """Return (reason, stage, message, work_saved) of the single reported failure."""
    mocks.fail.assert_called_once()
    failure, comment = reported(mocks.fail)
    return (
        comment_reason(comment),
        failure.stage,
        failure.message,
        comment_fields(comment).get("Work saved"),
    )


class TestFinalCheckGate:
    """A non-clean final check fails the workflow."""

    def test_clean_continues(self, mocks: _Mocks, tmp_path: Path) -> None:
        """A clean check formats and moves on to finalisation."""
        assert run_implement_workflow(tmp_path, "claude") == 0

        mocks.fail.assert_not_called()
        mocks.formatters.assert_called_once()
        mocks.finalisation.assert_called_once()
        assert mocks.check.call_args.kwargs["entry"] == "implement_final"

    def test_cap_is_checks_exhausted(self, mocks: _Mocks, tmp_path: Path) -> None:
        """Findings at the cap fail as checks_exhausted, with the detail."""
        detail = f"fix.check: findings remain after {MAX_FIX_TURNS} fix turns"
        mocks.check.return_value = CheckOutcome("cap", detail)

        assert run_implement_workflow(tmp_path, "claude") == 1

        reason, stage, message, work_saved = _failure(mocks)
        assert reason == "checks_exhausted"
        assert stage == _STAGE
        assert message == detail
        assert work_saved == _SAVED
        mocks.formatters.assert_not_called()
        mocks.finalisation.assert_not_called()

    def test_early_cap_message_keeps_real_turn_count(
        self, mocks: _Mocks, tmp_path: Path
    ) -> None:
        """A cap before the third fix turn does not claim three fix turns."""
        detail = "fix.check: no usable fragment after 0 fix turns"
        mocks.check.return_value = CheckOutcome("cap", detail)

        assert run_implement_workflow(tmp_path, "claude") == 1

        reason, _stage, message, work_saved = _failure(mocks)
        assert reason == "checks_exhausted"
        assert message == detail
        assert work_saved == _SAVED
        assert f"after {MAX_FIX_TURNS} fix turns" not in message

    def test_error_is_check_error_with_detail(
        self, mocks: _Mocks, tmp_path: Path
    ) -> None:
        """A config or tool error fails as check_error; the detail is the message."""
        mocks.check.return_value = CheckOutcome("error", "bad toolkit config")

        assert run_implement_workflow(tmp_path, "claude") == 1

        assert _failure(mocks) == (
            "check_error",
            _STAGE,
            "bad toolkit config",
            _SAVED,
        )
        mocks.finalisation.assert_not_called()

    def test_blocked(self, mocks: _Mocks, tmp_path: Path) -> None:
        """A blocked fix turn fails as blocked with the marker text."""
        mocks.check.return_value = CheckOutcome("blocked", "cannot fix")

        assert run_implement_workflow(tmp_path, "claude") == 1

        assert _failure(mocks) == ("blocked", _STAGE, "cannot fix", _SAVED)

    def test_marker_after_clean_is_blocked(self, mocks: _Mocks, tmp_path: Path) -> None:
        """A marker read in the finally turns a clean result into blocked."""

        def _writes_marker(*_args: Any, **_kwargs: Any) -> CheckOutcome:
            (tmp_path / "pr_info").mkdir(exist_ok=True)
            (tmp_path / BLOCKED_FILE).write_text("gave up", encoding="utf-8")
            return CheckOutcome("clean")

        mocks.check.side_effect = _writes_marker

        assert run_implement_workflow(tmp_path, "claude") == 1

        assert _failure(mocks) == ("blocked", _STAGE, "gave up", _SAVED)
        assert not (tmp_path / BLOCKED_FILE).exists()
        mocks.formatters.assert_not_called()

    @pytest.mark.parametrize("status", ["timeout", "mcp_unavailable"])
    def test_llm_failures_keep_reason_and_marker(
        self, mocks: _Mocks, tmp_path: Path, status: Any
    ) -> None:
        """Typed LLM failures keep their reason; the marker text is appended."""
        mocks.check.return_value = CheckOutcome(status, "server hung")

        assert run_implement_workflow(tmp_path, "claude") == 1

        reason, stage, message, work_saved = _failure(mocks)
        assert reason == status
        assert stage == _STAGE
        assert message.startswith("LLM failure during final checks")
        assert "server hung" in message
        assert work_saved == _SAVED


class TestFinalCheckWithoutCompletedTasks:
    """A re-run that finds every task ticked still runs the final check."""

    def test_runs_final_check(self, mocks: _Mocks, tmp_path: Path) -> None:
        """no_tasks on the first round still calls the implement_final check."""
        mocks.process.side_effect = None
        mocks.process.return_value = TaskOutcome(False, "no_tasks")

        assert run_implement_workflow(tmp_path, "claude") == 0

        mocks.check.assert_called_once()
        assert mocks.check.call_args.kwargs["entry"] == "implement_final"
        mocks.fail.assert_not_called()

    def test_cap_is_checks_exhausted(self, mocks: _Mocks, tmp_path: Path) -> None:
        """Findings at the cap fail the re-run as checks_exhausted."""
        mocks.process.side_effect = None
        mocks.process.return_value = TaskOutcome(False, "no_tasks")
        mocks.check.return_value = CheckOutcome("cap", "fix.check: 2 left")

        assert run_implement_workflow(tmp_path, "claude") == 1

        reason, stage, _message, _work_saved = _failure(mocks)
        assert reason == "checks_exhausted"
        assert stage == _STAGE
        mocks.finalisation.assert_not_called()


class TestFinalisationFailure:
    """A failed finalisation fails the run instead of ending as success."""

    def test_failure_aborts_run(self, mocks: _Mocks, tmp_path: Path) -> None:
        """implementing_failed and a comment; no CI check, no success label."""
        mocks.finalisation.return_value = False

        with patch("mcp_coder.workflow_utils.runtime.apply_final_label") as final_label:
            result = run_implement_workflow(
                tmp_path,
                "claude",
                update_issue_labels=True,
                post_issue_comments=True,
            )

        assert result == 1
        mocks.fail.assert_called_once()
        failure, comment = reported(mocks.fail)
        assert failure.category == "implementing_failed"
        assert failure.stage == "Finalisation"
        assert comment
        assert comment_reason(comment) == "general"
        assert mocks.fail.call_args.kwargs["update_issue_labels"] is True
        mocks.ci.assert_not_called()
        final_label.assert_not_called()
