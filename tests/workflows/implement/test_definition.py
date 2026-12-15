"""Tests for the implement workflow definition."""

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.workflow_utils.runtime import RunContext
from mcp_coder.workflows.implement.definition import (
    CATEGORY_DISPLAY,
    FAILURE_LABELS,
    IMPLEMENT,
    ImplementResult,
    comment_parts,
    crashed_parts,
    end_line,
    failed_parts,
    success_label,
)
from tests.section_pattern import SECTION_PATTERN

_DEF = "mcp_coder.workflows.implement.definition"
PROJECT = Path("/project")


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


def _run(tmp_path: Path) -> RunContext:
    return RunContext(
        project_dir=tmp_path,
        issue_number=None,
        provider="claude",
        mcp_config=None,
        settings_file=None,
        update_issue_labels=False,
        post_issue_comments=False,
        start_time=0.0,
        definition=IMPLEMENT,
    )


class TestFailureLabels:
    """Tests for the FAILURE_LABELS reason -> label mapping."""

    def test_labels_match_label_ids(self) -> None:
        """Reason strings map to the expected labels.json internal IDs."""
        assert FAILURE_LABELS["general"] == "implementing_failed"
        assert FAILURE_LABELS["timeout"] == "llm_timeout"
        assert FAILURE_LABELS["mcp_unavailable"] == "mcp_unavailable"
        assert FAILURE_LABELS["task_tracker_prep_failed"] == "task_tracker_prep_failed"
        assert FAILURE_LABELS["no_changes_after_retries"] == "no_changes_after_retries"
        assert FAILURE_LABELS["ci_fix_exhausted"] == "ci_fix_needed"

    def test_blocked_maps_to_implementation_blocked(self) -> None:
        """The agent-reported blocked reason gets its own terminal label."""
        assert FAILURE_LABELS["blocked"] == "implementation_blocked"
        assert CATEGORY_DISPLAY["blocked"] == "Blocked"

    def test_no_progress_shares_the_no_changes_label(self) -> None:
        """Both no-movement reasons share one label - same operator action."""
        assert FAILURE_LABELS["no_progress_after_retries"] == "no_changes_after_retries"
        assert CATEGORY_DISPLAY["no_progress_after_retries"] == (
            "No Progress After Retries"
        )

    def test_branch_moved_maps_to_ci_fix_needed(self) -> None:
        """A rejected push is handed off under the CI fix label."""
        assert FAILURE_LABELS["branch_moved"] == "ci_fix_needed"
        assert CATEGORY_DISPLAY["branch_moved"] == "Branch Moved"

    def test_checks_exhausted_maps_to_implementing_failed(self) -> None:
        """The capped check fix loop reuses the general failure label."""
        assert FAILURE_LABELS["checks_exhausted"] == "implementing_failed"

    def test_auth_maps_to_implementing_failed(self) -> None:
        """An auth failure reuses the general label with its own Category."""
        assert FAILURE_LABELS["auth"] == "implementing_failed"
        assert CATEGORY_DISPLAY["auth"] == "Auth"

    def test_check_error_maps_to_implementing_failed(self) -> None:
        """A check-stage error reuses the general label with its own Category."""
        assert FAILURE_LABELS["check_error"] == "implementing_failed"
        assert CATEGORY_DISPLAY["check_error"] == "Check Error"

    def test_labels_and_display_share_keys(self) -> None:
        """Every reason has both a label and a Category display."""
        assert FAILURE_LABELS.keys() == CATEGORY_DISPLAY.keys()


class TestCommentParts:
    """Tests for comment_parts (Category / Progress fields + diff section)."""

    @patch(f"{_DEF}.get_diff_stat", return_value="")
    def test_general_no_tracker_no_diff(self, _mock_diff: MagicMock) -> None:
        """Category General, Progress None without a tracker, diff placeholder."""
        fields, section = comment_parts("general", PROJECT)

        assert fields == [("Category", "General"), ("Progress", None)]
        assert section == "### Uncommitted Changes\n```\nNo uncommitted changes\n```"

    @patch(f"{_DEF}.get_diff_stat", return_value="file.py | 3 +++")
    def test_progress_from_tracker_and_diff(
        self, _mock_diff: MagicMock, tmp_path: Path
    ) -> None:
        """Progress is done/total read from the tracker; diff stat in the section."""
        _write_tracker(tmp_path, total=21, done=5)

        fields, section = comment_parts("timeout", tmp_path)

        assert ("Category", "Llm Timeout") in fields
        assert ("Progress", "5/21 tasks completed") in fields
        assert "file.py | 3 +++" in section

    @patch(f"{_DEF}.get_diff_stat", return_value="")
    def test_tracker_without_tasks_section_omits_progress(
        self, _mock_diff: MagicMock, tmp_path: Path
    ) -> None:
        """A tracker without ``## Tasks`` yields Progress None."""
        tracker = tmp_path / "pr_info" / "TASK_TRACKER.md"
        tracker.parent.mkdir(parents=True)
        tracker.write_text("# Task Status Tracker\n\nNo tasks here.\n")

        fields, _section = comment_parts("general", tmp_path)

        assert ("Progress", None) in fields

    @patch(f"{_DEF}.get_diff_stat", return_value="")
    def test_checks_exhausted_category(
        self, _mock_diff: MagicMock, tmp_path: Path
    ) -> None:
        """Reason 'checks_exhausted' renders 'Checks Exhausted'."""
        fields, _section = comment_parts("checks_exhausted", tmp_path)

        assert ("Category", "Checks Exhausted") in fields

    @patch(f"{_DEF}.get_diff_stat", return_value="")
    def test_unknown_reason_falls_back_to_general(self, _mock_diff: MagicMock) -> None:
        """An unmapped reason renders the 'general' display."""
        fields, _section = comment_parts("nope", PROJECT)

        assert fields[0] == ("Category", "General")


class TestDefinitionParts:
    """failed_parts and crashed_parts delegate to comment_parts."""

    def test_failed_parts_passes_the_reason(self, tmp_path: Path) -> None:
        """The abort's reason selects the Category."""
        parts = ([("Category", "Llm Timeout")], "section")
        with patch(f"{_DEF}.comment_parts", return_value=parts) as mock_parts:
            assert failed_parts(_run(tmp_path), "timeout") == parts
        mock_parts.assert_called_once_with("timeout", tmp_path)

    def test_crashed_parts_uses_general(self, tmp_path: Path) -> None:
        """A crash renders the general Category."""
        parts = ([("Category", "General")], "section")
        with patch(f"{_DEF}.comment_parts", return_value=parts) as mock_parts:
            assert crashed_parts(_run(tmp_path)) == parts
        mock_parts.assert_called_once_with("general", tmp_path)


@pytest.mark.parametrize(
    ("flag", "expected"), [(True, "code_review_bot"), (False, "code_review")]
)
def test_success_label_follows_auto_review_implementation_flag(
    tmp_path: Path, flag: bool, expected: str
) -> None:
    """The auto_review_implementation repo flag selects the review label."""
    with patch(f"{_DEF}.get_repo_flag", return_value=flag) as mock_flag:
        assert success_label(tmp_path) == expected
    mock_flag.assert_called_once_with(tmp_path, "auto_review_implementation")


class TestEndLine:
    """The end line depends on whether the run completed any task."""

    def test_completed_tasks(self) -> None:
        """Completed tasks are counted in the success line."""
        assert end_line(ImplementResult(1), 65.0) == (
            "Implement workflow completed successfully! Processed 1 task(s) in 1m 5s."
        )

    def test_no_tasks(self) -> None:
        """No completed task gives the nothing-to-do line."""
        assert end_line(ImplementResult(0), 65.0) == (
            "No incomplete implementation tasks found - workflow complete in 1m 5s."
        )

    def test_other_result_counts_as_no_tasks(self) -> None:
        """A result that is not an ImplementResult counts as zero tasks."""
        assert end_line(None, 65.0).startswith("No incomplete implementation tasks")


def test_implement_definition() -> None:
    """Labels, failure table and step texts of the implement workflow."""
    assert IMPLEMENT.display_name == "Implementation"
    assert IMPLEMENT.busy_label_id == "implementing"
    assert IMPLEMENT.failure_labels is FAILURE_LABELS
    assert IMPLEMENT.success_label_id is success_label
    assert IMPLEMENT.failed_parts is failed_parts
    assert IMPLEMENT.crashed_parts is crashed_parts
    assert IMPLEMENT.end_line is end_line


def test_step_texts_open_console_sections() -> None:
    """Both step texts render today's lines and open a console section."""
    texts = IMPLEMENT.step_texts

    assert texts == {
        "final_checks": "Implement: final checks",
        "ci_check": "Implement: CI check",
    }
    assert all(SECTION_PATTERN.search(text) for text in texts.values())
