"""OUTPUT-level outcome lines of the fix-ci workflow."""

import logging
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.config.label_config import (
    build_label_lookups,
    get_labels_config_path,
    load_labels_config,
)
from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflow_steps import ci
from mcp_coder.workflow_steps.constants import CI_MAX_FIX_ATTEMPTS
from mcp_coder.workflows.fix_ci import run_fix_ci_workflow
from tests.ci_fix_drive import patch_ci_fix_externals
from tests.section_pattern import SECTION_PATTERN

_BRANCH_STEPS = "mcp_coder.workflow_steps.branch"
_CHECK_AND_FIX = "mcp_coder.workflows.fix_ci.steps.check_and_fix_ci"
_CHECK_FORMATTER = "mcp_coder.workflow_steps.commit.check_formatter_config"
_MERGE = "mcp_coder.workflow_steps.merge"
_CHECK = "mcp_coder.workflow_steps.merge_check"
_ALERTS = "mcp_coder.workflow_steps.merge_alerts"
_LABELS = "mcp_coder.workflow_utils.label_transitions"
_ISSUE = 123
_BRANCH = f"{_ISSUE}-fix-something"
_PR = 42
_SHA1 = "1111111aaaaaaa"
_SHA2 = "2222222bbbbbbb"
_REFRESH_LINE = "New commits were pushed; refreshing PR description"


def _output(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.levelno == OUTPUT]


def _label_name(label_id: str) -> str:
    lookups = build_label_lookups(load_labels_config(get_labels_config_path()))
    name: str = lookups["id_to_name"][label_id]
    return name


def _status(conclusion: str, sha: str, run_id: int) -> dict[str, Any]:
    """Completed CI run on ``sha``; a failed run carries one failed job."""
    jobs = (
        [
            {
                "name": "test",
                "conclusion": "failure",
                "run_id": run_id,
                "steps": [{"number": 1, "name": "Run tests", "conclusion": "failure"}],
            }
        ]
        if conclusion == "failure"
        else []
    )
    return {
        "run": {
            "run_ids": [run_id],
            "status": "completed",
            "conclusion": conclusion,
            "commit_sha": sha,
        },
        "jobs": jobs,
    }


def test_pushed_commits_line_at_output(caplog: pytest.LogCaptureFixture) -> None:
    """HEAD moved during the fix loop → refresh line at OUTPUT, no start line."""
    caplog.set_level(OUTPUT)
    with (
        patch(_CHECK_FORMATTER, return_value=None),
        patch(f"{_BRANCH_STEPS}.get_current_branch_name", return_value=_BRANCH),
        patch(f"{_BRANCH_STEPS}.get_latest_commit_sha", side_effect=[_SHA1, _SHA2]),
        patch(_CHECK_AND_FIX, return_value=True),
        patch(f"{_BRANCH_STEPS}.refresh_pr_description", return_value=True),
    ):
        assert run_fix_ci_workflow(Path("/fake/project"), "claude") == 0

    lines = _output(caplog)
    assert lines == [_REFRESH_LINE]
    assert not [m for m in lines if SECTION_PATTERN.search(m)]


def test_fix_ci_output_line_set(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """CI fails, one fix pushes, CI passes, auto-merge merges → exactly these lines."""
    caplog.set_level(logging.INFO)
    patch_ci_fix_externals(monkeypatch)
    ci_statuses = [_status("failure", _SHA1, 1)]

    def _latest_ci_status(_branch: str) -> dict[str, Any]:
        return ci_statuses.pop(0) if ci_statuses else _status("success", _SHA2, 2)

    vars(ci)[
        "CIResultsManager"
    ].return_value.get_latest_ci_status.side_effect = _latest_ci_status

    merge_ci = MagicMock()
    merge_ci.return_value.get_latest_ci_status.return_value = _status(
        "success", _SHA2, 2
    )
    pr_manager = MagicMock()
    pr_manager.return_value.find_pull_request_by_head.return_value = [
        {"number": _PR, "head_sha": _SHA2, "title": "Fix CI"}
    ]
    pr_manager.return_value.get_pr_feedback.return_value = {
        "unavailable": {},
        "alerts": [],
        "skipped": {},
        "unresolved_threads": [],
        "changes_requested": [],
    }
    pr_manager.return_value.merge_pull_request.return_value = {
        "outcome": "merged",
        "status": 200,
        "message": "Pull Request successfully merged",
    }
    issue_manager_cls = MagicMock()
    issue_manager_cls.return_value.transition_issue_label.return_value = True

    with (
        patch(_CHECK_FORMATTER, return_value=None),
        patch(f"{_BRANCH_STEPS}.get_current_branch_name", return_value=_BRANCH),
        patch(f"{_BRANCH_STEPS}.get_latest_commit_sha", side_effect=[_SHA1, _SHA2]),
        patch(f"{_BRANCH_STEPS}.refresh_pr_description", return_value=True),
        patch(f"{_MERGE}.IssueBranchManager"),
        patch(f"{_MERGE}.is_branch_linked_to_issue", return_value=True),
        patch(f"{_CHECK}.PullRequestManager", pr_manager),
        patch(f"{_CHECK}.CIResultsManager", merge_ci),
        patch(f"{_MERGE}.get_latest_commit_sha", return_value=_SHA2),
        patch(f"{_ALERTS}.PullRequestManager", pr_manager),
        patch(f"{_ALERTS}.CIResultsManager", merge_ci),
        patch(f"{_LABELS}.IssueManager", issue_manager_cls),
    ):
        rc = run_fix_ci_workflow(
            tmp_path,
            "claude",
            update_issue_labels=True,
            auto_merge=True,
        )

    assert rc == 0
    lines = _output(caplog)
    passed = f"CI_PASSED: Pipeline succeeded (sha: {_SHA2[:7]})"
    assert lines == [
        f"CI run completed with conclusion: failure (sha: {_SHA1[:7]})",
        f"CI fix attempt 1/{CI_MAX_FIX_ATTEMPTS} (sha: {_SHA1[:7]})",
        passed,
        _REFRESH_LINE,
        f"Auto-merge: squash-merging PR #{_PR} at {_SHA2}",
        f"Auto-merge: PR #{_PR} merged",
        f"Successfully updated issue #{_ISSUE} label: "
        f"{_label_name('fixing_ci')} → {_label_name('merged')}",
        "Auto-merge outcome: merged",
    ]
    assert not [m for m in lines if SECTION_PATTERN.search(m)]
    info = [r.getMessage() for r in caplog.records if r.levelno == logging.INFO]
    assert passed in info
