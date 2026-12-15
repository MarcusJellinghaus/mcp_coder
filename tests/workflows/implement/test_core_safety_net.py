"""Tests for the run_guarded safety net around run_implement_workflow."""

import os
from collections.abc import Iterator
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.workflows.implement.check_loop import CheckOutcome
from mcp_coder.workflows.implement.core import run_implement_workflow
from mcp_coder.workflows.implement.task_processing import TaskOutcome
from mcp_coder.workflows.implement.task_tracker_prep import TrackerPrepError

from .conftest import reported

# Deliberate failures (reported by the runtime) and the SIGTERM / unexpected-exit
# net in run_guarded share this handler; the comment heading tells them apart
# ("Failed" vs "Crashed").
_NET_HANDLER = "mcp_coder.workflow_utils.failure_handling.handle_workflow_failure"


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


class TestWorkflowSafetyNet:
    """Tests for the run_guarded safety net wrapping run_implement_workflow."""

    @patch(_NET_HANDLER)
    @patch(
        "mcp_coder.workflows.implement.steps.prepare_task_tracker",
        side_effect=RuntimeError("unexpected"),
    )
    @patch("mcp_coder.workflows.implement.steps._attempt_rebase_and_push")
    @patch("mcp_coder.workflows.implement.steps.check_prerequisites", return_value=True)
    @patch("mcp_coder.workflows.implement.steps.check_main_branch", return_value=True)
    @patch("mcp_coder.workflows.implement.steps.check_git_clean", return_value=True)
    def test_safety_net_fires_on_unexpected_exception(
        self,
        mock_git_clean: MagicMock,
        mock_main_branch: MagicMock,
        mock_prereq: MagicMock,
        mock_rebase: MagicMock,
        mock_prepare: MagicMock,
        mock_handle: MagicMock,
    ) -> None:
        """Safety net fires on unexpected exception to post GitHub comment and set label."""
        result = run_implement_workflow(Path("/fake"), "claude")

        assert result == 1
        mock_handle.assert_called_once()
        assert mock_handle.call_args[0][0].category == "implementing_failed"

    @patch(_NET_HANDLER)
    @patch("mcp_coder.workflow_utils.runtime.apply_final_label", return_value=0)
    @patch("mcp_coder.workflows.implement.steps.check_and_fix_ci", return_value=True)
    @patch(
        "mcp_coder.workflows.implement.steps.get_current_branch_name",
        return_value="feat-123",
    )
    @patch("mcp_coder.workflows.implement.steps.run_finalisation", return_value=True)
    @patch(
        "mcp_coder.workflows.implement.steps.process_task_with_retry",
        return_value=TaskOutcome(False, "no_tasks"),
    )
    @patch(
        "mcp_coder.workflows.implement.task_tracker_prep.get_step_progress",
        return_value={},
    )
    @patch("mcp_coder.workflows.implement.steps.log_progress_summary")
    @patch(
        "mcp_coder.workflows.implement.steps.prepare_task_tracker", return_value=True
    )
    @patch("mcp_coder.workflows.implement.steps._attempt_rebase_and_push")
    @patch("mcp_coder.workflows.implement.steps.check_prerequisites", return_value=True)
    @patch("mcp_coder.workflows.implement.steps.check_main_branch", return_value=True)
    @patch("mcp_coder.workflows.implement.steps.check_git_clean", return_value=True)
    def test_safety_net_does_not_fire_on_normal_success(
        self,
        mock_git_clean: MagicMock,
        mock_main_branch: MagicMock,
        mock_prereq: MagicMock,
        mock_rebase: MagicMock,
        mock_prepare: MagicMock,
        mock_progress: MagicMock,
        _mock_step_progress: MagicMock,
        mock_process: MagicMock,
        _mock_finalisation: MagicMock,
        mock_branch: MagicMock,
        mock_ci: MagicMock,
        _mock_apply_label: MagicMock,
        mock_handle: MagicMock,
    ) -> None:
        """Safety net does NOT fire when workflow completes successfully."""
        result = run_implement_workflow(Path("/fake"), "claude")

        assert result == 0
        mock_handle.assert_not_called()

    @patch(_NET_HANDLER)
    @patch(
        "mcp_coder.workflows.implement.steps.prepare_task_tracker",
        side_effect=TrackerPrepError("task_tracker_prep_failed", "prep failed"),
    )
    @patch("mcp_coder.workflows.implement.steps._attempt_rebase_and_push")
    @patch("mcp_coder.workflows.implement.steps.check_prerequisites", return_value=True)
    @patch("mcp_coder.workflows.implement.steps.check_main_branch", return_value=True)
    @patch("mcp_coder.workflows.implement.steps.check_git_clean", return_value=True)
    def test_safety_net_does_not_double_handle(
        self,
        mock_git_clean: MagicMock,
        mock_main_branch: MagicMock,
        mock_prereq: MagicMock,
        mock_rebase: MagicMock,
        mock_prepare: MagicMock,
        mock_handle: MagicMock,
    ) -> None:
        """A deliberate failure is reported once as Failed; the net stays silent."""
        result = run_implement_workflow(Path("/fake"), "claude")

        assert result == 1
        mock_handle.assert_called_once()
        failure, comment = reported(mock_handle)
        assert failure.stage == "Task tracker preparation"
        assert comment.splitlines()[0] == "## ❌ Implementation Failed"

    @patch(_NET_HANDLER)
    @patch(
        "mcp_coder.workflows.implement.steps.prepare_task_tracker",
        side_effect=TrackerPrepError("general", "line 5: orphan checkbox"),
    )
    @patch("mcp_coder.workflows.implement.steps._attempt_rebase_and_push")
    @patch("mcp_coder.workflows.implement.steps.check_prerequisites", return_value=True)
    @patch("mcp_coder.workflows.implement.steps.check_main_branch", return_value=True)
    @patch("mcp_coder.workflows.implement.steps.check_git_clean", return_value=True)
    def test_tracker_prep_error_routes_reason_and_stage(
        self,
        mock_git_clean: MagicMock,
        mock_main_branch: MagicMock,
        mock_prereq: MagicMock,
        mock_rebase: MagicMock,
        mock_prepare: MagicMock,
        mock_handle: MagicMock,
    ) -> None:
        """TrackerPrepError reason/stage/message reach the reported failure."""
        result = run_implement_workflow(Path("/fake"), "claude")

        assert result == 1
        mock_handle.assert_called_once()
        failure, comment = reported(mock_handle)
        assert failure.category == "implementing_failed"
        assert "**Category:** General" in comment
        assert failure.stage == "Task tracker validation"
        assert failure.message == "line 5: orphan checkbox"

    @patch(_NET_HANDLER)
    @patch(
        "mcp_coder.workflows.implement.steps.prepare_task_tracker",
        side_effect=RuntimeError("boom"),
    )
    @patch("mcp_coder.workflows.implement.steps._attempt_rebase_and_push")
    @patch("mcp_coder.workflows.implement.steps.check_prerequisites", return_value=True)
    @patch("mcp_coder.workflows.implement.steps.check_main_branch", return_value=True)
    @patch("mcp_coder.workflows.implement.steps.check_git_clean", return_value=True)
    @patch.dict(os.environ, {"BUILD_URL": "https://jenkins.example.com/job/1/console"})
    def test_caught_exception_triggers_safety_net(
        self,
        mock_git_clean: MagicMock,
        mock_main_branch: MagicMock,
        mock_prereq: MagicMock,
        mock_rebase: MagicMock,
        mock_prepare: MagicMock,
        mock_handle: MagicMock,
    ) -> None:
        """Unexpected exception allows safety net to fire for GitHub reporting."""
        with patch(
            "mcp_coder.workflows.implement.definition.get_diff_stat",
            return_value="",
        ):
            result = run_implement_workflow(Path("/fake"), "claude")

        assert result == 1
        mock_handle.assert_called_once()
        comment = mock_handle.call_args[0][1]
        assert comment.splitlines()[0] == "## ❌ Implementation Crashed"
        assert "**Category:** General" in comment
        assert "**Build:** https://jenkins.example.com/job/1/console" in comment
        assert "### Uncommitted Changes" in comment

    @patch(_NET_HANDLER)
    @patch(
        "mcp_coder.workflows.implement.steps.prepare_task_tracker",
        side_effect=RuntimeError("boom"),
    )
    @patch("mcp_coder.workflows.implement.steps._attempt_rebase_and_push")
    @patch("mcp_coder.workflows.implement.steps.check_prerequisites", return_value=True)
    @patch("mcp_coder.workflows.implement.steps.check_main_branch", return_value=True)
    @patch("mcp_coder.workflows.implement.steps.check_git_clean", return_value=True)
    def test_safety_net_comment_uses_tracker_progress(
        self,
        mock_git_clean: MagicMock,
        mock_main_branch: MagicMock,
        mock_prereq: MagicMock,
        mock_rebase: MagicMock,
        mock_prepare: MagicMock,
        mock_handle: MagicMock,
        tmp_path: Path,
    ) -> None:
        """The net's comment reads done/total from the task tracker."""
        tracker = tmp_path / "pr_info" / "TASK_TRACKER.md"
        tracker.parent.mkdir(parents=True)
        tracker.write_text(
            "## Tasks\n\n### Step 1: Work\n- [x] Task A\n- [ ] Task B\n- [ ] Task C\n"
            "\n## Pull Request\n- [ ] PR summary prepared\n",
            encoding="utf-8",
        )
        with patch(
            "mcp_coder.workflows.implement.definition.get_diff_stat",
            return_value="",
        ):
            result = run_implement_workflow(tmp_path, "claude")

        assert result == 1
        comment = mock_handle.call_args[0][1]
        assert "**Progress:** 1/3 tasks completed" in comment
