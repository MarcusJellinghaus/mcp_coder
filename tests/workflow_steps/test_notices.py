"""Tests for the shared notice steps."""

from pathlib import Path
from unittest.mock import patch

import pytest

from mcp_coder.workflow_steps.notices import post_branch_moved_notice
from mcp_coder.workflow_steps.rebase import BRANCH_MOVED_NEXT_STEP, BRANCH_MOVED_REASON
from mcp_coder.workflow_utils.runtime import RunContext, WorkflowDefinition

_MOD = "mcp_coder.workflow_steps.notices"
_BRANCH_HEAD = "mcp_coder.workflow_utils.failure_handling._branch_head"


def _run(project_dir: Path, *, post_issue_comments: bool = True) -> RunContext:
    definition = WorkflowDefinition(
        display_name="Some Workflow",
        busy_label_id="busy",
        failure_labels={"general": "x"},
        step_texts={},
    )
    return RunContext(
        project_dir=project_dir,
        issue_number=None,
        provider="claude",
        mcp_config=None,
        settings_file=None,
        update_issue_labels=True,
        post_issue_comments=post_issue_comments,
        start_time=0.0,
        definition=definition,
    )


def test_posts_comment_with_title_and_fields(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("BUILD_URL", raising=False)
    with (
        patch(_BRANCH_HEAD, return_value=("feat", "abc1234")),
        patch(f"{_MOD}.post_issue_comment") as post,
    ):
        post_branch_moved_notice(
            _run(tmp_path), issue_number=7, stage="Rebase", llm_detail="restored"
        )

    post.assert_called_once()
    project_dir, issue_number, body = post.call_args[0]
    assert project_dir == tmp_path
    assert issue_number == 7
    assert body.splitlines() == [
        "## ❌ Some Workflow Failed",
        "**Stage:** Rebase",
        f"**Reason:** {BRANCH_MOVED_REASON}",
        "**Branch:** feat @ abc1234",
        "**LLM rebase:** restored",
        f"**Next step:** {BRANCH_MOVED_NEXT_STEP}",
    ]


def test_no_llm_detail_drops_field(tmp_path: Path) -> None:
    with (
        patch(_BRANCH_HEAD, return_value=("feat", "abc1234")),
        patch(f"{_MOD}.post_issue_comment") as post,
    ):
        post_branch_moved_notice(
            _run(tmp_path), issue_number=7, stage="Rebase", llm_detail=None
        )

    body = post.call_args[0][2]
    assert "**LLM rebase:**" not in body
    assert f"**Next step:** {BRANCH_MOVED_NEXT_STEP}" in body


def test_no_post_when_comments_off(tmp_path: Path) -> None:
    with patch(f"{_MOD}.post_issue_comment") as post:
        post_branch_moved_notice(
            _run(tmp_path, post_issue_comments=False),
            issue_number=7,
            stage="Rebase",
            llm_detail=None,
        )

    post.assert_not_called()


def test_no_post_without_issue_number(tmp_path: Path) -> None:
    with patch(f"{_MOD}.post_issue_comment") as post:
        post_branch_moved_notice(
            _run(tmp_path), issue_number=None, stage="Rebase", llm_detail=None
        )

    post.assert_not_called()
