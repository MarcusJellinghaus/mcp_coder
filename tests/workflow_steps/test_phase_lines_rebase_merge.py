"""Phase lines of the shared rebase / merge / PR-description helpers.

Each test runs the real helper with its externals mocked and checks that the
phase is logged at exactly one level.
"""

from collections.abc import Callable
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.workflow_steps.merge import resolve_merge_issue_number, run_auto_merge
from mcp_coder.workflow_steps.merge_alerts import _wait_for_code_scanning
from mcp_coder.workflow_steps.pr_description import refresh_pr_description
from mcp_coder.workflow_steps.rebase import (
    attempt_rebase_and_push,
    poll_mergeable_state,
)

PhaseLines = Callable[[], list[dict[str, str]]]

_REBASE = "mcp_coder.workflow_steps.rebase.git_only"
_MERGE = "mcp_coder.workflow_steps.merge"
_CHECK = "mcp_coder.workflow_steps.merge_check"
_ALERTS = "mcp_coder.workflow_steps.merge_alerts"
_PR_DESC = "mcp_coder.workflow_steps.pr_description"

_SHA = "a" * 40
_URL = "https://github.com/o/r"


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


class TestRebasePhases:
    """``rebase`` and ``mergeable_wait`` phases."""

    def test_up_to_date_rebase_logs_one_ok_pair(
        self, tmp_path: Path, phase_lines: PhaseLines
    ) -> None:
        """A rebase leaving HEAD equal to ``origin/<branch>`` logs one pair."""
        with (
            patch(
                f"{_REBASE}.get_full_status",
                return_value={"staged": [], "modified": [], "untracked": []},
            ),
            patch(f"{_REBASE}.detect_base_branch", return_value="main"),
            patch(f"{_REBASE}.check_base_branch_on_origin", return_value=None),
            patch(f"{_REBASE}.get_latest_commit_sha", return_value=_SHA),
            patch(f"{_REBASE}.rebase_onto_branch", return_value=True),
            patch(f"{_REBASE}.get_remote_branch_commit_sha", return_value=_SHA),
            patch(f"{_REBASE}.get_current_branch_name", return_value="feature"),
            patch(f"{_REBASE}.git_merge_base", return_value="true"),
            patch(f"{_REBASE}.push_changes") as push,
        ):
            outcome = attempt_rebase_and_push(tmp_path)

        assert outcome.ok
        push.assert_not_called()
        _assert_one_pair(phase_lines(), "rebase")

    def test_poll_mergeable_logs_one_pair(
        self, tmp_path: Path, phase_lines: PhaseLines
    ) -> None:
        """A settled mergeable_state logs one ``mergeable_wait`` pair."""
        manager = MagicMock()
        manager.find_pull_request_by_head.return_value = [{"mergeable_state": "clean"}]
        with (
            patch(f"{_REBASE}.PullRequestManager", return_value=manager),
            patch(f"{_REBASE}.time.sleep"),
        ):
            assert poll_mergeable_state(tmp_path, "feature") == "clean"

        _assert_one_pair(phase_lines(), "mergeable_wait")


class TestMergePhases:
    """``code_scanning_wait``, ``auto_merge`` and ``issue_resolution`` phases."""

    def test_code_scanning_wait_logs_one_pair(
        self, tmp_path: Path, phase_lines: PhaseLines
    ) -> None:
        """A completed successful CodeQL run logs one ``code_scanning_wait`` pair."""
        manager = MagicMock()
        manager.get_latest_ci_status.return_value = {
            "run": {"commit_sha": _SHA, "status": "completed", "conclusion": "success"}
        }
        with (
            patch(f"{_ALERTS}.CIResultsManager", return_value=manager),
            patch(f"{_ALERTS}.time.sleep"),
        ):
            assert _wait_for_code_scanning(tmp_path, 7, _SHA) is None

        _assert_one_pair(phase_lines(), "code_scanning_wait")

    def test_auto_merge_without_single_pr_logs_ok(
        self, tmp_path: Path, phase_lines: PhaseLines
    ) -> None:
        """No open PR for the branch logs one ``auto_merge`` pair, ``ok``."""
        manager = MagicMock()
        manager.find_pull_request_by_head.return_value = []
        with patch(f"{_CHECK}.PullRequestManager", return_value=manager):
            outcome = run_auto_merge(tmp_path, "feature")

        assert outcome.label_id == "pr_created"
        _assert_one_pair(phase_lines(), "auto_merge")

    def test_auto_merge_value_error_logs_error(self, phase_lines: PhaseLines) -> None:
        """A repo URL without ``verified_sha`` ends ``auto_merge`` with ``error``."""
        with pytest.raises(ValueError):
            run_auto_merge(_URL, "feature")

        _assert_one_pair(phase_lines(), "auto_merge", status="error")

    def test_issue_resolution_logs_one_pair(
        self, tmp_path: Path, phase_lines: PhaseLines
    ) -> None:
        """A branch without an issue number logs one ``issue_resolution`` pair."""
        assert resolve_merge_issue_number(tmp_path, "main") is None

        _assert_one_pair(phase_lines(), "issue_resolution")


class TestPrDescriptionPhase:
    """``pr_description_refresh`` phase."""

    def test_refresh_logs_one_pair(
        self, tmp_path: Path, phase_lines: PhaseLines
    ) -> None:
        """A refresh skipped for lack of an open PR logs one pair."""
        manager = MagicMock()
        manager.find_pull_request_by_head.return_value = []
        with patch(f"{_PR_DESC}.PullRequestManager", return_value=manager):
            assert refresh_pr_description(tmp_path, "feature", "claude") is False

        _assert_one_pair(phase_lines(), "pr_description_refresh")
