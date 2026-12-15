"""Tests for implement workflow failure categories, labels and comments.

Split out of test_core.py, which sits close to the CI file-size gate
(`mcp-coder check file-size --max-lines 750`).
"""

import os
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.workflow_steps.commit import BRANCH_MOVED_NEXT_STEP, PushRejectedError
from mcp_coder.workflow_steps.rebase import RebaseOutcome
from mcp_coder.workflows.implement.check_loop import CheckOutcome
from mcp_coder.workflows.implement.core import run_implement_workflow
from mcp_coder.workflows.implement.task_processing import TaskOutcome
from mcp_coder.workflows.implement.task_tracker_prep import TrackerPrepError

from .conftest import reported

_STEPS = "mcp_coder.workflows.implement.steps"


def _write_tracker(project_dir: Path, total: int, done: int) -> None:
    """Write a valid pr_info/TASK_TRACKER.md with ``done`` of ``total`` checked."""
    lines = ["# Task Status Tracker", "", "## Tasks", "", "### Step 1: Work", ""]
    for i in range(total):
        box = "x" if i < done else " "
        lines.append(f"- [{box}] Task {i + 1}")
    lines += ["", "## Pull Request", "- [ ] PR summary prepared", ""]
    tracker = project_dir / "pr_info" / "TASK_TRACKER.md"
    tracker.parent.mkdir(parents=True, exist_ok=True)
    tracker.write_text("\n".join(lines), encoding="utf-8")


@pytest.fixture(name="wf")
def _wf_fixture(
    tmp_path: Path, failure_handler: MagicMock
) -> Iterator[SimpleNamespace]:
    """A run with no open task that succeeds unless a test makes a step fail."""
    with (
        patch(f"{_STEPS}.check_git_clean", return_value=True),
        patch(f"{_STEPS}.check_main_branch", return_value=True),
        patch(f"{_STEPS}.check_prerequisites", return_value=True),
        patch(f"{_STEPS}._attempt_rebase_and_push", return_value=RebaseOutcome("ok")),
        patch(
            "mcp_coder.workflow_steps.commit.check_formatter_config",
            return_value=None,
        ),
        patch(f"{_STEPS}.prepare_task_tracker") as prepare,
        patch(f"{_STEPS}.log_progress_summary"),
        patch(f"{_STEPS}.log_tracker_overview"),
        patch(
            f"{_STEPS}.process_task_with_retry",
            return_value=TaskOutcome(False, "no_tasks"),
        ) as task,
        patch(f"{_STEPS}.prepare_llm_environment", return_value={}),
        patch(f"{_STEPS}.check_and_fix", return_value=CheckOutcome("clean")),
        patch(f"{_STEPS}.rescue_commit", return_value="pushed abc1234") as rescue,
        patch(f"{_STEPS}.run_formatters", return_value=True),
        patch(
            f"{_STEPS}.get_full_status",
            return_value={"staged": [], "modified": [], "untracked": []},
        ),
        patch(f"{_STEPS}.run_finalisation", return_value=True),
        patch(f"{_STEPS}.get_current_branch_name", return_value="feat"),
        patch(f"{_STEPS}.check_and_fix_ci", return_value=True) as ci,
        patch(
            "mcp_coder.workflows.implement.definition.get_diff_stat", return_value=""
        ) as diff,
    ):
        yield SimpleNamespace(
            project_dir=tmp_path,
            prepare=prepare,
            task=task,
            rescue=rescue,
            ci=ci,
            diff=diff,
            handle=failure_handler,
        )


def _fail_comment(wf: SimpleNamespace, outcome: TaskOutcome) -> str:
    """Run the workflow with ``outcome`` as the first task's and return the comment."""
    wf.task.return_value = outcome

    assert run_implement_workflow(wf.project_dir, "claude") == 1

    wf.handle.assert_called_once()
    return reported(wf.handle)[1]


class TestFailedComment:
    """The "Failed" comment the runtime renders from implement's definition."""

    def test_basic_failure_comment(self, wf: SimpleNamespace) -> None:
        """Heading, category, stage, error, branch and diff placeholder."""
        result = _fail_comment(wf, TaskOutcome(False, "error", "something failed"))

        assert result.splitlines()[0] == "## ❌ Implementation Failed"
        assert "**Category:** General" in result
        assert "**Stage:** Task implementation" in result
        assert "**Error:** something failed" in result
        assert "**Branch:** feat @ abc1234" in result
        assert "**Elapsed:** " in result
        assert result.endswith(
            "\n\n### Uncommitted Changes\n```\nNo uncommitted changes\n```"
        )

    @pytest.mark.parametrize(
        "outcome,category",
        [
            # Not a naive title-case of the reason: "Llm Timeout", not "Timeout"
            (TaskOutcome(False, "timeout"), "Llm Timeout"),
            (
                TaskOutcome(False, "no_progress_after_retries"),
                "No Progress After Retries",
            ),
            (
                TaskOutcome(False, "no_changes_after_retries"),
                "No Changes After Retries",
            ),
            (TaskOutcome(False, "mcp_unavailable"), "Mcp Unavailable"),
            (TaskOutcome(False, "error", "x", checks_failed=True), "Check Error"),
        ],
    )
    def test_category_per_reason(
        self, wf: SimpleNamespace, outcome: TaskOutcome, category: str
    ) -> None:
        """Each reason renders its own Category, not the General fallback."""
        assert f"**Category:** {category}" in _fail_comment(wf, outcome)

    def test_blocked_renders_blocked_category(self, wf: SimpleNamespace) -> None:
        """A blocked task renders 'Blocked' with the agent's text as Error."""
        result = _fail_comment(
            wf, TaskOutcome(False, "blocked", "pytest times out at 300s")
        )

        assert "**Category:** Blocked" in result
        assert "**Error:** pytest times out at 300s" in result

    def test_branch_moved_renders_next_step(self, wf: SimpleNamespace) -> None:
        """A rejected CI fix push renders the Next step field."""
        wf.ci.side_effect = PushRejectedError("Push rejected")

        assert run_implement_workflow(wf.project_dir, "claude") == 1

        failure, comment = reported(wf.handle)
        assert "**Category:** Branch Moved" in comment
        assert f"**Next step:** {BRANCH_MOVED_NEXT_STEP}" in comment
        assert failure.next_step is None

    def test_no_next_step_renders_no_field(self, wf: SimpleNamespace) -> None:
        """Without a next step the comment has no Next step line."""
        assert "Next step" not in _fail_comment(wf, TaskOutcome(False, "error"))

    def test_work_saved_follows_error(self, wf: SimpleNamespace) -> None:
        """A check-stage abort renders Work saved right after Error."""
        wf.rescue.return_value = "nothing uncommitted"

        lines = _fail_comment(
            wf, TaskOutcome(False, "blocked", "boom", checks_failed=True)
        ).splitlines()

        idx = lines.index("**Error:** boom")
        assert lines[idx + 1] == "**Work saved:** nothing uncommitted"

    def test_no_work_saved_renders_no_field(self, wf: SimpleNamespace) -> None:
        """An abort that is not rescued has no Work saved line."""
        assert "Work saved" not in _fail_comment(wf, TaskOutcome(False, "error"))

    def test_includes_tracker_progress(self, wf: SimpleNamespace) -> None:
        """Includes the tracker's done/total and the diff stat."""
        _write_tracker(wf.project_dir, total=5, done=2)
        wf.diff.return_value = "file.py | 3 +++"

        result = _fail_comment(wf, TaskOutcome(False, "timeout"))

        assert "**Progress:** 2/5 tasks completed" in result
        assert "file.py | 3 +++" in result

    def test_no_progress_without_tracker(self, wf: SimpleNamespace) -> None:
        """No progress line when the tracker cannot be read."""
        assert "Progress" not in _fail_comment(wf, TaskOutcome(False, "error"))

    def test_includes_build_url_when_set(self, wf: SimpleNamespace) -> None:
        """Includes build URL line when BUILD_URL is set."""
        url = "https://jenkins.example.com/job/123/console"
        with patch.dict(os.environ, {"BUILD_URL": url}):
            comment = _fail_comment(wf, TaskOutcome(False, "error"))

        assert f"**Build:** {url}" in comment

    def test_excludes_build_url_when_unset(self, wf: SimpleNamespace) -> None:
        """Excludes build URL line when BUILD_URL is not set."""
        with patch.dict(os.environ, {}, clear=True):
            comment = _fail_comment(wf, TaskOutcome(False, "error"))

        assert "**Build:**" not in comment


class TestFailedLabel:
    """The label and the flags the runtime hands to the failure handler."""

    def test_general_label_and_flags(self, wf: SimpleNamespace) -> None:
        """A general failure maps to implementing_failed, from implementing."""
        wf.task.return_value = TaskOutcome(False, "error")

        result = run_implement_workflow(
            wf.project_dir, "claude", update_issue_labels=True
        )

        assert result == 1
        wf.handle.assert_called_once()
        assert reported(wf.handle)[0].category == "implementing_failed"
        kwargs = wf.handle.call_args.kwargs
        assert kwargs["from_label_id"] == "implementing"
        assert kwargs["update_issue_labels"] is True

    def test_flags_forwarded_when_disabled(self, wf: SimpleNamespace) -> None:
        """With update_issue_labels=False the flag is forwarded as False."""
        wf.task.return_value = TaskOutcome(False, "error")

        assert run_implement_workflow(wf.project_dir, "claude") == 1

        kwargs = wf.handle.call_args.kwargs
        assert kwargs["update_issue_labels"] is False
        assert kwargs["post_issue_comments"] is False

    def test_timeout_sets_llm_timeout_label(self, wf: SimpleNamespace) -> None:
        """A task timeout maps to the llm_timeout label."""
        wf.task.return_value = TaskOutcome(False, "timeout")

        assert run_implement_workflow(wf.project_dir, "claude") == 1

        assert reported(wf.handle)[0].category == "llm_timeout"

    def test_ci_exhaustion_sets_ci_fix_needed_label(self, wf: SimpleNamespace) -> None:
        """CI still failing after the fix attempts maps to ci_fix_needed."""
        wf.ci.return_value = False

        assert run_implement_workflow(wf.project_dir, "claude") == 1

        failure, comment = reported(wf.handle)
        assert failure.category == "ci_fix_needed"
        assert failure.stage == "CI pipeline fix"
        assert "**Category:** Ci Fix Exhausted" in comment


class TestDeliberateFailurePathsThroughWorkflow:
    """End-to-end checks that deliberate failure paths label + comment correctly."""

    @patch.dict(
        "os.environ", {"BUILD_URL": "https://jenkins.example.com/job/2/console"}
    )
    def test_task_tracker_prep_failure_includes_build_url_and_elapsed(
        self, wf: SimpleNamespace
    ) -> None:
        """Task-tracker-prep failure labels task_tracker_prep_failed w/ build+elapsed."""
        wf.prepare.side_effect = TrackerPrepError(
            "task_tracker_prep_failed", "prep failed"
        )

        assert run_implement_workflow(wf.project_dir, "claude") == 1

        wf.handle.assert_called_once()
        failure, comment = reported(wf.handle)
        assert failure.category == "task_tracker_prep_failed"
        assert failure.elapsed_time is not None
        assert failure.elapsed_time >= 0
        assert "https://jenkins.example.com/job/2/console" in comment
        assert "**Category:** Task Tracker Prep Failed" in comment

    @patch.dict("os.environ", {}, clear=True)
    def test_build_url_absent_when_env_not_set(self, wf: SimpleNamespace) -> None:
        """No Build line in the comment when BUILD_URL env var is not set."""
        wf.prepare.side_effect = TrackerPrepError(
            "task_tracker_prep_failed", "prep failed"
        )

        assert run_implement_workflow(wf.project_dir, "claude") == 1

        wf.handle.assert_called_once()
        assert "**Build:**" not in reported(wf.handle)[1]

    @patch.dict(
        "os.environ", {"BUILD_URL": "https://jenkins.example.com/job/5/console"}
    )
    def test_timeout_failure_labels_llm_timeout_with_build_url(
        self, wf: SimpleNamespace
    ) -> None:
        """Timeout failure labels llm_timeout and carries build url + elapsed."""
        wf.task.return_value = TaskOutcome(False, "timeout")

        assert run_implement_workflow(wf.project_dir, "claude") == 1

        wf.handle.assert_called_once()
        failure, comment = reported(wf.handle)
        assert failure.category == "llm_timeout"
        assert failure.elapsed_time is not None
        assert failure.elapsed_time >= 0
        assert "https://jenkins.example.com/job/5/console" in comment


class TestRunImplementWorkflowFailureCategories:
    """Test that final-mypy and CI-analysis exceptions get the right category."""

    @patch(
        "mcp_coder.workflows.implement.steps.rescue_commit",
        new=MagicMock(return_value="pushed abc1234"),
    )
    @patch("mcp_coder.workflow_utils.failure_handling.handle_workflow_failure")
    @patch("mcp_coder.workflows.implement.steps.check_and_fix_ci", return_value=True)
    @patch("mcp_coder.workflows.implement.steps.run_finalisation", return_value=True)
    @patch(
        "mcp_coder.workflows.implement.steps.get_full_status",
        return_value={"staged": [], "modified": [], "untracked": []},
    )
    @patch("mcp_coder.workflows.implement.steps.run_formatters", return_value=True)
    @patch("mcp_coder.workflows.implement.steps.check_and_fix")
    @patch(
        "mcp_coder.workflows.implement.steps.prepare_llm_environment", return_value={}
    )
    @patch(
        "mcp_coder.workflows.implement.steps.get_current_branch_name",
        return_value="feature/test-branch",
    )
    @patch("mcp_coder.workflows.implement.steps.process_task_with_retry")
    @patch("mcp_coder.workflows.implement.steps.log_progress_summary")
    @patch("mcp_coder.workflows.implement.steps.prepare_task_tracker")
    @patch("mcp_coder.workflows.implement.steps.check_prerequisites")
    @patch("mcp_coder.workflows.implement.steps.check_main_branch")
    @patch("mcp_coder.workflows.implement.steps.check_git_clean")
    def test_final_mypy_timeout_categorized_as_llm_timeout(
        self,
        mock_check_git: MagicMock,
        mock_check_branch: MagicMock,
        mock_check_prereq: MagicMock,
        mock_prepare_tracker: MagicMock,
        mock_log_progress: MagicMock,
        mock_process_task: MagicMock,
        mock_get_branch: MagicMock,
        mock_prepare_env: MagicMock,
        mock_check_mypy: MagicMock,
        mock_run_formatters: MagicMock,
        mock_get_status: MagicMock,
        _mock_run_finalisation: MagicMock,
        mock_check_ci: MagicMock,
        mock_handle_failure: MagicMock,
    ) -> None:
        """A final-check timeout outcome is categorized to LLM_TIMEOUT."""
        mock_check_git.return_value = True
        mock_check_branch.return_value = True
        mock_check_prereq.return_value = True
        mock_prepare_tracker.return_value = True
        mock_process_task.side_effect = [
            TaskOutcome(True, "completed"),
            TaskOutcome(False, "no_tasks"),
        ]
        mock_check_mypy.return_value = CheckOutcome("timeout")

        result = run_implement_workflow(Path("/test/project"), "claude")

        assert result == 1
        mock_handle_failure.assert_called_once()
        failure_arg = mock_handle_failure.call_args[0][0]
        assert failure_arg.category == "llm_timeout"
        assert failure_arg.stage == "Final checks"

    @patch(
        "mcp_coder.workflows.implement.steps.rescue_commit",
        new=MagicMock(return_value="pushed abc1234"),
    )
    @patch("mcp_coder.workflow_utils.failure_handling.handle_workflow_failure")
    @patch("mcp_coder.workflows.implement.steps.check_and_fix_ci", return_value=True)
    @patch("mcp_coder.workflows.implement.steps.run_finalisation", return_value=True)
    @patch(
        "mcp_coder.workflows.implement.steps.get_full_status",
        return_value={"staged": [], "modified": [], "untracked": []},
    )
    @patch("mcp_coder.workflows.implement.steps.run_formatters", return_value=True)
    @patch("mcp_coder.workflows.implement.steps.check_and_fix")
    @patch(
        "mcp_coder.workflows.implement.steps.prepare_llm_environment", return_value={}
    )
    @patch(
        "mcp_coder.workflows.implement.steps.get_current_branch_name",
        return_value="feature/test-branch",
    )
    @patch("mcp_coder.workflows.implement.steps.process_task_with_retry")
    @patch("mcp_coder.workflows.implement.steps.log_progress_summary")
    @patch("mcp_coder.workflows.implement.steps.prepare_task_tracker")
    @patch("mcp_coder.workflows.implement.steps.check_prerequisites")
    @patch("mcp_coder.workflows.implement.steps.check_main_branch")
    @patch("mcp_coder.workflows.implement.steps.check_git_clean")
    def test_final_mypy_mcp_unavailable_categorized_as_mcp_unavailable(
        self,
        mock_check_git: MagicMock,
        mock_check_branch: MagicMock,
        mock_check_prereq: MagicMock,
        mock_prepare_tracker: MagicMock,
        mock_log_progress: MagicMock,
        mock_process_task: MagicMock,
        mock_get_branch: MagicMock,
        mock_prepare_env: MagicMock,
        mock_check_mypy: MagicMock,
        mock_run_formatters: MagicMock,
        mock_get_status: MagicMock,
        _mock_run_finalisation: MagicMock,
        mock_check_ci: MagicMock,
        mock_handle_failure: MagicMock,
    ) -> None:
        """A final-check mcp_unavailable outcome is categorized to MCP_UNAVAILABLE."""
        mock_check_git.return_value = True
        mock_check_branch.return_value = True
        mock_check_prereq.return_value = True
        mock_prepare_tracker.return_value = True
        mock_process_task.side_effect = [
            TaskOutcome(True, "completed"),
            TaskOutcome(False, "no_tasks"),
        ]
        mock_check_mypy.return_value = CheckOutcome("mcp_unavailable")

        result = run_implement_workflow(Path("/test/project"), "claude")

        assert result == 1
        mock_handle_failure.assert_called_once()
        failure_arg = mock_handle_failure.call_args[0][0]
        assert failure_arg.category == "mcp_unavailable"
        assert failure_arg.stage == "Final checks"

    @patch("mcp_coder.workflow_utils.failure_handling.handle_workflow_failure")
    @patch("mcp_coder.workflows.implement.steps.check_and_fix_ci")
    @patch("mcp_coder.workflows.implement.steps.run_finalisation", return_value=True)
    @patch(
        "mcp_coder.workflows.implement.steps.get_full_status",
        return_value={"staged": [], "modified": [], "untracked": []},
    )
    @patch("mcp_coder.workflows.implement.steps.run_formatters", return_value=True)
    @patch(
        "mcp_coder.workflows.implement.steps.check_and_fix",
        return_value=CheckOutcome("clean"),
    )
    @patch(
        "mcp_coder.workflows.implement.steps.prepare_llm_environment", return_value={}
    )
    @patch(
        "mcp_coder.workflows.implement.steps.get_current_branch_name",
        return_value="feature/test-branch",
    )
    @patch("mcp_coder.workflows.implement.steps.process_task_with_retry")
    @patch("mcp_coder.workflows.implement.steps.log_progress_summary")
    @patch("mcp_coder.workflows.implement.steps.prepare_task_tracker")
    @patch("mcp_coder.workflows.implement.steps.check_prerequisites")
    @patch("mcp_coder.workflows.implement.steps.check_main_branch")
    @patch("mcp_coder.workflows.implement.steps.check_git_clean")
    def test_ci_analysis_timeout_categorized_as_llm_timeout(
        self,
        mock_check_git: MagicMock,
        mock_check_branch: MagicMock,
        mock_check_prereq: MagicMock,
        mock_prepare_tracker: MagicMock,
        mock_log_progress: MagicMock,
        mock_process_task: MagicMock,
        mock_get_branch: MagicMock,
        mock_prepare_env: MagicMock,
        mock_check_mypy: MagicMock,
        mock_run_formatters: MagicMock,
        mock_get_status: MagicMock,
        _mock_run_finalisation: MagicMock,
        mock_check_ci: MagicMock,
        mock_handle_failure: MagicMock,
    ) -> None:
        """A CI-analysis LLMTimeoutError propagates and is categorized to LLM_TIMEOUT."""
        from mcp_coder.llm.interface import LLMTimeoutError

        mock_check_git.return_value = True
        mock_check_branch.return_value = True
        mock_check_prereq.return_value = True
        mock_prepare_tracker.return_value = True
        mock_process_task.side_effect = [
            TaskOutcome(True, "completed"),
            TaskOutcome(False, "no_tasks"),
        ]
        mock_check_ci.side_effect = LLMTimeoutError("timed out")

        result = run_implement_workflow(Path("/test/project"), "claude")

        assert result == 1
        mock_handle_failure.assert_called_once()
        failure_arg = mock_handle_failure.call_args[0][0]
        assert failure_arg.category == "llm_timeout"
        assert failure_arg.stage == "CI pipeline analysis"

    @patch("mcp_coder.workflow_utils.failure_handling.handle_workflow_failure")
    @patch("mcp_coder.workflows.implement.steps.check_and_fix_ci")
    @patch("mcp_coder.workflows.implement.steps.run_finalisation", return_value=True)
    @patch(
        "mcp_coder.workflows.implement.steps.get_full_status",
        return_value={"staged": [], "modified": [], "untracked": []},
    )
    @patch("mcp_coder.workflows.implement.steps.run_formatters", return_value=True)
    @patch(
        "mcp_coder.workflows.implement.steps.check_and_fix",
        return_value=CheckOutcome("clean"),
    )
    @patch(
        "mcp_coder.workflows.implement.steps.prepare_llm_environment", return_value={}
    )
    @patch(
        "mcp_coder.workflows.implement.steps.get_current_branch_name",
        return_value="feature/test-branch",
    )
    @patch("mcp_coder.workflows.implement.steps.process_task_with_retry")
    @patch("mcp_coder.workflows.implement.steps.log_progress_summary")
    @patch("mcp_coder.workflows.implement.steps.prepare_task_tracker")
    @patch("mcp_coder.workflows.implement.steps.check_prerequisites")
    @patch("mcp_coder.workflows.implement.steps.check_main_branch")
    @patch("mcp_coder.workflows.implement.steps.check_git_clean")
    def test_ci_analysis_mcp_unavailable_categorized_as_mcp_unavailable(
        self,
        mock_check_git: MagicMock,
        mock_check_branch: MagicMock,
        mock_check_prereq: MagicMock,
        mock_prepare_tracker: MagicMock,
        mock_log_progress: MagicMock,
        mock_process_task: MagicMock,
        mock_get_branch: MagicMock,
        mock_prepare_env: MagicMock,
        mock_check_mypy: MagicMock,
        mock_run_formatters: MagicMock,
        mock_get_status: MagicMock,
        _mock_run_finalisation: MagicMock,
        mock_check_ci: MagicMock,
        mock_handle_failure: MagicMock,
    ) -> None:
        """A CI-analysis McpServersUnavailableError is categorized to MCP_UNAVAILABLE."""
        from mcp_coder.llm.providers.claude.claude_code_cli import (
            McpServersUnavailableError,
        )

        mock_check_git.return_value = True
        mock_check_branch.return_value = True
        mock_check_prereq.return_value = True
        mock_prepare_tracker.return_value = True
        mock_process_task.side_effect = [
            TaskOutcome(True, "completed"),
            TaskOutcome(False, "no_tasks"),
        ]
        mock_check_ci.side_effect = McpServersUnavailableError(
            "MCP servers unavailable",
            {"mcp-tools-py": "failed"},
        )

        result = run_implement_workflow(Path("/test/project"), "claude")

        assert result == 1
        mock_handle_failure.assert_called_once()
        failure_arg = mock_handle_failure.call_args[0][0]
        assert failure_arg.category == "mcp_unavailable"
        assert failure_arg.stage == "CI pipeline analysis"

    @patch("mcp_coder.workflow_utils.failure_handling.handle_workflow_failure")
    @patch("mcp_coder.workflows.implement.steps.check_and_fix_ci")
    @patch("mcp_coder.workflows.implement.steps.run_finalisation", return_value=True)
    @patch(
        "mcp_coder.workflows.implement.steps.get_full_status",
        return_value={"staged": [], "modified": [], "untracked": []},
    )
    @patch("mcp_coder.workflows.implement.steps.run_formatters", return_value=True)
    @patch(
        "mcp_coder.workflows.implement.steps.check_and_fix",
        return_value=CheckOutcome("clean"),
    )
    @patch(
        "mcp_coder.workflows.implement.steps.prepare_llm_environment", return_value={}
    )
    @patch(
        "mcp_coder.workflows.implement.steps.get_current_branch_name",
        return_value="feature/test-branch",
    )
    @patch("mcp_coder.workflows.implement.steps.process_task_with_retry")
    @patch("mcp_coder.workflows.implement.steps.log_progress_summary")
    @patch("mcp_coder.workflows.implement.steps.prepare_task_tracker")
    @patch("mcp_coder.workflows.implement.steps.check_prerequisites")
    @patch("mcp_coder.workflows.implement.steps.check_main_branch")
    @patch("mcp_coder.workflows.implement.steps.check_git_clean")
    def test_ci_fix_push_rejected_categorized_as_ci_fix_needed(
        self,
        mock_check_git: MagicMock,
        mock_check_branch: MagicMock,
        mock_check_prereq: MagicMock,
        mock_prepare_tracker: MagicMock,
        mock_log_progress: MagicMock,
        mock_process_task: MagicMock,
        mock_get_branch: MagicMock,
        mock_prepare_env: MagicMock,
        mock_check_mypy: MagicMock,
        mock_run_formatters: MagicMock,
        mock_get_status: MagicMock,
        _mock_run_finalisation: MagicMock,
        mock_check_ci: MagicMock,
        mock_handle_failure: MagicMock,
    ) -> None:
        """A PushRejectedError from the CI loop is reported as branch_moved."""
        from mcp_coder.workflow_steps.commit import PushRejectedError

        mock_check_git.return_value = True
        mock_check_branch.return_value = True
        mock_check_prereq.return_value = True
        mock_prepare_tracker.return_value = True
        mock_process_task.side_effect = [
            TaskOutcome(True, "completed"),
            TaskOutcome(False, "no_tasks"),
        ]
        mock_check_ci.side_effect = PushRejectedError("Push rejected")

        result = run_implement_workflow(Path("/test/project"), "claude")

        assert result == 1
        mock_handle_failure.assert_called_once()
        failure_arg = mock_handle_failure.call_args[0][0]
        assert failure_arg.category == "ci_fix_needed"
        assert failure_arg.stage == "CI pipeline fix"
        comment = mock_handle_failure.call_args[0][1]
        assert "**Category:** Branch Moved" in comment
        assert "**Error:** Push rejected" in comment
        assert "status-05:plan-ready" in comment
