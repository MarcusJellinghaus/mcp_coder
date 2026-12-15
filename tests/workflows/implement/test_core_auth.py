"""Tests for the auth failure routing in run_implement_workflow."""

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.llm.interface import LLMAuthError, LLMTimeoutError
from mcp_coder.workflow_steps.rebase import RebaseOutcome
from mcp_coder.workflows.implement.check_loop import CheckOutcome
from mcp_coder.workflows.implement.core import run_implement_workflow
from mcp_coder.workflows.implement.task_processing import TaskOutcome
from tests.logged_out_capture import AUTH_HINT, AUTH_MESSAGE

from .conftest import reported

_STEPS = "mcp_coder.workflows.implement.steps"
_DEFINITION = "mcp_coder.workflows.implement.definition"
_DETAIL = f"LLMAuthError: {AUTH_MESSAGE}"


@dataclass
class _Mocks:
    """Patched collaborators of run_implement_workflow."""

    task: MagicMock
    check: MagicMock
    rescue: MagicMock
    finalise: MagicMock
    ci: MagicMock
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
        patch(f"{_STEPS}.run_finalisation", return_value=True) as finalise,
        patch(f"{_STEPS}.get_current_branch_name", return_value="feat"),
        patch(f"{_STEPS}.check_and_fix_ci", return_value=True) as ci,
        patch(f"{_DEFINITION}.get_diff_stat", return_value=""),
    ):
        yield _Mocks(task, check, rescue, finalise, ci, failure_handler)


def _failure(mocks: _Mocks) -> tuple[str, str, str]:
    """Return (comment, stage, message) of the single reported failure."""
    mocks.handle.assert_called_once()
    failure, comment = reported(mocks.handle)
    return comment, failure.stage, failure.message


def _label(mocks: _Mocks) -> str:
    """Return the label category handed to handle_workflow_failure."""
    mocks.handle.assert_called_once()
    category: str = reported(mocks.handle)[0].category
    return category


class TestTaskAuth:
    """Auth outcomes from process_task_with_retry stop the loop at once."""

    def test_task_call_auth_fails_without_rescue(
        self, mocks: _Mocks, tmp_path: Path
    ) -> None:
        """An auth failure of the task call fails with its error text."""
        mocks.task.side_effect = [TaskOutcome(False, "auth", _DETAIL)]

        assert run_implement_workflow(tmp_path, "claude") == 1

        assert mocks.task.call_count == 1
        mocks.rescue.assert_not_called()
        mocks.check.assert_not_called()
        comment, stage, message = _failure(mocks)
        assert "**Category:** Auth" in comment
        assert stage == "Task implementation"
        assert AUTH_HINT in message
        assert "**Work saved:**" not in comment
        assert _label(mocks) == "implementing_failed"

    def test_fix_turn_auth_is_rescued(self, mocks: _Mocks, tmp_path: Path) -> None:
        """An auth failure in the per-task fix turn commits first."""
        mocks.task.side_effect = [
            TaskOutcome(False, "auth", _DETAIL, checks_failed=True)
        ]

        assert run_implement_workflow(tmp_path, "claude") == 1

        assert mocks.task.call_count == 1
        mocks.rescue.assert_called_once_with(tmp_path, "auth")
        comment, stage, message = _failure(mocks)
        assert "**Category:** Auth" in comment
        assert stage == "Task implementation"
        assert AUTH_HINT in message
        assert "**Work saved:** pushed abc1234" in comment
        assert " — rescue commit" not in message
        mocks.check.assert_not_called()


class TestFinalCheckAuth:
    """An auth failure in a final-check fix turn is rescued, then fails."""

    def test_final_check_auth_is_rescued(self, mocks: _Mocks, tmp_path: Path) -> None:
        """The error text is the message; no agent-reported suffix is invented."""
        mocks.check.return_value = CheckOutcome("auth", _DETAIL)

        assert run_implement_workflow(tmp_path, "claude") == 1

        mocks.rescue.assert_called_once_with(tmp_path, "auth")
        comment, stage, message = _failure(mocks)
        assert "**Category:** Auth" in comment
        assert stage == "Final checks"
        assert message.startswith(_DETAIL)
        assert "agent reported" not in message
        assert _label(mocks) == "implementing_failed"

    def test_final_check_auth_keeps_marker(self, mocks: _Mocks, tmp_path: Path) -> None:
        """A blocked marker carried in the detail survives into the message."""
        detail = f"{_DETAIL} (agent reported: stuck)"
        mocks.check.return_value = CheckOutcome("auth", detail)

        assert run_implement_workflow(tmp_path, "claude") == 1

        _, _, message = _failure(mocks)
        assert message.startswith(detail)


class TestFinalisationAndCiAuth:
    """Auth failures at finalisation and the CI step fail with the error text."""

    def test_finalisation_auth_fails(self, mocks: _Mocks, tmp_path: Path) -> None:
        """Finalisation auth is a deliberate failure, not the Crashed net."""
        mocks.finalise.side_effect = LLMAuthError(AUTH_MESSAGE)

        assert run_implement_workflow(tmp_path, "claude") == 1

        comment, stage, message = _failure(mocks)
        assert "**Category:** Auth" in comment
        assert "## ❌ Implementation Failed" in comment
        assert stage == "Finalisation"
        assert AUTH_HINT in message
        mocks.ci.assert_not_called()
        mocks.rescue.assert_not_called()
        assert _label(mocks) == "implementing_failed"

    def test_ci_auth_fails(self, mocks: _Mocks, tmp_path: Path) -> None:
        """CI analysis or fix-phase auth fails at the CI pipeline analysis stage."""
        mocks.ci.side_effect = LLMAuthError(AUTH_MESSAGE)

        assert run_implement_workflow(tmp_path, "claude") == 1

        comment, stage, message = _failure(mocks)
        assert "**Category:** Auth" in comment
        assert stage == "CI pipeline analysis"
        assert AUTH_HINT in message
        assert _label(mocks) == "implementing_failed"

    def test_ci_timeout_message_unchanged(self, mocks: _Mocks, tmp_path: Path) -> None:
        """A CI-analysis timeout keeps its generic message."""
        mocks.ci.side_effect = LLMTimeoutError("timed out")

        assert run_implement_workflow(tmp_path, "claude") == 1

        comment, stage, message = _failure(mocks)
        assert "**Category:** Llm Timeout" in comment
        assert stage == "CI pipeline analysis"
        assert message == "LLM failure during CI failure analysis"
        assert _label(mocks) == "llm_timeout"
