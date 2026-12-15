"""Tests for the implement workflow steps: entry point, tracker and task aborts."""

import logging
from pathlib import Path
from unittest.mock import patch

import pytest

from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflow_steps.rebase import RebaseOutcome
from mcp_coder.workflow_utils.failure_handling import WorkflowAbort
from mcp_coder.workflow_utils.runtime import RunContext
from mcp_coder.workflows.implement.constants import MAX_NO_CHANGE_RETRIES
from mcp_coder.workflows.implement.definition import IMPLEMENT, ImplementResult
from mcp_coder.workflows.implement.steps import (
    abort_after_checks,
    implement_next_task,
    implement_result,
    log_start_progress,
    prepare_tracker,
    prerequisites_ok,
    rebase_onto_parent,
    report_task_done,
    require_formatter_config,
    task_abort,
)
from mcp_coder.workflows.implement.task_processing import TaskOutcome
from mcp_coder.workflows.implement.task_tracker_prep import TrackerPrepError

_STEPS = "mcp_coder.workflows.implement.steps"

_NO_PROGRESS = (
    f"No task was completed after {MAX_NO_CHANGE_RETRIES} attempts (at least one"
    " attempt changed files, but no checkbox in pr_info/TASK_TRACKER.md was ticked)"
)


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


class TestPrerequisitesOk:
    """prerequisites_ok runs the checks in order and stops at the first failure."""

    def test_all_pass(self, tmp_path: Path) -> None:
        with (
            patch(f"{_STEPS}.check_git_clean", return_value=True) as clean,
            patch(f"{_STEPS}.check_main_branch", return_value=True) as main,
            patch(f"{_STEPS}.check_prerequisites", return_value=True) as prereq,
        ):
            assert prerequisites_ok(_run(tmp_path)) is True
        clean.assert_called_once_with(tmp_path)
        main.assert_called_once_with(tmp_path)
        prereq.assert_called_once_with(tmp_path)

    def test_first_failure_short_circuits(self, tmp_path: Path) -> None:
        with (
            patch(f"{_STEPS}.check_git_clean", return_value=False),
            patch(f"{_STEPS}.check_main_branch") as main,
            patch(f"{_STEPS}.check_prerequisites") as prereq,
        ):
            assert prerequisites_ok(_run(tmp_path)) is False
        main.assert_not_called()
        prereq.assert_not_called()


class TestRebaseOntoParent:
    """rebase_onto_parent logs a not-ok rebase and never raises."""

    def _lines(self, caplog: pytest.LogCaptureFixture) -> list[tuple[int, str]]:
        return [
            (r.levelno, r.getMessage())
            for r in caplog.records
            if r.name == _STEPS and r.levelno >= OUTPUT
        ]

    def test_ok_logs_nothing(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        caplog.set_level(logging.DEBUG)
        with patch(
            f"{_STEPS}._attempt_rebase_and_push", return_value=RebaseOutcome("ok")
        ):
            rebase_onto_parent(_run(tmp_path))
        assert not self._lines(caplog)

    def test_conflict_continues_without_rebase(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        caplog.set_level(logging.DEBUG)
        with patch(
            f"{_STEPS}._attempt_rebase_and_push",
            return_value=RebaseOutcome("conflict", "main", "abc1234"),
        ):
            rebase_onto_parent(_run(tmp_path))
        [(level, line)] = self._lines(caplog)
        assert level == OUTPUT
        assert line.startswith("Before implementing: ")
        assert line.endswith("; continuing without rebase")

    def test_push_failed_warns_and_continues(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        caplog.set_level(logging.DEBUG)
        with patch(
            f"{_STEPS}._attempt_rebase_and_push",
            return_value=RebaseOutcome("push_failed", "main", "abc1234"),
        ):
            rebase_onto_parent(_run(tmp_path))
        [(level, line)] = self._lines(caplog)
        assert level == logging.WARNING
        assert line.startswith("Before implementing: ")
        assert line.endswith("; continuing")
        assert not line.endswith("without rebase")


class TestRequireFormatterConfig:
    """A formatter config error aborts with the general reason."""

    def test_error_aborts(self, tmp_path: Path) -> None:
        with (
            patch(
                "mcp_coder.workflow_steps.commit.check_formatter_config",
                return_value="bad config",
            ),
            pytest.raises(WorkflowAbort) as exc_info,
        ):
            require_formatter_config(_run(tmp_path))
        abort = exc_info.value
        assert (abort.reason, abort.stage, abort.message) == (
            "general",
            "Formatter configuration",
            "bad config",
        )

    def test_no_error_passes(self, tmp_path: Path) -> None:
        with patch(
            "mcp_coder.workflow_steps.commit.check_formatter_config",
            return_value=None,
        ):
            require_formatter_config(_run(tmp_path))


class TestPrepareTracker:
    """A tracker preparation error becomes an abort with its reason and stage."""

    def test_prep_error_aborts(self, tmp_path: Path) -> None:
        with (
            patch(
                f"{_STEPS}.prepare_task_tracker",
                side_effect=TrackerPrepError("general", "x"),
            ),
            pytest.raises(WorkflowAbort) as exc_info,
        ):
            prepare_tracker(_run(tmp_path))
        abort = exc_info.value
        assert (abort.reason, abort.stage, abort.message) == (
            "general",
            "Task tracker validation",
            "x",
        )

    def test_success_passes_run_settings(self, tmp_path: Path) -> None:
        with patch(f"{_STEPS}.prepare_task_tracker") as prep:
            prepare_tracker(_run(tmp_path))
        prep.assert_called_once_with(tmp_path, "claude", "mcp.json", "settings.json")


class TestProgressSteps:
    """Progress logging steps and the task step."""

    def test_log_start_progress_returns_task_count(self, tmp_path: Path) -> None:
        with (
            patch(f"{_STEPS}.log_progress_summary") as summary,
            patch(f"{_STEPS}.log_tracker_overview") as overview,
            patch(f"{_STEPS}.count_tracker_tasks", return_value=7),
        ):
            assert log_start_progress(_run(tmp_path)) == 7
        summary.assert_called_once_with(tmp_path)
        overview.assert_called_once_with(tmp_path)

    def test_implement_next_task_returns_outcome(self, tmp_path: Path) -> None:
        outcome = TaskOutcome(True, "completed")
        with patch(
            f"{_STEPS}.process_task_with_retry", return_value=outcome
        ) as process:
            assert implement_next_task(_run(tmp_path)) is outcome
        process.assert_called_once_with(tmp_path, "claude", "mcp.json", "settings.json")

    def test_report_task_done(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        caplog.set_level(logging.DEBUG)
        with patch(f"{_STEPS}.log_progress_summary") as summary:
            report_task_done(_run(tmp_path), 2)
        assert "Completed 2 task(s). Checking for more..." in caplog.messages
        summary.assert_called_once_with(tmp_path, logging.DEBUG)

    @pytest.mark.parametrize("completed", [0, 3])
    def test_implement_result(self, tmp_path: Path, completed: int) -> None:
        with patch(f"{_STEPS}.log_progress_summary") as summary:
            result = implement_result(_run(tmp_path), completed)
        assert result == ImplementResult(completed)
        if completed:
            summary.assert_called_once_with(tmp_path, logging.DEBUG)
        else:
            summary.assert_not_called()


class TestTaskAbort:
    """task_abort maps every failed task outcome to its abort."""

    @pytest.mark.parametrize(
        ("outcome", "reason", "message"),
        [
            (TaskOutcome(False, "blocked", "stuck"), "blocked", "stuck"),
            (
                TaskOutcome(False, "timeout", "late"),
                "timeout",
                "LLM timed out during task processing (agent reported: late)",
            ),
            (
                TaskOutcome(False, "timeout"),
                "timeout",
                "LLM timed out during task processing",
            ),
            (
                TaskOutcome(False, "mcp_unavailable"),
                "mcp_unavailable",
                "MCP servers unavailable during task processing",
            ),
            (TaskOutcome(False, "auth", "login expired"), "auth", "login expired"),
            (
                TaskOutcome(False, "no_changes_after_retries", "ignored"),
                "no_changes_after_retries",
                f"Task produced no file changes after {MAX_NO_CHANGE_RETRIES}"
                " retry attempts",
            ),
            (
                TaskOutcome(False, "no_progress_after_retries", "Step 2"),
                "no_progress_after_retries",
                f"{_NO_PROGRESS} — last task: Step 2",
            ),
            (
                TaskOutcome(False, "no_progress_after_retries"),
                "no_progress_after_retries",
                _NO_PROGRESS,
            ),
            (
                TaskOutcome(False, "error", "tool timed out", checks_failed=True),
                "check_error",
                "tool timed out",
            ),
            (
                TaskOutcome(False, "error", "tracker unreadable"),
                "general",
                "tracker unreadable",
            ),
            (TaskOutcome(False, "error"), "general", "Task processing failed"),
            (TaskOutcome(False, "surprise", "odd"), "general", "odd"),
        ],
    )
    def test_mapping(self, outcome: TaskOutcome, reason: str, message: str) -> None:
        abort = task_abort(outcome)
        assert (abort.reason, abort.stage, abort.message) == (
            reason,
            "Task implementation",
            message,
        )
        assert abort.next_step is None
        assert abort.fields == ()

    def test_blocked_logs_error(self, caplog: pytest.LogCaptureFixture) -> None:
        caplog.set_level(logging.DEBUG)
        task_abort(TaskOutcome(False, "blocked", "stuck"))
        errors = [r.getMessage() for r in caplog.records if r.levelno == logging.ERROR]
        assert errors == ["Implementation blocked: stuck"]


class TestAbortAfterChecks:
    """abort_after_checks rescues the work, then re-raises with Work saved."""

    def test_rescues_then_reraises(self, tmp_path: Path) -> None:
        abort = WorkflowAbort(
            "blocked",
            "Final checks",
            "stuck",
            "do this",
            fields=(("Progress", "1/2"),),
        )
        with (
            patch(f"{_STEPS}.rescue_commit", return_value="pushed abc") as rescue,
            pytest.raises(WorkflowAbort) as exc_info,
        ):
            abort_after_checks(_run(tmp_path), abort)
        rescue.assert_called_once_with(tmp_path, "blocked")
        raised = exc_info.value
        assert (raised.reason, raised.stage, raised.message, raised.next_step) == (
            "blocked",
            "Final checks",
            "stuck",
            "do this",
        )
        assert raised.fields == (("Progress", "1/2"), ("Work saved", "pushed abc"))
