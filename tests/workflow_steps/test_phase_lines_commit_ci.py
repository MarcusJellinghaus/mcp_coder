"""Phase lines of the shared commit / push / format / CI helpers.

Each test runs the real helper with its externals mocked and checks that the
phase is logged at exactly one level.
"""

from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.workflow_steps import ci, ci_polling
from mcp_coder.workflow_steps.commit import (
    PushRejectedError,
    check_formatter_config,
    commit_changes,
    format_best_effort,
    push_changes,
    run_formatters,
)

PhaseLines = Callable[[], list[dict[str, str]]]

_COMMIT = "mcp_coder.workflow_steps.commit"
_CI = "mcp_coder.workflow_steps.ci"

_REJECTED_ERROR = (
    "Git error during push: Cmd('git') failed due to: exit code(1)\n"
    "  cmdline: git push origin x\n"
    "  stderr: 'To https://github.com/owner/repo.git\n"
    " ! [rejected]        x -> x (fetch first)\n"
    "error: failed to push some refs to 'https://github.com/owner/repo.git'"
)

_FAILED_RUN: dict[str, Any] = {
    "run": {
        "run_ids": [1],
        "status": "completed",
        "conclusion": "failure",
        "commit_sha": "abc1234",
    },
    "jobs": [{"name": "test", "conclusion": "failure", "run_id": 1, "steps": []}],
}

_PASSED_RUN: dict[str, Any] = {
    "run": {
        "run_ids": [1],
        "status": "completed",
        "conclusion": "success",
        "commit_sha": "abc1234",
    },
    "jobs": [{"name": "test", "conclusion": "success", "steps": []}],
}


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


class TestCommitPhases:
    """``commit``, ``push``, ``formatter`` and ``formatter_config`` phases."""

    @pytest.mark.parametrize("committed", [True, False])
    def test_commit_logs_one_ok_pair(
        self, tmp_path: Path, phase_lines: PhaseLines, committed: bool
    ) -> None:
        """A successful or a failed commit logs one ``commit`` pair, ``ok``."""
        commit_result = {
            "success": committed,
            "commit_hash": "abc1234" if committed else None,
            "error": None if committed else "commit failed",
        }
        with (
            patch(f"{_COMMIT}.commit_all_changes", return_value=commit_result),
            patch(
                f"{_COMMIT}.get_working_tree_status",
                return_value={"success": True, "clean": False, "error": None},
            ),
            patch(
                f"{_COMMIT}.generate_commit_message_with_llm",
                return_value=(True, "feat: x", None),
            ),
        ):
            assert commit_changes(tmp_path) is committed

        _assert_one_pair(phase_lines(), "commit")

    def test_rejected_push_logs_error(
        self, tmp_path: Path, phase_lines: PhaseLines
    ) -> None:
        """A raised ``PushRejectedError`` ends the ``push`` phase with ``error``."""
        with (
            patch(
                f"{_COMMIT}.git_push",
                return_value={"success": False, "error": _REJECTED_ERROR},
            ),
            pytest.raises(PushRejectedError),
        ):
            push_changes(tmp_path, raise_on_rejected=True)

        _assert_one_pair(phase_lines(), "push", status="error")

    def test_formatter_logs_one_pair(
        self, tmp_path: Path, phase_lines: PhaseLines
    ) -> None:
        """``run_formatters`` and ``format_best_effort`` each log one pair."""
        disabled = MagicMock(return_value=MagicMock(enabled=False))
        with patch(f"{_COMMIT}.get_format_code", disabled):
            assert run_formatters(tmp_path) is True
            _assert_one_pair(phase_lines(), "formatter")

            format_best_effort(tmp_path, "the commit")

        own = _of(phase_lines(), "formatter")
        assert [line["event"] for line in own] == ["start", "end"] * 2

    def test_formatter_config_logs_one_pair(
        self, tmp_path: Path, phase_lines: PhaseLines
    ) -> None:
        """``check_formatter_config`` logs one ``formatter_config`` pair."""
        check_formatter_config(tmp_path)

        _assert_one_pair(phase_lines(), "formatter_config")


class TestCIPhases:
    """``ci_wait`` and ``ci_fix`` phases."""

    def test_poll_logs_one_ci_wait(self, phase_lines: PhaseLines) -> None:
        """A completed successful run logs one ``ci_wait`` pair, ``ok``."""
        manager = MagicMock()
        manager.get_latest_ci_status.return_value = _PASSED_RUN

        status, passed = ci_polling._poll_for_ci_completion(manager, "feature")

        assert status == _PASSED_RUN
        assert passed is True
        _assert_one_pair(phase_lines(), "ci_wait")

    def test_fix_loop_logs_ci_fix_per_attempt(
        self, tmp_path: Path, phase_lines: PhaseLines
    ) -> None:
        """Each fix attempt logs one ``ci_fix`` pair with its step number."""
        manager = MagicMock()
        manager.get_latest_ci_status.return_value = _FAILED_RUN
        with (
            patch(f"{_CI}.CIResultsManager", return_value=manager),
            patch(f"{_CI}.prepare_llm_environment", return_value={}),
            patch(f"{_CI}._run_ci_analysis_and_fix", return_value=(True, None)),
            patch("mcp_coder.workflow_steps.ci_polling.time.sleep"),
        ):
            result = ci.check_and_fix_ci(
                tmp_path, "feature", "claude", max_fix_attempts=2
            )

        assert result is False
        lines = phase_lines()
        fix_lines = _of(lines, "ci_fix")
        assert [(line["event"], line["step"]) for line in fix_lines] == [
            ("start", "1"),
            ("end", "1"),
            ("start", "2"),
            ("end", "2"),
        ]
        assert all(
            line["status"] == "ok" for line in fix_lines if line["event"] == "end"
        )
        _assert_one_pair(lines, "ci_wait")

    def test_ci_passes_first_poll_logs_no_ci_fix(
        self, tmp_path: Path, phase_lines: PhaseLines
    ) -> None:
        """CI green on the first poll logs one ``ci_wait`` and no ``ci_fix``."""
        manager = MagicMock()
        manager.get_latest_ci_status.return_value = _PASSED_RUN
        with (
            patch(f"{_CI}.CIResultsManager", return_value=manager),
            patch("mcp_coder.workflow_steps.ci_polling.time.sleep"),
        ):
            assert ci.check_and_fix_ci(tmp_path, "feature", "claude") is True

        lines = phase_lines()
        _assert_one_pair(lines, "ci_wait")
        assert not _of(lines, "ci_fix")
