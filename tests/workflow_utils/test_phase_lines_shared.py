"""Phase lines of the shared label, failure-comment, check-gate, LLM-rebase and
``check branch-status`` CI-wait helpers.

Each test runs the real helper with its externals mocked and checks that the
phase is logged at exactly one level.
"""

import asyncio
from collections.abc import Callable
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from mcp_coder.checks.branch_status import BranchStatusPollResult
from mcp_coder.cli.commands.check_branch_status import _poll_ci
from mcp_coder.utils.toolkit import ActionResult
from mcp_coder.workflow_steps.rebase import RebaseOutcome
from mcp_coder.workflow_utils.failure_handling import (
    WorkflowFailure,
    handle_workflow_failure,
    post_issue_comment,
)
from mcp_coder.workflow_utils.label_transitions import apply_final_label
from mcp_coder.workflows.implement.check_loop import _CheckAbort, _run_group
from mcp_coder.workflows.rebase_automated import rebase_with_llm_fallback

PhaseLines = Callable[[], list[dict[str, str]]]

_LABELS = "mcp_coder.workflow_utils.label_transitions"
_FAILURE = "mcp_coder.workflow_utils.failure_handling"
_CHECK_LOOP = "mcp_coder.workflows.implement.check_loop"
_REBASE_AUTO = "mcp_coder.workflows.rebase_automated"
_BRANCH_STATUS = "mcp_coder.cli.commands.check_branch_status"


def _of(lines: list[dict[str, str]], phase: str) -> list[dict[str, str]]:
    """Return the lines of one phase, in log order."""
    return [line for line in lines if line["phase"] == phase]


def _assert_one_pair(
    lines: list[dict[str, str]], phase: str, status: str = "ok"
) -> None:
    """Assert exactly one start and one end line, the end with ``status``."""
    own = _of(lines, phase)
    assert [line["event"] for line in own] == ["start", "end"]
    assert own[1]["status"] == status


class TestLabelPhase:
    """``label`` phase."""

    def test_apply_final_label_logs_one_ok_pair(
        self, tmp_path: Path, phase_lines: PhaseLines
    ) -> None:
        """A successful final label update logs one ``label`` pair."""
        with (
            patch(f"{_LABELS}.IssueManager"),
            patch(f"{_LABELS}.update_workflow_label", return_value=True),
        ):
            assert apply_final_label(tmp_path, "implementing", "code_review", 5) == 0

        _assert_one_pair(phase_lines(), "label")


class TestFailureCommentPhase:
    """``failure_comment`` phase."""

    def test_handle_workflow_failure_logs_one_pair(
        self, tmp_path: Path, phase_lines: PhaseLines
    ) -> None:
        """A failure with a posted comment logs one ``failure_comment`` pair."""
        failure = WorkflowFailure("implementing_failed", "task", "boom")
        with patch(f"{_FAILURE}.IssueManager") as manager:
            handle_workflow_failure(
                failure,
                "body",
                tmp_path,
                "implementing",
                post_issue_comments=True,
                issue_number=5,
            )

        manager.return_value.add_comment.assert_called_once_with(5, "body")
        _assert_one_pair(phase_lines(), "failure_comment")

    def test_post_issue_comment_logs_one_pair(
        self, tmp_path: Path, phase_lines: PhaseLines
    ) -> None:
        """A posted comment logs one ``failure_comment`` pair."""
        with patch(f"{_FAILURE}.IssueManager") as manager:
            post_issue_comment(tmp_path, 5, "body")

        manager.return_value.add_comment.assert_called_once_with(5, "body")
        _assert_one_pair(phase_lines(), "failure_comment")


class TestCheckGatePhase:
    """``check_gate`` phase."""

    def test_ok_group_logs_one_ok_pair(
        self, tmp_path: Path, phase_lines: PhaseLines
    ) -> None:
        """A group whose requests are clean logs one ``check_gate`` pair."""
        ok = ActionResult(status="ok", summary="clean")
        with patch(f"{_CHECK_LOOP}.run_request", return_value=ok):
            assert _run_group(MagicMock(), tmp_path, ["check@quick"], 20) is None

        _assert_one_pair(phase_lines(), "check_gate")

    def test_error_result_logs_error(
        self, tmp_path: Path, phase_lines: PhaseLines
    ) -> None:
        """An ``error`` result aborts the group and ends ``check_gate`` with error."""
        error = ActionResult(status="error", summary="crashed")
        with (
            patch(f"{_CHECK_LOOP}.run_request", return_value=error),
            pytest.raises(_CheckAbort),
        ):
            _run_group(MagicMock(), tmp_path, ["check@quick"], 20)

        _assert_one_pair(phase_lines(), "check_gate", status="error")


class TestRebaseLlmPhase:
    """``rebase_llm`` phase."""

    def test_git_only_success_logs_no_llm_phase(
        self, tmp_path: Path, phase_lines: PhaseLines
    ) -> None:
        """A git-only ``ok`` outcome returns before the LLM phase opens."""
        outcome = RebaseOutcome("ok", "main", "abc1234")
        with patch(f"{_REBASE_AUTO}._attempt_rebase_and_push", return_value=outcome):
            assert rebase_with_llm_fallback(tmp_path, "claude", None) is outcome

        assert not _of(phase_lines(), "rebase_llm")

    def test_mcp_coder_dir_problem_logs_no_llm_phase(
        self, tmp_path: Path, phase_lines: PhaseLines
    ) -> None:
        """A ``.mcp-coder/`` problem returns before the LLM phase opens."""
        outcome = RebaseOutcome("conflict", "main", "abc1234", ("a.py",))
        with (
            patch(f"{_REBASE_AUTO}._attempt_rebase_and_push", return_value=outcome),
            patch(f"{_REBASE_AUTO}._mcp_coder_dir_problem", return_value="problem"),
        ):
            result = rebase_with_llm_fallback(tmp_path, "claude", None)

        assert result.llm_detail == "problem"
        assert not _of(phase_lines(), "rebase_llm")

    def test_llm_crash_logs_one_ok_pair(
        self, tmp_path: Path, phase_lines: PhaseLines
    ) -> None:
        """A crashed LLM rebase is caught inside; ``rebase_llm`` ends ``ok``."""
        outcome = RebaseOutcome("conflict", "main", "abc1234", ("a.py",))
        with (
            patch(f"{_REBASE_AUTO}._attempt_rebase_and_push", return_value=outcome),
            patch(f"{_REBASE_AUTO}._mcp_coder_dir_problem", return_value=None),
            patch(f"{_REBASE_AUTO}.rebase_settings_file"),
            patch(
                f"{_REBASE_AUTO}.run_rebase_workflow",
                side_effect=RuntimeError("boom"),
            ),
        ):
            result = rebase_with_llm_fallback(tmp_path, "claude", None)

        assert result.llm_detail is not None
        assert result.llm_detail.startswith("LLM rebase crashed")
        _assert_one_pair(phase_lines(), "rebase_llm")


class TestCheckBranchStatusCiWaitPhase:
    """``ci_wait`` phase of ``check branch-status``."""

    @pytest.mark.parametrize("llm_mode", [True, False])
    def test_poll_ci_logs_one_pair(
        self, tmp_path: Path, phase_lines: PhaseLines, llm_mode: bool
    ) -> None:
        """Both output modes log one ``ci_wait`` pair."""
        result = BranchStatusPollResult(MagicMock(), None)
        with patch(
            f"{_BRANCH_STATUS}.poll_branch_status",
            new_callable=AsyncMock,
            return_value=result,
        ):
            assert asyncio.run(_poll_ci(tmp_path, 5, llm_mode=llm_mode)) is result

        _assert_one_pair(phase_lines(), "ci_wait")
