"""Thin shim re-exporting the task-tracker parser from mcp_workspace.

check_branch_status parses trackers with the same upstream module. Only names
mcp-coder uses are re-exported; TASK_TRACKER_TEMPLATE is mcp-coder's own.
"""

from mcp_workspace.workflows.task_tracker import (
    CHECKBOX_PATTERN,
    STEP_HEADER_PATTERN,
    TaskTrackerError,
    TaskTrackerFileNotFoundError,
    TaskTrackerSectionNotFoundError,
    clean_task_name,
    get_incomplete_tasks,
    get_incomplete_tasks_and_step,
    get_step_progress,
    get_step_states,
    get_task_counts,
    has_incomplete_work,
    is_task_line,
    normalize_task_name,
)

# mcp-coder's own template, not upstream's: upstream's differs, and
# classify_tracker_content relies on this one classifying as EMPTY.
TASK_TRACKER_TEMPLATE = """# Task Status Tracker

## Instructions for LLM

This tracks **Feature Implementation** consisting of multiple **Tasks**.

**Summary:** See [summary.md](./steps/summary.md) for implementation overview.

**How to update tasks:**

1. Change [ ] to [x] when implementation step is fully complete (code + checks pass)
2. Change [x] to [ ] if task needs to be reopened
3. Add brief notes in the linked detail files if needed
4. Keep it simple - just GitHub-style checkboxes

**Task format:**

- [x] = Task complete (code + all checks pass)
- [ ] = Task not complete
- Each task links to a detail file in steps/ folder

---

## Tasks

<!-- Tasks populated from pr_info/steps/ by prepare_task_tracker -->

## Pull Request
"""

__all__ = [
    "CHECKBOX_PATTERN",
    "STEP_HEADER_PATTERN",
    "TASK_TRACKER_TEMPLATE",
    "TaskTrackerError",
    "TaskTrackerFileNotFoundError",
    "TaskTrackerSectionNotFoundError",
    "clean_task_name",
    "get_incomplete_tasks",
    "get_incomplete_tasks_and_step",
    "get_step_progress",
    "get_step_states",
    "get_task_counts",
    "has_incomplete_work",
    "is_task_line",
    "normalize_task_name",
]
