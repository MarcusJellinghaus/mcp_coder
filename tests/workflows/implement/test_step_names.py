"""Step names the implement task step passes to prompt_llm."""

from pathlib import Path
from unittest.mock import patch

from mcp_coder.workflows.implement.check_loop import CheckOutcome
from mcp_coder.workflows.implement.task_processing import process_single_task

_TP = "mcp_coder.workflows.implement.task_processing"

# Step 1 done, step 2 open: the current step is 2
TRACKER_STEP_2 = """# Task Status Tracker

## Tasks

### Step 1: Setup

- [x] Create test file

### Step 2: Feature

- [ ] Implement feature X

## Pull Request

- [ ] PR review
"""


def _llm_response() -> dict[str, object]:
    return {
        "version": "1.0",
        "timestamp": "2025-10-01T10:30:00",
        "text": "done",
        "session_id": "test-session-id",
        "provider": "claude",
        "raw_response": {},
    }


def test_task_step_name_is_step_number(tmp_path: Path) -> None:
    pr_info = tmp_path / "pr_info"
    pr_info.mkdir()
    (pr_info / "TASK_TRACKER.md").write_text(TRACKER_STEP_2, encoding="utf-8")
    status = {"staged": ["file.py"], "modified": [], "untracked": []}

    with (
        patch(f"{_TP}._count_incomplete_tasks", return_value=0),
        patch(f"{_TP}.push_changes", return_value=True),
        patch(f"{_TP}.commit_changes", return_value=True),
        patch(f"{_TP}.run_formatters", return_value=True),
        patch(f"{_TP}.check_and_fix", return_value=CheckOutcome("clean")),
        patch(f"{_TP}.get_full_status", return_value=status),
        patch(f"{_TP}.store_session"),
        patch(f"{_TP}.get_prompt", return_value="Template"),
        patch(f"{_TP}.prompt_llm", return_value=_llm_response()) as prompt_llm,
    ):
        outcome = process_single_task(tmp_path, "claude")

    assert outcome.reason == "completed"
    assert prompt_llm.call_args.kwargs["step_name"] == "step_2"
