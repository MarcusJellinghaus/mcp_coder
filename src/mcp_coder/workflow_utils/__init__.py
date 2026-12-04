"""Workflow utilities for automated development processes.

This package provides tools for managing development workflows, including
task tracking, project status monitoring, and automation helpers.

Note: the commit_operations and label_transitions names are resolved lazily
      (PEP 562 ``__getattr__``) so importing this package doesn't load
      commit_operations (and with it the LLM stack) or label_transitions
      at startup.
"""

from typing import TYPE_CHECKING, Any

from .base_branch import detect_base_branch
from .failure_handling import (
    WorkflowFailure,
    format_elapsed_time,
    get_diff_stat,
    handle_workflow_failure,
)
from .task_tracker import (
    TaskInfo,
    TaskTrackerError,
    TaskTrackerFileNotFoundError,
    TaskTrackerSectionNotFoundError,
    get_incomplete_tasks,
    get_task_counts,
    has_incomplete_work,
    is_task_done,
)

# Type checking imports for static analysis
if TYPE_CHECKING:
    from .commit_operations import (
        generate_commit_message_with_llm,
        parse_llm_commit_response,
        strip_claude_footers,
    )
    from .label_transitions import update_workflow_label as update_workflow_label

__all__ = [
    # Base branch detection
    "detect_base_branch",
    # Label transitions
    "update_workflow_label",
    # Failure handling
    "WorkflowFailure",
    "format_elapsed_time",
    "get_diff_stat",
    "handle_workflow_failure",
    # Task tracker operations
    "get_incomplete_tasks",
    "get_task_counts",
    "has_incomplete_work",
    "is_task_done",
    "TaskInfo",
    # Exception types
    "TaskTrackerError",
    "TaskTrackerFileNotFoundError",
    "TaskTrackerSectionNotFoundError",
    # Commit operations (lazy loaded)
    "generate_commit_message_with_llm",
    "parse_llm_commit_response",
    "strip_claude_footers",
]


def __getattr__(name: str) -> Any:
    """Resolve commit_operations and label_transitions names on first access.

    Keeps importing this package from loading commit_operations (LLM stack)
    and label_transitions at startup.

    Returns:
        The requested attribute from commit_operations or label_transitions.

    Raises:
        AttributeError: If the attribute is not found in this module.
    """
    if name in (
        "generate_commit_message_with_llm",
        "parse_llm_commit_response",
        "strip_claude_footers",
    ):
        from . import commit_operations  # noqa: PLC0415  # startup

        return getattr(commit_operations, name)
    if name == "update_workflow_label":
        from .label_transitions import (  # noqa: PLC0415  # startup
            update_workflow_label,
        )

        return update_workflow_label
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
