"""Tests for the rescue commit on check-stage aborts in run_implement_workflow."""

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.workflow_steps.rebase import RebaseOutcome
from mcp_coder.workflows.implement.check_loop import CheckOutcome
from mcp_coder.workflows.implement.core import run_implement_workflow
from mcp_coder.workflows.implement.task_processing import TaskOutcome

from .conftest import comment_fields, comment_reason, reported

_STEPS = "mcp_coder.workflows.implement.steps"


@dataclass
class _Mocks:
    """Patched collaborators of run_implement_workflow."""

    task: MagicMock
    check: MagicMock
    rescue: MagicMock
    handle: MagicMock


@pytest.fixture(name="mocks")
def _mocks_fixture(failure_handler: MagicMock) -> Iterator[_Mocks]:
    """One completed task, then the final check; everything else succeeds."""
    with (
        patch(f"{_STEPS}.check_git_clean", return_value=True),
        patch(f"{_STEPS}.check_main_branch", return_value=True),
        patch(f"{_STEPS}.check_prerequisites", return_value=True),
        patch(f"{_STEPS}._attempt_rebase_and_push", return_value=RebaseOutcome("ok")),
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
        ) as task,
        patch(f"{_STEPS}.prepare_llm_environment", return_value={}),
        patch(f"{_STEPS}.check_and_fix", return_value=CheckOutcome("clean")) as check,
        patch(f"{_STEPS}.rescue_commit", return_value="pushed abc1234") as rescue,
        patch(f"{_STEPS}.run_formatters", return_value=True),
        patch(
            f"{_STEPS}.get_full_status",
            return_value={"staged": [], "modified": [], "untracked": []},
        ),
        patch(f"{_STEPS}.run_finalisation", return_value=True),
        patch(f"{_STEPS}.get_current_branch_name", return_value="feat"),
        patch(f"{_STEPS}.check_and_fix_ci", return_value=True),
        patch(
            "mcp_coder.workflows.implement.definition.get_diff_stat", return_value=""
        ),
    ):
        yield _Mocks(task, check, rescue, failure_handler)


def _failure(mocks: _Mocks) -> tuple[str, str, str, str | None]:
    """Return (reason, stage, message, work_saved) of the single reported failure."""
    mocks.handle.assert_called_once()
    failure, comment = reported(mocks.handle)
    return (
        comment_reason(comment),
        failure.stage,
        failure.message,
        comment_fields(comment).get("Work saved"),
    )


_TASK_REASONS = [
    ("error", "general"),
    ("blocked", "blocked"),
    ("timeout", "timeout"),
    ("mcp_unavailable", "mcp_unavailable"),
]

# A check-stage `error` (tool timeout, missing tool, config error) is check_error
_CHECK_REASONS = [("error", "check_error"), *_TASK_REASONS[1:]]


class TestTaskCheckAbort:
    """Per-task outcomes are rescued only when they come from the check stage."""

    @pytest.mark.parametrize("task_reason,fail_reason", _CHECK_REASONS)
    def test_check_abort_is_rescued(
        self, mocks: _Mocks, tmp_path: Path, task_reason: str, fail_reason: str
    ) -> None:
        """A check-stage abort commits first; an `error` becomes check_error."""
        mocks.task.side_effect = [
            TaskOutcome(False, task_reason, "detail", checks_failed=True)
        ]

        assert run_implement_workflow(tmp_path, "claude") == 1

        mocks.rescue.assert_called_once_with(tmp_path, fail_reason)
        reason, stage, message, work_saved = _failure(mocks)
        assert reason == fail_reason
        assert stage == "Task implementation"
        assert "detail" in message
        assert "rescue commit" not in message
        assert work_saved == "pushed abc1234"
        mocks.check.assert_not_called()

    @pytest.mark.parametrize("task_reason,fail_reason", _TASK_REASONS)
    def test_other_aborts_are_not_rescued(
        self, mocks: _Mocks, tmp_path: Path, task_reason: str, fail_reason: str
    ) -> None:
        """Exits from the main LLM call commit nothing."""
        mocks.task.side_effect = [TaskOutcome(False, task_reason, "detail")]

        assert run_implement_workflow(tmp_path, "claude") == 1

        mocks.rescue.assert_not_called()
        reason, _, _, work_saved = _failure(mocks)
        assert reason == fail_reason
        assert work_saved is None


class TestFinalCheckAbort:
    """Every non-clean final check is rescued before failing."""

    def test_cap_is_checks_exhausted(self, mocks: _Mocks, tmp_path: Path) -> None:
        """Findings at the cap are rescued as checks_exhausted."""
        mocks.check.return_value = CheckOutcome("cap", "2 left")

        assert run_implement_workflow(tmp_path, "claude") == 1

        mocks.rescue.assert_called_once_with(tmp_path, "checks_exhausted")
        reason, stage, message, work_saved = _failure(mocks)
        assert reason == "checks_exhausted"
        assert stage == "Final checks"
        assert message == "2 left"
        assert work_saved == "pushed abc1234"

    @pytest.mark.parametrize(
        "status,fail_reason",
        [
            ("error", "check_error"),
            ("blocked", "blocked"),
            ("timeout", "timeout"),
            ("mcp_unavailable", "mcp_unavailable"),
        ],
    )
    def test_aborts_are_rescued(
        self, mocks: _Mocks, tmp_path: Path, status: Any, fail_reason: str
    ) -> None:
        """Each abort status keeps its reason after the rescue."""
        mocks.check.return_value = CheckOutcome(status, "detail")

        assert run_implement_workflow(tmp_path, "claude") == 1

        mocks.rescue.assert_called_once_with(tmp_path, fail_reason)
        reason, _, message, work_saved = _failure(mocks)
        assert reason == fail_reason
        assert "detail" in message
        assert "rescue commit" not in message
        assert work_saved == "pushed abc1234"

    def test_failed_rescue_keeps_reason(self, mocks: _Mocks, tmp_path: Path) -> None:
        """A failed rescue commit does not replace the original reason."""
        mocks.check.return_value = CheckOutcome("cap", "2 left")
        mocks.rescue.return_value = "commit failed: x"

        assert run_implement_workflow(tmp_path, "claude") == 1

        reason, _, message, work_saved = _failure(mocks)
        assert reason == "checks_exhausted"
        assert message == "2 left"
        assert work_saved == "commit failed: x"

    def test_config_error_is_check_error_with_message(
        self, mocks: _Mocks, tmp_path: Path
    ) -> None:
        """A config ValueError surfaces as check_error with its message."""
        mocks.check.return_value = CheckOutcome("error", "bad toolkit config")

        assert run_implement_workflow(tmp_path, "claude") == 1

        assert _failure(mocks) == (
            "check_error",
            "Final checks",
            "bad toolkit config",
            "pushed abc1234",
        )
