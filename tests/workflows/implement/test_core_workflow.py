"""Tests for implement workflow orchestration (label transitions)."""

import logging
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.workflow_steps.commit import BRANCH_MOVED_NEXT_STEP, PushRejectedError
from mcp_coder.workflow_steps.rebase import RebaseOutcome
from mcp_coder.workflow_utils.failure_handling import log_failure_banner
from mcp_coder.workflow_utils.task_tracker import TASK_TRACKER_TEMPLATE
from mcp_coder.workflows.implement.check_loop import CheckOutcome
from mcp_coder.workflows.implement.core import run_implement_workflow
from mcp_coder.workflows.implement.task_processing import TaskOutcome
from mcp_coder.workflows.implement.task_tracker_prep import (
    TrackerPrepError,
    log_progress_summary,
    prepare_task_tracker,
)
from mcp_coder.workflows.utils import resolve_project_dir

# Deliberate failures (reported by the runtime) and the SIGTERM / unexpected-exit
# net in run_guarded share this handler.
_HANDLER = "mcp_coder.workflow_utils.failure_handling.handle_workflow_failure"


@pytest.fixture(autouse=True)
def _stub_final_check() -> Iterator[None]:
    """Stub the final check stage, which runs even when no task was completed."""
    with (
        patch(
            "mcp_coder.workflows.implement.steps.check_and_fix",
            return_value=CheckOutcome("clean"),
        ),
        patch("mcp_coder.workflows.implement.steps.run_formatters", return_value=True),
        patch(
            "mcp_coder.workflows.implement.steps.get_full_status",
            return_value={"staged": [], "modified": [], "untracked": []},
        ),
    ):
        yield


# Reusable LLMResponseDict mock value
def _make_llm_response(text: str = "LLM response text") -> dict[str, Any]:
    return {
        "text": text,
        "session_id": "test-session",
        "version": "1.0",
        "timestamp": "2025-01-01T00:00:00",
        "provider": "claude",
        "raw_response": {},
    }


class TestIntegration:
    """Integration tests for core workflow orchestration."""

    @pytest.mark.skipif(
        sys.platform.startswith("linux"),
        reason="Log capture behaves differently on Linux",
    )
    @patch(
        "mcp_coder.workflows.implement.steps.get_current_branch_name",
        return_value=None,
    )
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
    @patch("mcp_coder.workflows.implement.steps.process_task_with_retry")
    @patch("mcp_coder.workflows.implement.task_tracker_prep.get_step_progress")
    @patch("mcp_coder.workflows.implement.task_tracker_prep.commit_paths")
    @patch("mcp_coder.workflows.implement.task_tracker_prep.get_full_status")
    @patch("mcp_coder.workflows.implement.task_tracker_prep.store_session")
    @patch("mcp_coder.workflows.implement.task_tracker_prep.prompt_llm")
    @patch("mcp_coder.workflows.implement.task_tracker_prep.get_prompt")
    @patch("mcp_coder.workflows.implement.task_tracker_prep.prepare_llm_environment")
    @patch("mcp_coder.workflows.implement.steps.check_prerequisites")
    @patch("mcp_coder.workflows.implement.steps.check_main_branch")
    @patch("mcp_coder.workflows.implement.steps.check_git_clean")
    def test_full_workflow_success(
        self,
        mock_check_git: MagicMock,
        mock_check_branch: MagicMock,
        mock_check_prereq: MagicMock,
        mock_prepare_env: MagicMock,
        mock_get_prompt: MagicMock,
        mock_prompt_llm: MagicMock,
        mock_store_session: MagicMock,
        mock_get_status: MagicMock,
        mock_commit: MagicMock,
        mock_get_progress: MagicMock,
        mock_process_task: MagicMock,
        _mock_check_mypy: MagicMock,
        _mock_run_formatters: MagicMock,
        _mock_core_status: MagicMock,
        _mock_run_finalisation: MagicMock,
        _mock_get_branch: MagicMock,
        tmp_path: Path,
    ) -> None:
        """Test complete workflow execution from start to finish."""
        # Create steps directory and an empty tracker for prepare_task_tracker
        steps_dir = tmp_path / "pr_info" / "steps"
        steps_dir.mkdir(parents=True)
        tracker = tmp_path / "pr_info" / "TASK_TRACKER.md"
        tracker.write_text(TASK_TRACKER_TEMPLATE, encoding="utf-8")

        # Setup prerequisite checks
        mock_check_git.return_value = True
        mock_check_branch.return_value = True
        mock_check_prereq.return_value = True

        # Setup task tracker preparation: the LLM populates the tracker
        def populate(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
            tracker.write_text(
                "## Tasks\n\n### Step 1: Setup\n- [ ] Task 1\n\n"
                "## Pull Request\n- [ ] PR review\n",
                encoding="utf-8",
            )
            return _make_llm_response("LLM updated task tracker")

        mock_prepare_env.return_value = {
            "MCP_CODER_PROJECT_DIR": str(tmp_path),
            "MCP_CODER_VENV_DIR": str(tmp_path / ".venv"),
        }
        mock_get_prompt.return_value = "Task tracker update prompt"
        mock_prompt_llm.side_effect = populate
        mock_get_status.return_value = {
            "staged": [],
            "modified": ["pr_info/TASK_TRACKER.md"],
            "untracked": [],
        }
        mock_commit.return_value = {"success": True, "commit_hash": "abc123"}

        # Setup progress tracking
        mock_get_progress.return_value = {
            "Step 1": {
                "total": 2,
                "completed": 1,
                "incomplete": 1,
                "incomplete_tasks": ["Task 1"],
            }
        }

        # Setup task processing - complete one task then finish
        mock_process_task.side_effect = [
            TaskOutcome(True, "completed"),
            TaskOutcome(False, "no_tasks"),
        ]

        result = run_implement_workflow(tmp_path, "claude")

        # Verify successful completion
        assert result == 0

        # Verify all workflow phases executed
        mock_check_git.assert_called_once_with(tmp_path)
        mock_check_branch.assert_called_once_with(tmp_path)
        mock_check_prereq.assert_called_once_with(tmp_path)

        # Verify task tracker was prepared
        mock_get_prompt.assert_called_once()
        mock_prompt_llm.assert_called_once()
        mock_commit.assert_called_once()

        # Verify task processing
        assert mock_process_task.call_count == 2

    def test_resolve_project_dir_real_filesystem(self, tmp_path: Path) -> None:
        """Test resolve_project_dir with real filesystem operations."""
        # Create a valid git repository structure
        git_dir = tmp_path / ".git"
        git_dir.mkdir()

        # Test with absolute path (skip relative path test since tmp_path may not be under cwd)
        result = resolve_project_dir(str(tmp_path))
        assert result == tmp_path

    def test_error_recovery_workflow(self, tmp_path: Path) -> None:
        """Test workflow behavior during various error conditions."""
        # Test without .git directory
        with pytest.raises(ValueError, match="not a git repository"):
            resolve_project_dir(str(tmp_path))

        # Test with .git directory but no steps
        git_dir = tmp_path / ".git"
        git_dir.mkdir()

        with pytest.raises(TrackerPrepError):
            prepare_task_tracker(tmp_path, "claude")

        # Test progress logging without data
        log_progress_summary(tmp_path)  # Should not raise exception


class TestRunImplementWorkflowLabelTransitions:
    """Test that labels always transition on success/failure."""

    @patch("mcp_coder.workflows.implement.definition.get_repo_flag")
    @patch("mcp_coder.workflow_utils.runtime.apply_final_label", return_value=0)
    @patch("mcp_coder.workflows.implement.steps.check_and_fix_ci")
    @patch("mcp_coder.workflows.implement.steps.run_finalisation")
    @patch("mcp_coder.workflows.implement.steps.log_progress_summary")
    @patch("mcp_coder.workflows.implement.steps.process_task_with_retry")
    @patch("mcp_coder.workflows.implement.steps.prepare_task_tracker")
    @patch("mcp_coder.workflows.implement.steps._attempt_rebase_and_push")
    @patch("mcp_coder.workflows.implement.steps.check_prerequisites")
    @patch("mcp_coder.workflows.implement.steps.check_main_branch")
    @patch("mcp_coder.workflows.implement.steps.check_git_clean")
    @patch("mcp_coder.workflows.implement.steps.get_current_branch_name")
    def test_success_updates_label_when_update_issue_labels_enabled(
        self,
        mock_branch: MagicMock,
        mock_git_clean: MagicMock,
        mock_main_branch: MagicMock,
        mock_prereq: MagicMock,
        mock_rebase: MagicMock,
        mock_prepare: MagicMock,
        mock_process: MagicMock,
        mock_progress: MagicMock,
        mock_finalise: MagicMock,
        mock_ci: MagicMock,
        mock_update_label: MagicMock,
        mock_get_repo_flag: MagicMock,
    ) -> None:
        """Flag off: on success the label transitions to code_review."""
        mock_git_clean.return_value = True
        mock_main_branch.return_value = True
        mock_prereq.return_value = True
        mock_rebase.return_value = RebaseOutcome("ok")
        mock_prepare.return_value = True
        mock_process.return_value = TaskOutcome(False, "no_tasks")
        mock_finalise.return_value = True
        mock_branch.return_value = "189-feature"
        mock_ci.return_value = True
        mock_get_repo_flag.return_value = False

        result = run_implement_workflow(
            Path("/project"), "claude", update_issue_labels=True
        )

        assert result == 0
        mock_update_label.assert_called_once_with(
            Path("/project"), "implementing", "code_review"
        )

    @patch(_HANDLER)
    @patch("mcp_coder.workflows.implement.definition.get_repo_flag", return_value=False)
    @patch("mcp_coder.workflow_utils.runtime.apply_final_label", return_value=1)
    @patch("mcp_coder.workflows.implement.steps.check_and_fix_ci", return_value=True)
    @patch("mcp_coder.workflows.implement.steps.run_finalisation", return_value=True)
    @patch("mcp_coder.workflows.implement.steps.log_progress_summary")
    @patch("mcp_coder.workflows.implement.steps.process_task_with_retry")
    @patch(
        "mcp_coder.workflows.implement.steps.prepare_task_tracker", return_value=True
    )
    @patch(
        "mcp_coder.workflows.implement.steps._attempt_rebase_and_push",
        return_value=RebaseOutcome("ok"),
    )
    @patch("mcp_coder.workflows.implement.steps.check_prerequisites", return_value=True)
    @patch("mcp_coder.workflows.implement.steps.check_main_branch", return_value=True)
    @patch("mcp_coder.workflows.implement.steps.check_git_clean", return_value=True)
    @patch(
        "mcp_coder.workflows.implement.steps.get_current_branch_name",
        return_value="189-feature",
    )
    def test_final_label_failure_returns_1_without_net(
        self,
        _mock_branch: MagicMock,
        _mock_git_clean: MagicMock,
        _mock_main_branch: MagicMock,
        _mock_prereq: MagicMock,
        _mock_rebase: MagicMock,
        _mock_prepare: MagicMock,
        mock_process: MagicMock,
        _mock_progress: MagicMock,
        _mock_finalise: MagicMock,
        _mock_ci: MagicMock,
        mock_update_label: MagicMock,
        _mock_get_repo_flag: MagicMock,
        mock_net: MagicMock,
    ) -> None:
        """A failed final label → exit 1, run_guarded's net stays silent."""
        mock_process.return_value = TaskOutcome(False, "no_tasks")

        result = run_implement_workflow(
            Path("/project"), "claude", update_issue_labels=True
        )

        assert result == 1
        mock_update_label.assert_called_once()
        mock_net.assert_not_called()

    @patch("mcp_coder.workflows.implement.definition.get_repo_flag")
    @patch("mcp_coder.workflow_utils.runtime.apply_final_label", return_value=0)
    @patch("mcp_coder.workflows.implement.steps.check_and_fix_ci")
    @patch("mcp_coder.workflows.implement.steps.run_finalisation")
    @patch("mcp_coder.workflows.implement.steps.log_progress_summary")
    @patch("mcp_coder.workflows.implement.steps.process_task_with_retry")
    @patch("mcp_coder.workflows.implement.steps.prepare_task_tracker")
    @patch("mcp_coder.workflows.implement.steps._attempt_rebase_and_push")
    @patch("mcp_coder.workflows.implement.steps.check_prerequisites")
    @patch("mcp_coder.workflows.implement.steps.check_main_branch")
    @patch("mcp_coder.workflows.implement.steps.check_git_clean")
    @patch("mcp_coder.workflows.implement.steps.get_current_branch_name")
    def test_success_updates_label_to_bot_when_auto_review_enabled(
        self,
        mock_branch: MagicMock,
        mock_git_clean: MagicMock,
        mock_main_branch: MagicMock,
        mock_prereq: MagicMock,
        mock_rebase: MagicMock,
        mock_prepare: MagicMock,
        mock_process: MagicMock,
        mock_progress: MagicMock,
        mock_finalise: MagicMock,
        mock_ci: MagicMock,
        mock_update_label: MagicMock,
        mock_get_repo_flag: MagicMock,
    ) -> None:
        """Flag on: on success the label transitions to code_review_bot."""
        mock_git_clean.return_value = True
        mock_main_branch.return_value = True
        mock_prereq.return_value = True
        mock_rebase.return_value = RebaseOutcome("ok")
        mock_prepare.return_value = True
        mock_process.return_value = TaskOutcome(False, "no_tasks")
        mock_finalise.return_value = True
        mock_branch.return_value = "189-feature"
        mock_ci.return_value = True
        mock_get_repo_flag.return_value = True

        result = run_implement_workflow(
            Path("/project"), "claude", update_issue_labels=True
        )

        assert result == 0
        mock_get_repo_flag.assert_called_once_with(
            Path("/project"), "auto_review_implementation"
        )
        mock_update_label.assert_called_once_with(
            Path("/project"), "implementing", "code_review_bot"
        )

    @patch("mcp_coder.workflow_utils.runtime.apply_final_label")
    @patch("mcp_coder.workflows.implement.steps.check_and_fix_ci")
    @patch("mcp_coder.workflows.implement.steps.run_finalisation")
    @patch("mcp_coder.workflows.implement.steps.log_progress_summary")
    @patch("mcp_coder.workflows.implement.steps.process_task_with_retry")
    @patch("mcp_coder.workflows.implement.steps.prepare_task_tracker")
    @patch("mcp_coder.workflows.implement.steps._attempt_rebase_and_push")
    @patch("mcp_coder.workflows.implement.steps.check_prerequisites")
    @patch("mcp_coder.workflows.implement.steps.check_main_branch")
    @patch("mcp_coder.workflows.implement.steps.check_git_clean")
    @patch("mcp_coder.workflows.implement.steps.get_current_branch_name")
    def test_success_skips_label_when_update_issue_labels_disabled(
        self,
        mock_branch: MagicMock,
        mock_git_clean: MagicMock,
        mock_main_branch: MagicMock,
        mock_prereq: MagicMock,
        mock_rebase: MagicMock,
        mock_prepare: MagicMock,
        mock_process: MagicMock,
        mock_progress: MagicMock,
        mock_finalise: MagicMock,
        mock_ci: MagicMock,
        mock_apply_label: MagicMock,
    ) -> None:
        """On success with update_issue_labels=False, label is not updated."""
        mock_git_clean.return_value = True
        mock_main_branch.return_value = True
        mock_prereq.return_value = True
        mock_rebase.return_value = RebaseOutcome("ok")
        mock_prepare.return_value = True
        mock_process.return_value = TaskOutcome(False, "no_tasks")
        mock_finalise.return_value = True
        mock_branch.return_value = "189-feature"
        mock_ci.return_value = True

        result = run_implement_workflow(
            Path("/project"), "claude", update_issue_labels=False
        )

        assert result == 0
        mock_apply_label.assert_not_called()

    @patch("mcp_coder.workflow_utils.runtime.apply_final_label", return_value=0)
    @patch("mcp_coder.workflows.implement.steps.check_and_fix_ci", return_value=True)
    @patch("mcp_coder.workflows.implement.steps.run_finalisation", return_value=True)
    @patch("mcp_coder.workflows.implement.steps.log_progress_summary")
    @patch("mcp_coder.workflows.implement.steps.process_task_with_retry")
    @patch(
        "mcp_coder.workflows.implement.steps.prepare_task_tracker", return_value=True
    )
    @patch(
        "mcp_coder.workflows.implement.steps._attempt_rebase_and_push",
        return_value=RebaseOutcome("dirty_tree"),
    )
    @patch("mcp_coder.workflows.implement.steps.check_prerequisites", return_value=True)
    @patch("mcp_coder.workflows.implement.steps.check_main_branch", return_value=True)
    @patch("mcp_coder.workflows.implement.steps.check_git_clean", return_value=True)
    @patch(
        "mcp_coder.workflows.implement.steps.get_current_branch_name",
        return_value="189-feature",
    )
    def test_rebase_outcome_reason_logged_and_workflow_continues(
        self,
        _mock_branch: MagicMock,
        _mock_git_clean: MagicMock,
        _mock_main_branch: MagicMock,
        _mock_prereq: MagicMock,
        _mock_rebase: MagicMock,
        _mock_prepare: MagicMock,
        mock_process: MagicMock,
        _mock_progress: MagicMock,
        _mock_finalise: MagicMock,
        _mock_ci: MagicMock,
        _mock_apply_label: MagicMock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """A failed rebase is logged with its reason and never blocks the run."""
        mock_process.return_value = TaskOutcome(False, "no_tasks")

        with caplog.at_level(logging.DEBUG):
            result = run_implement_workflow(Path("/project"), "claude")

        assert result == 0
        warnings = [
            r.getMessage() for r in caplog.records if r.levelno == logging.WARNING
        ]
        assert (
            "Before implementing: uncommitted changes in the working tree;"
            " continuing without rebase"
        ) in warnings
        mock_process.assert_called()

    @patch(_HANDLER)
    @patch("mcp_coder.workflows.implement.steps.check_prerequisites")
    @patch("mcp_coder.workflows.implement.steps.check_main_branch")
    @patch("mcp_coder.workflows.implement.steps.check_git_clean")
    def test_prerequisite_failures_dont_change_labels(
        self,
        mock_git_clean: MagicMock,
        mock_main_branch: MagicMock,
        mock_prereq: MagicMock,
        mock_handle_failure: MagicMock,
    ) -> None:
        """Prerequisite failures return 1 without calling failure handler."""
        mock_git_clean.return_value = False

        result = run_implement_workflow(Path("/project"), "claude")

        assert result == 1
        mock_handle_failure.assert_not_called()


class TestNoPostErrorProgressDisplay:
    """Verify post-error progress display is removed."""

    @patch(_HANDLER)
    @patch("mcp_coder.workflows.implement.steps.log_progress_summary")
    @patch("mcp_coder.workflows.implement.steps.process_task_with_retry")
    @patch("mcp_coder.workflows.implement.steps.prepare_task_tracker")
    @patch("mcp_coder.workflows.implement.steps._attempt_rebase_and_push")
    @patch("mcp_coder.workflows.implement.steps.check_prerequisites")
    @patch("mcp_coder.workflows.implement.steps.check_main_branch")
    @patch("mcp_coder.workflows.implement.steps.check_git_clean")
    def test_no_progress_summary_after_error(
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
        """After error, log_progress_summary is only called once (initial), not after error."""
        mock_git_clean.return_value = True
        mock_main_branch.return_value = True
        mock_prereq.return_value = True
        mock_rebase.return_value = RebaseOutcome("ok")
        mock_prepare.return_value = True
        mock_process.return_value = TaskOutcome(False, "error")

        result = run_implement_workflow(Path("/project"), "claude")

        assert result == 1
        # log_progress_summary called once for initial display (Step 3)
        # NOT called again after error (post-error display removed)
        mock_progress.assert_called_once()
        mock_handle_failure.assert_called_once()


class TestBranchMovedNextStep:
    """The branch_moved next step is in the comment only, never in the banner."""

    @patch(_HANDLER)
    @patch(
        "mcp_coder.workflows.implement.steps.check_and_fix_ci",
        side_effect=PushRejectedError("Push rejected"),
    )
    @patch("mcp_coder.workflows.implement.steps.run_finalisation", return_value=True)
    @patch("mcp_coder.workflows.implement.steps.log_progress_summary")
    @patch(
        "mcp_coder.workflows.implement.steps.process_task_with_retry",
        return_value=TaskOutcome(False, "no_tasks"),
    )
    @patch("mcp_coder.workflows.implement.steps.prepare_task_tracker")
    @patch(
        "mcp_coder.workflows.implement.steps._attempt_rebase_and_push",
        return_value=RebaseOutcome("ok"),
    )
    @patch("mcp_coder.workflows.implement.steps.check_prerequisites", return_value=True)
    @patch("mcp_coder.workflows.implement.steps.check_main_branch", return_value=True)
    @patch("mcp_coder.workflows.implement.steps.check_git_clean", return_value=True)
    @patch(
        "mcp_coder.workflows.implement.steps.get_current_branch_name",
        return_value="189-feature",
    )
    def test_banner_has_no_next_step_while_comment_has(
        self,
        _mock_branch: MagicMock,
        _mock_git_clean: MagicMock,
        _mock_main_branch: MagicMock,
        _mock_prereq: MagicMock,
        _mock_rebase: MagicMock,
        _mock_prepare: MagicMock,
        _mock_process: MagicMock,
        _mock_progress: MagicMock,
        _mock_finalise: MagicMock,
        _mock_ci: MagicMock,
        mock_handle: MagicMock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """The banner logs no Next step line; the comment carries it."""
        mock_handle.side_effect = lambda failure, *_a, **_k: log_failure_banner(failure)

        with caplog.at_level(logging.ERROR):
            result = run_implement_workflow(Path("/project"), "claude")

        assert result == 1
        mock_handle.assert_called_once()
        comment = mock_handle.call_args[0][1]
        assert f"**Next step:** {BRANCH_MOVED_NEXT_STEP}" in comment
        assert "WORKFLOW FAILED" in caplog.text
        assert "Next step:" not in caplog.text
