"""Definition of the fix_ci workflow: labels and comment parts."""

from pathlib import Path

from mcp_coder.workflow_utils.runtime import (
    CommentParts,
    RunContext,
    WorkflowDefinition,
)

# Every abort reason maps to the general label.
FAILURE_LABELS = {"general": "pr_ci_failed"}

# Abort reason -> Category shown in the "Failed" comment.
CATEGORY_DISPLAY = {
    "general": "General",
    "auth": "Auth",
    "timeout": "Llm Timeout",
    "mcp_unavailable": "Mcp Unavailable",
    "branch_moved": "Branch Moved",
    "ci_fix_exhausted": "Ci Fix Exhausted",
}


def success_label(_project_dir: Path) -> str:
    """Return the label a green CI moves the issue back to.

    Args:
        _project_dir: Path to the project directory (unused).

    Returns:
        ``"pr_created"``.
    """
    return "pr_created"


def failed_parts(run: RunContext, reason: str) -> CommentParts:
    """Return the extra parts of a fix_ci "Failed" comment: the Category.

    Args:
        run: The run context (unused).
        reason: Failure reason of the abort; unknown reasons show ``General``.

    Returns:
        The Category field and no extra section.
    """
    del run
    return [("Category", CATEGORY_DISPLAY.get(reason, "General"))], None


FIX_CI = WorkflowDefinition(
    display_name="CI Fix",
    busy_label_id="fixing_ci",
    failure_labels=FAILURE_LABELS,
    step_texts={},
    success_label_id=success_label,
    failed_parts=failed_parts,
    crash_label_id="ci_fix_failed",
)
