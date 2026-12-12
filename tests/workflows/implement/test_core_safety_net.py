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

# Patch targets for the two failure boundaries after the run_guarded migration:
# - deliberate in-body failures go through implement's `_fail` -> this handler
_DELIBERATE_HANDLER = (
    "mcp_coder.workflows.implement.failure_reporting.handle_workflow_failure"
)
# - the SIGTERM / unexpected-exit safety net lives in run_guarded -> this handler
_NET_HANDLER = "mcp_coder.workflow_utils.failure_handling.handle_workflow_failure"


@pytest.fixture(autouse=True)
def _stub_final_check() -> Iterator[None]:
    """Stub the final check stage, which runs even when no task was completed."""
    with (
        patch(
            "mcp_coder.workflows.implement.core.check_and_fix",
            return_value=CheckOutcome("clean"),
        ),
        patch("mcp_coder.workflows.implement.core.run_formatters", return_value=True),
        patch(
            "mcp_coder.workflows.implement.core.get_full_status",
            return_value={"staged": [], "modified": [], "untracked": []},
        ),
    ):
        yield


class TestWorkflowSafetyNet:
    """Tests for the run_guarded safety net wrapping run_implement_workflow."""

    @patch(_NET_HANDLER)
    @patch(
        "mcp_coder.workflows.implement.core.prepare_task_tracker",
        side_effect=RuntimeError("unexpected"),
    )
    @patch("mcp_coder.workflows.implement.core._attempt_rebase_and_push")
    @patch("mcp_coder.workflows.implement.core.check_prerequisites", return_value=True)
    @patch("mcp_coder.workflows.implement.core.check_main_branch", return_value=True)
    @patch("mcp_coder.workflows.implement.core.check_git_clean", return_value=True)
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
    @patch("mcp_coder.workflows.implement.core.apply_final_label", return_value=0)
    @patch("mcp_coder.workflows.implement.core.check_and_fix_ci", return_value=True)
    @patch(
        "mcp_coder.workflows.implement.core.get_current_branch_name",
        return_value="feat-123",
    )
    @patch("mcp_coder.workflows.implement.core.run_finalisation", return_value=True)
    @patch(
        "mcp_coder.workflows.implement.core.process_task_with_retry",
        return_value=TaskOutcome(False, "no_tasks"),
    )
    @patch("mcp_coder.workflows.implement.core.get_step_progress", return_value={})
    @patch("mcp_coder.workflows.implement.core.log_progress_summary")
    @patch("mcp_coder.workflows.implement.core.prepare_task_tracker", return_value=True)
    @patch("mcp_coder.workflows.implement.core._attempt_rebase_and_push")
    @patch("mcp_coder.workflows.implement.core.check_prerequisites", return_value=True)
    @patch("mcp_coder.workflows.implement.core.check_main_branch", return_value=True)
    @patch("mcp_coder.workflows.implement.core.check_git_clean", return_value=True)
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
    @patch(_DELIBERATE_HANDLER)
    @patch(
        "mcp_coder.workflows.implement.core.prepare_task_tracker",
        side_effect=TrackerPrepError("task_tracker_prep_failed", "prep failed"),
    )
    @patch("mcp_coder.workflows.implement.core._attempt_rebase_and_push")
    @patch("mcp_coder.workflows.implement.core.check_prerequisites", return_value=True)
    @patch("mcp_coder.workflows.implement.core.check_main_branch", return_value=True)
    @patch("mcp_coder.workflows.implement.core.check_git_clean", return_value=True)
    def test_safety_net_does_not_double_handle(
        self,
        mock_git_clean: MagicMock,
        mock_main_branch: MagicMock,
        mock_prereq: MagicMock,
        mock_rebase: MagicMock,
        mock_prepare: MagicMock,
        mock_deliberate: MagicMock,
        mock_net: MagicMock,
    ) -> None:
        """A deliberate failure returns 1 cleanly; the net stays silent."""
        result = run_implement_workflow(Path("/fake"), "claude")

        assert result == 1
        # Deliberate handler fired once for the task-tracker-prep failure.
        mock_deliberate.assert_called_once()
        assert (
            mock_deliberate.call_args[1]["failure"].stage == "Task tracker preparation"
        )
        # The net did NOT fire (body returned 1 cleanly).
        mock_net.assert_not_called()

    @patch("mcp_coder.workflows.implement.core._fail", return_value=1)
    @patch(
        "mcp_coder.workflows.implement.core.prepare_task_tracker",
        side_effect=TrackerPrepError("general", "line 5: orphan checkbox"),
    )
    @patch("mcp_coder.workflows.implement.core._attempt_rebase_and_push")
    @patch("mcp_coder.workflows.implement.core.check_prerequisites", return_value=True)
    @patch("mcp_coder.workflows.implement.core.check_main_branch", return_value=True)
    @patch("mcp_coder.workflows.implement.core.check_git_clean", return_value=True)
    def test_tracker_prep_error_routes_reason_and_stage(
        self,
        mock_git_clean: MagicMock,
        mock_main_branch: MagicMock,
        mock_prereq: MagicMock,
        mock_rebase: MagicMock,
        mock_prepare: MagicMock,
        mock_fail: MagicMock,
    ) -> None:
        """TrackerPrepError reason/stage/message are passed to fail()."""
        result = run_implement_workflow(Path("/fake"), "claude")

        assert result == 1
        mock_fail.assert_called_once()
        args, kwargs = mock_fail.call_args
        assert args[1] == "general"
        assert kwargs["stage"] == "Task tracker validation"
        assert kwargs["message"] == "line 5: orphan checkbox"

    @patch(_NET_HANDLER)
    @patch(
        "mcp_coder.workflows.implement.core.prepare_task_tracker",
        side_effect=RuntimeError("boom"),
    )
    @patch("mcp_coder.workflows.implement.core._attempt_rebase_and_push")
    @patch("mcp_coder.workflows.implement.core.check_prerequisites", return_value=True)
    @patch("mcp_coder.workflows.implement.core.check_main_branch", return_value=True)
    @patch("mcp_coder.workflows.implement.core.check_git_clean", return_value=True)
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
            "mcp_coder.workflows.implement.failure_reporting.get_diff_stat",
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
        "mcp_coder.workflows.implement.core.prepare_task_tracker",
        side_effect=RuntimeError("boom"),
    )
    @patch("mcp_coder.workflows.implement.core._attempt_rebase_and_push")
    @patch("mcp_coder.workflows.implement.core.check_prerequisites", return_value=True)
    @patch("mcp_coder.workflows.implement.core.check_main_branch", return_value=True)
    @patch("mcp_coder.workflows.implement.core.check_git_clean", return_value=True)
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
            "mcp_coder.workflows.implement.failure_reporting.get_diff_stat",
            return_value="",
        ):
            result = run_implement_workflow(tmp_path, "claude")

        assert result == 1
        comment = mock_handle.call_args[0][1]
        assert "**Progress:** 1/3 tasks completed" in comment
