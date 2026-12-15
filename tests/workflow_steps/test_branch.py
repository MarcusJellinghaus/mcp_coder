"""Tests for the shared branch steps."""

import logging
from collections.abc import Callable
from pathlib import Path
from unittest.mock import patch

import pytest

from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflow_steps.branch import (
    current_branch,
    head_sha,
    refresh_if_head_moved,
)
from mcp_coder.workflow_utils.runtime import RunContext, WorkflowDefinition

_MOD = "mcp_coder.workflow_steps.branch"
_REFRESH_LINE = "New commits were pushed; refreshing PR description"

PhaseLines = Callable[[], list[dict[str, str]]]


def _run(project_dir: Path) -> RunContext:
    definition = WorkflowDefinition(
        display_name="Test",
        busy_label_id="busy",
        failure_labels={"general": "x"},
        step_texts={},
    )
    return RunContext(
        project_dir=project_dir,
        issue_number=None,
        provider="claude",
        mcp_config="mcp.json",
        settings_file="settings.json",
        update_issue_labels=False,
        post_issue_comments=False,
        start_time=0.0,
        definition=definition,
    )


def _phase(lines: list[dict[str, str]], phase: str) -> list[dict[str, str]]:
    return [line for line in lines if line["phase"] == phase]


def test_current_branch_found(tmp_path: Path, phase_lines: PhaseLines) -> None:
    with patch(f"{_MOD}.get_current_branch_name", return_value="feat") as lookup:
        assert current_branch(_run(tmp_path)) == "feat"

    lookup.assert_called_once_with(tmp_path)
    selected = _phase(phase_lines(), "branch_lookup")
    assert [line["event"] for line in selected] == ["start", "end"]
    assert selected[1]["status"] == "ok"


def test_current_branch_none_logs_error_after_phase(
    tmp_path: Path, phase_lines: PhaseLines, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    with patch(f"{_MOD}.get_current_branch_name", return_value=None):
        assert current_branch(_run(tmp_path)) is None

    selected = _phase(phase_lines(), "branch_lookup")
    assert [line["event"] for line in selected] == ["start", "end"]
    assert selected[1]["status"] == "error"
    messages = [r.getMessage() for r in caplog.records]
    errors = [r.getMessage() for r in caplog.records if r.levelno == logging.ERROR]
    assert errors == ["Could not determine current branch"]
    end_index = next(
        i for i, m in enumerate(messages) if "phase=branch_lookup" in m and "end" in m
    )
    assert messages.index("Could not determine current branch") > end_index


def test_head_sha(tmp_path: Path) -> None:
    with patch(f"{_MOD}.get_latest_commit_sha", return_value="abc") as sha:
        assert head_sha(_run(tmp_path)) == "abc"

    sha.assert_called_once_with(tmp_path)


def test_refresh_skipped_when_head_unchanged(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(OUTPUT)
    with (
        patch(f"{_MOD}.get_latest_commit_sha", return_value="same"),
        patch(f"{_MOD}.refresh_pr_description") as refresh,
    ):
        refresh_if_head_moved(_run(tmp_path), "feat", "same")

    refresh.assert_not_called()
    assert _REFRESH_LINE not in [r.getMessage() for r in caplog.records]


def test_refresh_when_head_moved(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(OUTPUT)
    with (
        patch(f"{_MOD}.get_latest_commit_sha", return_value="after"),
        patch(f"{_MOD}.refresh_pr_description", return_value=True) as refresh,
    ):
        refresh_if_head_moved(_run(tmp_path), "feat", "before")

    refresh.assert_called_once_with(
        tmp_path, "feat", "claude", "mcp.json", "settings.json"
    )
    output = [r.getMessage() for r in caplog.records if r.levelno == OUTPUT]
    assert output == [_REFRESH_LINE]
