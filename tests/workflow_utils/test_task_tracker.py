"""Shim-contract tests for mcp_coder.workflow_utils.task_tracker.

The module re-exports mcp_workspace.workflows.task_tracker, the parser that
check_branch_status uses, and keeps mcp-coder's own TASK_TRACKER_TEMPLATE.
These tests assert only the shim contract; parser behaviour is covered by
mcp-workspace's own suite.
"""

import mcp_workspace.workflows.task_tracker as upstream

import mcp_coder.workflow_utils.task_tracker as shim

EXPECTED_NAMES = [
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


def test_all_is_pinned() -> None:
    """__all__ lists exactly the names mcp-coder uses."""
    assert shim.__all__ == EXPECTED_NAMES


def test_reexports_upstream_objects_and_keeps_own_template() -> None:
    """Parser names are upstream's objects; the template is mcp-coder's own."""
    for name in EXPECTED_NAMES:
        if name != "TASK_TRACKER_TEMPLATE":
            assert getattr(shim, name) is getattr(upstream, name), name
    assert shim.TASK_TRACKER_TEMPLATE != upstream.TASK_TRACKER_TEMPLATE
