"""Tests for implement workflow failure routing (reason -> failure label).

Split out of test_core_workflow.py, which sits close to the CI file-size gate
(`mcp-coder check file-size --max-lines 750`).
"""

import logging
from collections.abc import Iterator
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.workflow_steps.rebase import RebaseOutcome
from mcp_coder.workflows.implement.check_loop import CheckOutcome
from mcp_coder.workflows.implement.core import run_implement_workflow
from mcp_coder.workflows.implement.task_processing import TaskOutcome

# Deliberate failures (WorkflowAbort) are reported by the runtime to this
# handler. (The SIGTERM / unexpected-exit net reaches it too; it is exercised
# in test_core_sigterm.py and test_core_safety_net.py, not here.)
_DELIBERATE_HANDLER = (
    "mcp_coder.workflow_utils.failure_handling.handle_workflow_failure"
)


class TestRunImplementWorkflowFailureRouting:
    """Test that each task-processing reason routes to the right failure label."""

    @patch(_DELIBERATE_HANDLER)
    @patch("mcp_coder.workflows.implement.steps.log_progress_summary")
    @patch("mcp_coder.workflows.implement.steps.process_task_with_retry")
    @patch("mcp_coder.workflows.implement.steps.prepare_task_tracker")
    @patch("mcp_coder.workflows.implement.steps._attempt_rebase_and_push")
    @patch("mcp_coder.workflows.implement.steps.check_prerequisites")
    @patch("mcp_coder.workflows.implement.steps.check_main_branch")
    @patch("mcp_coder.workflows.implement.steps.check_git_clean")
    def test_timeout_calls_handle_failure_with_llm_timeout(
        self,
        mock_git_clean: MagicMock,
        mock_main_branch: MagicMock,
        mock_prereq: MagicMock,
        mock_rebase: MagicMock,
        mock_prepare: MagicMock,
        mock_process: MagicMock,
        mock_progress: MagicMock,
        mock_handle_failure: MagicMock,
    ) -> None:
        """When LLM times out, deliberate failure labels llm_timeout."""
        mock_git_clean.return_value = True
        mock_main_branch.return_value = True
        mock_prereq.return_value = True
        mock_rebase.return_value = RebaseOutcome("ok")
        mock_prepare.return_value = True
        mock_process.return_value = TaskOutcome(False, "timeout")

        result = run_implement_workflow(Path("/project"), "claude")

        assert result == 1
        mock_handle_failure.assert_called_once()
        failure_arg = mock_handle_failure.call_args[0][0]
        assert failure_arg.category == "llm_timeout"
        assert failure_arg.stage == "Task implementation"

    @patch(_DELIBERATE_HANDLER)
    @patch("mcp_coder.workflows.implement.steps.log_progress_summary")
    @patch("mcp_coder.workflows.implement.steps.process_task_with_retry")
    @patch("mcp_coder.workflows.implement.steps.prepare_task_tracker")
    @patch("mcp_coder.workflows.implement.steps._attempt_rebase_and_push")
    @patch("mcp_coder.workflows.implement.steps.check_prerequisites")
    @patch("mcp_coder.workflows.implement.steps.check_main_branch")
    @patch("mcp_coder.workflows.implement.steps.check_git_clean")
    def test_branch_moved_rebase_outcome_continues_workflow(
        self,
        mock_git_clean: MagicMock,
        mock_main_branch: MagicMock,
        mock_prereq: MagicMock,
        mock_rebase: MagicMock,
        mock_prepare: MagicMock,
        mock_process: MagicMock,
        mock_progress: MagicMock,
        mock_handle_failure: MagicMock,
    ) -> None:
        """A branch_moved rebase outcome does not stop implement."""
        mock_git_clean.return_value = True
        mock_main_branch.return_value = True
        mock_prereq.return_value = True
        mock_rebase.return_value = RebaseOutcome("branch_moved", "main", "abc1234")
        mock_prepare.return_value = True
        mock_process.return_value = TaskOutcome(False, "timeout")

        run_implement_workflow(Path("/project"), "claude")

        mock_rebase.assert_called_once()
        mock_process.assert_called()

    @patch(_DELIBERATE_HANDLER)
    @patch("mcp_coder.workflows.implement.steps.log_progress_summary")
    @patch("mcp_coder.workflows.implement.steps.process_task_with_retry")
    @patch("mcp_coder.workflows.implement.steps.prepare_task_tracker")
    @patch("mcp_coder.workflows.implement.steps._attempt_rebase_and_push")
    @patch("mcp_coder.workflows.implement.steps.check_prerequisites")
    @patch("mcp_coder.workflows.implement.steps.check_main_branch")
    @patch("mcp_coder.workflows.implement.steps.check_git_clean")
    def test_mcp_unavailable_calls_handle_failure_with_mcp_unavailable(
        self,
        mock_git_clean: MagicMock,
        mock_main_branch: MagicMock,
        mock_prereq: MagicMock,
        mock_rebase: MagicMock,
        mock_prepare: MagicMock,
        mock_process: MagicMock,
        mock_progress: MagicMock,
        mock_handle_failure: MagicMock,
    ) -> None:
        """reason 'mcp_unavailable' routes to mcp_unavailable failure handling."""
        mock_git_clean.return_value = True
        mock_main_branch.return_value = True
        mock_prereq.return_value = True
        mock_rebase.return_value = RebaseOutcome("ok")
        mock_prepare.return_value = True
        mock_process.return_value = TaskOutcome(False, "mcp_unavailable")

        result = run_implement_workflow(Path("/project"), "claude")

        assert result == 1
        mock_handle_failure.assert_called_once()
        failure_arg = mock_handle_failure.call_args[0][0]
        assert failure_arg.category == "mcp_unavailable"
        assert failure_arg.stage == "Task implementation"

    @patch(_DELIBERATE_HANDLER)
    @patch("mcp_coder.workflows.implement.steps.log_progress_summary")
    @patch("mcp_coder.workflows.implement.steps.process_task_with_retry")
    @patch("mcp_coder.workflows.implement.steps.prepare_task_tracker")
    @patch("mcp_coder.workflows.implement.steps._attempt_rebase_and_push")
    @patch("mcp_coder.workflows.implement.steps.check_prerequisites")
    @patch("mcp_coder.workflows.implement.steps.check_main_branch")
    @patch("mcp_coder.workflows.implement.steps.check_git_clean")
    def test_no_changes_after_retries_routes_to_failure(
        self,
        mock_git_clean: MagicMock,
        mock_main_branch: MagicMock,
        mock_prereq: MagicMock,
        mock_rebase: MagicMock,
        mock_prepare: MagicMock,
        mock_process: MagicMock,
        mock_progress: MagicMock,
        mock_handle_failure: MagicMock,
    ) -> None:
        """No changes after retries routes to no_changes_after_retries failure."""
        mock_git_clean.return_value = True
        mock_main_branch.return_value = True
        mock_prereq.return_value = True
        mock_rebase.return_value = RebaseOutcome("ok")
        mock_prepare.return_value = True
        mock_process.return_value = TaskOutcome(False, "no_changes_after_retries")

        result = run_implement_workflow(Path("/project"), "claude")

        assert result == 1
        mock_handle_failure.assert_called_once()
        failure_arg = mock_handle_failure.call_args[0][0]
        assert failure_arg.category == "no_changes_after_retries"
        assert failure_arg.stage == "Task implementation"

    @patch(_DELIBERATE_HANDLER)
    @patch("mcp_coder.workflows.implement.steps.log_progress_summary")
    @patch("mcp_coder.workflows.implement.steps.process_task_with_retry")
    @patch("mcp_coder.workflows.implement.steps.prepare_task_tracker")
    @patch("mcp_coder.workflows.implement.steps._attempt_rebase_and_push")
    @patch("mcp_coder.workflows.implement.steps.check_prerequisites")
    @patch("mcp_coder.workflows.implement.steps.check_main_branch")
    @patch("mcp_coder.workflows.implement.steps.check_git_clean")
    def test_no_progress_after_retries_routes_to_failure(
        self,
        mock_git_clean: MagicMock,
        mock_main_branch: MagicMock,
        mock_prereq: MagicMock,
        mock_rebase: MagicMock,
        mock_prepare: MagicMock,
        mock_process: MagicMock,
        mock_progress: MagicMock,
        mock_handle_failure: MagicMock,
    ) -> None:
        """No progress after retries shares the no_changes_after_retries label."""
        mock_git_clean.return_value = True
        mock_main_branch.return_value = True
        mock_prereq.return_value = True
        mock_rebase.return_value = RebaseOutcome("ok")
        mock_prepare.return_value = True
        mock_process.return_value = TaskOutcome(
            False, "no_progress_after_retries", "Step 2: Failure surface"
        )

        result = run_implement_workflow(Path("/project"), "claude")

        assert result == 1
        mock_handle_failure.assert_called_once()
        failure_arg = mock_handle_failure.call_args[0][0]
        assert failure_arg.category == "no_changes_after_retries"
        assert failure_arg.stage == "Task implementation"
        assert "Step 2: Failure surface" in mock_handle_failure.call_args[0][1]

    @patch(_DELIBERATE_HANDLER)
    @patch("mcp_coder.workflows.implement.steps.log_progress_summary")
    @patch("mcp_coder.workflows.implement.steps.process_task_with_retry")
    @patch("mcp_coder.workflows.implement.steps.prepare_task_tracker")
    @patch("mcp_coder.workflows.implement.steps._attempt_rebase_and_push")
    @patch("mcp_coder.workflows.implement.steps.check_prerequisites")
    @patch("mcp_coder.workflows.implement.steps.check_main_branch")
    @patch("mcp_coder.workflows.implement.steps.check_git_clean")
    def test_error_detail_reaches_the_failure_message(
        self,
        mock_git_clean: MagicMock,
        mock_main_branch: MagicMock,
        mock_prereq: MagicMock,
        mock_rebase: MagicMock,
        mock_prepare: MagicMock,
        mock_process: MagicMock,
        mock_progress: MagicMock,
        mock_handle_failure: MagicMock,
    ) -> None:
        """An 'error' detail replaces the generic message, keeping its label."""
        mock_git_clean.return_value = True
        mock_main_branch.return_value = True
        mock_prereq.return_value = True
        mock_rebase.return_value = RebaseOutcome("ok")
        mock_prepare.return_value = True
        mock_process.return_value = TaskOutcome(
            False, "error", "Cannot read pr_info/TASK_TRACKER.md: file missing"
        )

        result = run_implement_workflow(Path("/project"), "claude")

        assert result == 1
        failure_arg = mock_handle_failure.call_args[0][0]
        assert failure_arg.category == "implementing_failed"
        assert "TASK_TRACKER.md" in failure_arg.message

    @patch(_DELIBERATE_HANDLER)
    @patch("mcp_coder.workflows.implement.steps.log_progress_summary")
    @patch("mcp_coder.workflows.implement.steps.process_task_with_retry")
    @patch("mcp_coder.workflows.implement.steps.prepare_task_tracker")
    @patch("mcp_coder.workflows.implement.steps._attempt_rebase_and_push")
    @patch("mcp_coder.workflows.implement.steps.check_prerequisites")
    @patch("mcp_coder.workflows.implement.steps.check_main_branch")
    @patch("mcp_coder.workflows.implement.steps.check_git_clean")
    def test_error_calls_handle_failure_with_general(
        self,
        mock_git_clean: MagicMock,
        mock_main_branch: MagicMock,
        mock_prereq: MagicMock,
        mock_rebase: MagicMock,
        mock_prepare: MagicMock,
        mock_process: MagicMock,
        mock_progress: MagicMock,
        mock_handle_failure: MagicMock,
    ) -> None:
        """Without a detail, the generic message survives unchanged."""
        mock_git_clean.return_value = True
        mock_main_branch.return_value = True
        mock_prereq.return_value = True
        mock_rebase.return_value = RebaseOutcome("ok")
        mock_prepare.return_value = True
        mock_process.return_value = TaskOutcome(False, "error")

        result = run_implement_workflow(Path("/project"), "claude")

        assert result == 1
        mock_handle_failure.assert_called_once()
        failure_arg = mock_handle_failure.call_args[0][0]
        assert failure_arg.category == "implementing_failed"
        assert failure_arg.stage == "Task implementation"
        assert failure_arg.message == "Task processing failed"


class TestBlockedRouting:
    """Test that an agent-reported blocked marker terminates the run."""

    @patch(_DELIBERATE_HANDLER)
    @patch("mcp_coder.workflows.implement.steps.log_progress_summary")
    @patch("mcp_coder.workflows.implement.steps.process_task_with_retry")
    @patch("mcp_coder.workflows.implement.steps.prepare_task_tracker")
    @patch("mcp_coder.workflows.implement.steps._attempt_rebase_and_push")
    @patch("mcp_coder.workflows.implement.steps.check_prerequisites")
    @patch("mcp_coder.workflows.implement.steps.check_main_branch")
    @patch("mcp_coder.workflows.implement.steps.check_git_clean")
    def test_blocked_routes_to_failure(
        self,
        mock_git_clean: MagicMock,
        mock_main_branch: MagicMock,
        mock_prereq: MagicMock,
        mock_rebase: MagicMock,
        mock_prepare: MagicMock,
        mock_process: MagicMock,
        mock_progress: MagicMock,
        mock_handle_failure: MagicMock,
    ) -> None:
        """reason 'blocked' labels implementation_blocked with the agent's text."""
        mock_git_clean.return_value = True
        mock_main_branch.return_value = True
        mock_prereq.return_value = True
        mock_rebase.return_value = RebaseOutcome("ok")
        mock_prepare.return_value = True
        mock_process.return_value = TaskOutcome(
            False, "blocked", "pytest times out at 300s"
        )

        result = run_implement_workflow(Path("/project"), "claude")

        assert result == 1
        mock_handle_failure.assert_called_once()
        failure_arg = mock_handle_failure.call_args[0][0]
        assert failure_arg.category == "implementation_blocked"
        assert failure_arg.stage == "Task implementation"
        assert failure_arg.message == "pytest times out at 300s"

    @patch(_DELIBERATE_HANDLER)
    @patch("mcp_coder.workflows.implement.steps.log_progress_summary")
    @patch("mcp_coder.workflows.implement.steps.process_task_with_retry")
    @patch("mcp_coder.workflows.implement.steps.prepare_task_tracker")
    @patch("mcp_coder.workflows.implement.steps._attempt_rebase_and_push")
    @patch("mcp_coder.workflows.implement.steps.check_prerequisites")
    @patch("mcp_coder.workflows.implement.steps.check_main_branch")
    @patch("mcp_coder.workflows.implement.steps.check_git_clean")
    def test_blocked_does_not_loop(
        self,
        mock_git_clean: MagicMock,
        mock_main_branch: MagicMock,
        mock_prereq: MagicMock,
        mock_rebase: MagicMock,
        mock_prepare: MagicMock,
        mock_process: MagicMock,
        mock_progress: MagicMock,
        mock_handle_failure: MagicMock,
    ) -> None:
        """blocked is terminal - the task loop does not run a second attempt."""
        mock_git_clean.return_value = True
        mock_main_branch.return_value = True
        mock_prereq.return_value = True
        mock_rebase.return_value = RebaseOutcome("ok")
        mock_prepare.return_value = True
        mock_process.return_value = TaskOutcome(False, "blocked", "cannot verify")

        run_implement_workflow(Path("/project"), "claude")

        assert mock_process.call_count == 1

    @patch(_DELIBERATE_HANDLER)
    @patch("mcp_coder.workflows.implement.steps.log_progress_summary")
    @patch("mcp_coder.workflows.implement.steps.process_task_with_retry")
    @patch("mcp_coder.workflows.implement.steps.prepare_task_tracker")
    @patch("mcp_coder.workflows.implement.steps._attempt_rebase_and_push")
    @patch("mcp_coder.workflows.implement.steps.check_prerequisites")
    @patch("mcp_coder.workflows.implement.steps.check_main_branch")
    @patch("mcp_coder.workflows.implement.steps.check_git_clean")
    def test_blocked_reason_logged_at_error(
        self,
        mock_git_clean: MagicMock,
        mock_main_branch: MagicMock,
        mock_prereq: MagicMock,
        mock_rebase: MagicMock,
        mock_prepare: MagicMock,
        mock_process: MagicMock,
        mock_progress: MagicMock,
        mock_handle_failure: MagicMock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """The reason is logged at ERROR even when comment posting is off."""
        mock_git_clean.return_value = True
        mock_main_branch.return_value = True
        mock_prereq.return_value = True
        mock_rebase.return_value = RebaseOutcome("ok")
        mock_prepare.return_value = True
        mock_process.return_value = TaskOutcome(
            False, "blocked", "mcp-tools-py pytest never returns"
        )

        with caplog.at_level(
            logging.ERROR, logger="mcp_coder.workflows.implement.steps"
        ):
            run_implement_workflow(
                Path("/project"), "claude", post_issue_comments=False
            )

        assert "mcp-tools-py pytest never returns" in caplog.text

    @patch(_DELIBERATE_HANDLER)
    @patch("mcp_coder.workflows.implement.steps.log_progress_summary")
    @patch("mcp_coder.workflows.implement.steps.process_task_with_retry")
    @patch("mcp_coder.workflows.implement.steps.prepare_task_tracker")
    @patch("mcp_coder.workflows.implement.steps._attempt_rebase_and_push")
    @patch("mcp_coder.workflows.implement.steps.check_prerequisites")
    @patch("mcp_coder.workflows.implement.steps.check_main_branch")
    @patch("mcp_coder.workflows.implement.steps.check_git_clean")
    def test_timeout_appends_marker_detail(
        self,
        mock_git_clean: MagicMock,
        mock_main_branch: MagicMock,
        mock_prereq: MagicMock,
        mock_rebase: MagicMock,
        mock_prepare: MagicMock,
        mock_process: MagicMock,
        mock_progress: MagicMock,
        mock_handle_failure: MagicMock,
    ) -> None:
        """A marker alongside a timeout keeps llm_timeout but carries the text."""
        mock_git_clean.return_value = True
        mock_main_branch.return_value = True
        mock_prereq.return_value = True
        mock_rebase.return_value = RebaseOutcome("ok")
        mock_prepare.return_value = True
        mock_process.return_value = TaskOutcome(False, "timeout", "why")

        result = run_implement_workflow(Path("/project"), "claude")

        assert result == 1
        failure_arg = mock_handle_failure.call_args[0][0]
        assert failure_arg.category == "llm_timeout"
        assert "LLM timed out during task processing" in failure_arg.message
        assert "why" in failure_arg.message


class TestRoundCap:
    """Test that the task loop is bounded by max(progress.total + 10, 20)."""

    @pytest.fixture(autouse=True)
    def _stub_final_check_pass(self) -> Iterator[None]:
        """Stub the final check pass (on by default); these tests cover the round cap."""
        with (
            patch(
                "mcp_coder.workflows.implement.steps.prepare_llm_environment",
                return_value={},
            ),
            patch(
                "mcp_coder.workflows.implement.steps.check_and_fix",
                return_value=CheckOutcome("clean"),
            ),
            patch(
                "mcp_coder.workflows.implement.steps.run_formatters",
                return_value=True,
            ),
        ):
            yield

    @patch(_DELIBERATE_HANDLER)
    @patch(
        "mcp_coder.workflows.implement.task_tracker_prep.get_step_progress",
        return_value={},
    )
    @patch("mcp_coder.workflows.implement.steps.log_progress_summary")
    @patch("mcp_coder.workflows.implement.steps.process_task_with_retry")
    @patch(
        "mcp_coder.workflows.implement.steps.prepare_task_tracker", return_value=True
    )
    @patch("mcp_coder.workflows.implement.steps._attempt_rebase_and_push")
    @patch("mcp_coder.workflows.implement.steps.check_prerequisites", return_value=True)
    @patch("mcp_coder.workflows.implement.steps.check_main_branch", return_value=True)
    @patch("mcp_coder.workflows.implement.steps.check_git_clean", return_value=True)
    def test_cap_fires_after_twenty_rounds_when_progress_total_is_zero(
        self,
        mock_git_clean: MagicMock,
        mock_main_branch: MagicMock,
        mock_prereq: MagicMock,
        mock_rebase: MagicMock,
        mock_prepare: MagicMock,
        mock_process: MagicMock,
        mock_progress: MagicMock,
        mock_step_progress: MagicMock,
        mock_handle_failure: MagicMock,
    ) -> None:
        """Endless successful rounds stop at the 20-round fallback cap."""
        mock_process.return_value = TaskOutcome(True, "completed")

        result = run_implement_workflow(Path("/project"), "claude")

        assert result == 1
        assert mock_process.call_count == 20
        mock_handle_failure.assert_called_once()
        failure_arg = mock_handle_failure.call_args[0][0]
        assert failure_arg.category == "implementing_failed"
        assert failure_arg.stage == "Task implementation"
        assert "20 rounds" in failure_arg.message

    @patch(_DELIBERATE_HANDLER)
    @patch("mcp_coder.workflows.implement.steps.check_and_fix_ci", return_value=True)
    @patch(
        "mcp_coder.workflows.implement.steps.get_current_branch_name",
        return_value="feat-1147",
    )
    @patch("mcp_coder.workflows.implement.steps.run_finalisation", return_value=True)
    @patch(
        "mcp_coder.workflows.implement.task_tracker_prep.get_step_progress",
        return_value={"step_1": {"total": 100}},
    )
    @patch("mcp_coder.workflows.implement.steps.log_progress_summary")
    @patch("mcp_coder.workflows.implement.steps.process_task_with_retry")
    @patch(
        "mcp_coder.workflows.implement.steps.prepare_task_tracker", return_value=True
    )
    @patch("mcp_coder.workflows.implement.steps._attempt_rebase_and_push")
    @patch("mcp_coder.workflows.implement.steps.check_prerequisites", return_value=True)
    @patch("mcp_coder.workflows.implement.steps.check_main_branch", return_value=True)
    @patch("mcp_coder.workflows.implement.steps.check_git_clean", return_value=True)
    def test_cap_scales_with_step_progress_total(
        self,
        mock_git_clean: MagicMock,
        mock_main_branch: MagicMock,
        mock_prereq: MagicMock,
        mock_rebase: MagicMock,
        mock_prepare: MagicMock,
        mock_process: MagicMock,
        mock_progress: MagicMock,
        mock_step_progress: MagicMock,
        mock_finalisation: MagicMock,
        mock_branch: MagicMock,
        mock_ci: MagicMock,
        mock_handle_failure: MagicMock,
    ) -> None:
        """A 100-checkbox tracker gives a cap of 110, so 109 rounds still pass."""
        mock_process.side_effect = [TaskOutcome(True, "completed")] * 109 + [
            TaskOutcome(False, "no_tasks")
        ]

        result = run_implement_workflow(Path("/project"), "claude")

        assert result == 0
        assert mock_process.call_count == 110
        mock_handle_failure.assert_not_called()

    @patch(_DELIBERATE_HANDLER)
    @patch("mcp_coder.workflows.implement.steps.check_and_fix_ci", return_value=True)
    @patch(
        "mcp_coder.workflows.implement.steps.get_current_branch_name",
        return_value="feat-1147",
    )
    @patch("mcp_coder.workflows.implement.steps.run_finalisation", return_value=True)
    @patch(
        "mcp_coder.workflows.implement.task_tracker_prep.get_step_progress",
        return_value={},
    )
    @patch("mcp_coder.workflows.implement.steps.log_progress_summary")
    @patch("mcp_coder.workflows.implement.steps.process_task_with_retry")
    @patch(
        "mcp_coder.workflows.implement.steps.prepare_task_tracker", return_value=True
    )
    @patch("mcp_coder.workflows.implement.steps._attempt_rebase_and_push")
    @patch("mcp_coder.workflows.implement.steps.check_prerequisites", return_value=True)
    @patch("mcp_coder.workflows.implement.steps.check_main_branch", return_value=True)
    @patch("mcp_coder.workflows.implement.steps.check_git_clean", return_value=True)
    def test_cap_does_not_fire_one_round_early(
        self,
        mock_git_clean: MagicMock,
        mock_main_branch: MagicMock,
        mock_prereq: MagicMock,
        mock_rebase: MagicMock,
        mock_prepare: MagicMock,
        mock_process: MagicMock,
        mock_progress: MagicMock,
        mock_step_progress: MagicMock,
        mock_finalisation: MagicMock,
        mock_branch: MagicMock,
        mock_ci: MagicMock,
        mock_handle_failure: MagicMock,
    ) -> None:
        """19 successes then no_tasks fits inside a cap of 20."""
        mock_process.side_effect = [TaskOutcome(True, "completed")] * 19 + [
            TaskOutcome(False, "no_tasks")
        ]

        result = run_implement_workflow(Path("/project"), "claude")

        assert result == 0
        mock_handle_failure.assert_not_called()
