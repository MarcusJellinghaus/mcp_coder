"""Tests for the create_plan workflow definition."""

from pathlib import Path
from unittest.mock import patch

import pytest

from mcp_coder.workflow_utils.runtime import RunContext
from mcp_coder.workflows.create_plan.definition import (
    CREATE_PLAN,
    end_line,
    failed_parts,
    success_label,
)
from tests.section_pattern import SECTION_PATTERN

_DEF = "mcp_coder.workflows.create_plan.definition"


def _run(tmp_path: Path) -> RunContext:
    return RunContext(
        project_dir=tmp_path,
        issue_number=123,
        provider="claude",
        mcp_config=None,
        settings_file=None,
        update_issue_labels=False,
        post_issue_comments=False,
        start_time=0.0,
        definition=CREATE_PLAN,
    )


class TestFailedParts:
    """The "Failed" comment gets the uncommitted changes as an extra section."""

    @pytest.mark.parametrize("reason", ["general", "timeout", "prereq"])
    def test_diff_stat_gives_uncommitted_changes_section(
        self, tmp_path: Path, reason: str
    ) -> None:
        """A diff stat becomes the section; the reason does not matter."""
        stat = " file1.py | 5 ++--\n"
        with patch(f"{_DEF}.get_diff_stat", return_value=stat) as mock_stat:
            parts = failed_parts(_run(tmp_path), reason)

        assert parts == ([], f"### Uncommitted Changes\n```\n{stat}\n```")
        mock_stat.assert_called_once_with(tmp_path)

    @pytest.mark.parametrize("reason", ["general", "timeout", "prereq"])
    def test_no_diff_stat_gives_no_section(self, tmp_path: Path, reason: str) -> None:
        """An empty diff stat → no extra section."""
        with patch(f"{_DEF}.get_diff_stat", return_value=""):
            assert failed_parts(_run(tmp_path), reason) == ([], None)


@pytest.mark.parametrize(
    ("flag", "expected"), [(True, "plan_review_bot"), (False, "plan_review")]
)
def test_success_label_follows_auto_review_plan_flag(
    tmp_path: Path, flag: bool, expected: str
) -> None:
    """The auto_review_plan repo flag selects the review label."""
    with patch(f"{_DEF}.get_repo_flag", return_value=flag) as mock_flag:
        assert success_label(tmp_path) == expected
    mock_flag.assert_called_once_with(tmp_path, "auto_review_plan")


def test_end_line() -> None:
    """The end line names the elapsed time."""
    assert (
        end_line(None, 65.0) == "Create plan workflow completed successfully in 1m 5s!"
    )


def test_step_texts_render_the_seven_step_lines() -> None:
    """Each step text renders today's line and opens a console section."""
    texts = CREATE_PLAN.step_texts
    rendered = [
        texts["prerequisites"].format(),
        texts["branch"].format(),
        texts["pr_info"].format(),
        texts["analysis"].format(number=123, title="T"),
        texts["simplification"].format(),
        texts["plan"].format(),
        texts["validation"].format(),
    ]

    assert rendered == [
        "Plan creation step 1/7: Validating prerequisites...",
        "Plan creation step 2/7: Managing branch...",
        "Plan creation step 3/7: Setting up pr_info/ directory structure...",
        "Plan creation step 4/7: Running initial analysis for issue #123 'T'...",
        "Plan creation step 5/7: Running simplification review...",
        "Plan creation step 6/7: Generating implementation plan...",
        "Plan creation step 7/7: Validating output files...",
    ]
    assert all(SECTION_PATTERN.search(line) for line in rendered)
    assert len(texts) == len(rendered)
