"""Definition of the implement workflow: labels, step texts, comment parts."""

from dataclasses import dataclass
from pathlib import Path

from mcp_coder.utils.repo_config import get_repo_flag
from mcp_coder.workflow_utils.failure_handling import (
    CommentField,
    format_elapsed_time,
    get_diff_stat,
)
from mcp_coder.workflow_utils.runtime import (
    CommentParts,
    RunContext,
    WorkflowDefinition,
)
from mcp_coder.workflow_utils.task_tracker import get_task_counts

from .constants import IMPLEMENT_LABEL, PR_INFO_DIR

# Full implement failure taxonomy: reason string -> label ID in labels.json.
FAILURE_LABELS: dict[str, str] = {
    "general": "implementing_failed",
    "timeout": "llm_timeout",
    "mcp_unavailable": "mcp_unavailable",
    "task_tracker_prep_failed": "task_tracker_prep_failed",
    "no_changes_after_retries": "no_changes_after_retries",
    # Deliberately shares the label above: the operator action is identical
    # whether the agent did nothing or did plenty and moved nothing.
    "no_progress_after_retries": "no_changes_after_retries",
    "blocked": "implementation_blocked",
    "ci_fix_exhausted": "ci_fix_needed",
    "branch_moved": "ci_fix_needed",
    # The check fix loop hit its cap. Shares the general label so the label
    # set and the coordinator stay unchanged.
    "checks_exhausted": "implementing_failed",
    # The LLM rejected the credentials. Shares the general label too; the
    # Category and the error text tell the operator to log in again.
    "auth": "implementing_failed",
    # A check stage returned an `error` result (tool timeout, missing tool,
    # toolkit config error). Shares the general label so the label set and
    # the coordinator stay unchanged.
    "check_error": "implementing_failed",
}

# Maps a reason -> the human-readable Category text used in the failure
# comment. Only `timeout` diverges from a naive title-cased reason: it must render
# "Llm Timeout", NOT "Timeout".
CATEGORY_DISPLAY: dict[str, str] = {
    "general": "General",
    "timeout": "Llm Timeout",
    "mcp_unavailable": "Mcp Unavailable",
    "task_tracker_prep_failed": "Task Tracker Prep Failed",
    "no_changes_after_retries": "No Changes After Retries",
    "no_progress_after_retries": "No Progress After Retries",
    "blocked": "Blocked",
    "ci_fix_exhausted": "Ci Fix Exhausted",
    "branch_moved": "Branch Moved",
    "checks_exhausted": "Checks Exhausted",
    "auth": "Auth",
    "check_error": "Check Error",
}


@dataclass(frozen=True)
class ImplementResult:
    """Return value of the implement script.

    Attributes:
        completed: Number of tasks completed in this run.
    """

    completed: int


def success_label(project_dir: Path) -> str:
    """Return the review label a successful implement run moves the issue to.

    Args:
        project_dir: Path to the project directory.

    Returns:
        ``"code_review_bot"`` when the ``auto_review_implementation`` repo flag
        is set, otherwise ``"code_review"``.
    """
    if get_repo_flag(project_dir, "auto_review_implementation"):
        return "code_review_bot"
    return "code_review"


def comment_parts(reason: str, project_dir: Path) -> tuple[list[CommentField], str]:
    """Category + Progress fields and the ### Uncommitted Changes section.

    Shared by the "Failed" and the "Crashed" comment. The Category is rendered
    from :data:`CATEGORY_DISPLAY` (falling back to the ``"general"`` display),
    not by title-casing ``reason``. Progress is the done/total count read from
    the task tracker; it is omitted when the tracker is missing, unparseable
    or has no tasks.

    Args:
        reason: Failure reason string (key of :data:`FAILURE_LABELS`).
        project_dir: Path to the project git repository.

    Returns:
        ``(fields, section)`` for the failure comment.
    """
    category = CATEGORY_DISPLAY.get(reason, CATEGORY_DISPLAY["general"])
    try:
        total, done = get_task_counts(str(project_dir / PR_INFO_DIR))
    except Exception:  # pylint: disable=broad-exception-caught
        # Missing / unparseable tracker: the comment must still be posted.
        total, done = 0, 0
    progress_value = f"{done}/{total} tasks completed" if total > 0 else None
    diff = get_diff_stat(project_dir)
    section = f"### Uncommitted Changes\n```\n{diff or 'No uncommitted changes'}\n```"
    return [("Category", category), ("Progress", progress_value)], section


def failed_parts(run: RunContext, reason: str) -> CommentParts:
    """Return the extra parts of an implement "Failed" comment.

    Args:
        run: The run context; only its project directory is used.
        reason: Failure reason of the abort; selects the Category.

    Returns:
        The Category / Progress fields and the "Uncommitted Changes" section.
    """
    return comment_parts(reason, run.project_dir)


def crashed_parts(run: RunContext) -> CommentParts:
    """Return the extra parts of an implement "Crashed" comment.

    Args:
        run: The run context; only its project directory is used.

    Returns:
        The general Category, Progress and the "Uncommitted Changes" section.
    """
    return comment_parts("general", run.project_dir)


def end_line(result: object, elapsed: float) -> str:
    """Return the line logged after a successful implement run.

    Args:
        result: Return value of the workflow script, an :class:`ImplementResult`.
        elapsed: Seconds since the workflow started.

    Returns:
        The success line with the task count when tasks were completed,
        otherwise the nothing-to-do line; both name the elapsed time.
    """
    completed = result.completed if isinstance(result, ImplementResult) else 0
    elapsed_text = format_elapsed_time(elapsed)
    if completed > 0:
        return (
            "Implement workflow completed successfully! "
            f"Processed {completed} task(s) in {elapsed_text}."
        )
    return f"No incomplete implementation tasks found - workflow complete in {elapsed_text}."


IMPLEMENT = WorkflowDefinition(
    display_name="Implementation",
    busy_label_id="implementing",
    failure_labels=FAILURE_LABELS,
    step_texts={
        "final_checks": f"{IMPLEMENT_LABEL}: final checks",
        "ci_check": f"{IMPLEMENT_LABEL}: CI check",
    },
    success_label_id=success_label,
    failed_parts=failed_parts,
    crashed_parts=crashed_parts,
    end_line=end_line,
)
