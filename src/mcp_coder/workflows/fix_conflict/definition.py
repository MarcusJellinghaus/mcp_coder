"""Definition of the fix_conflict workflow: labels and comment parts."""

from pathlib import Path

from mcp_coder.workflow_utils.runtime import (
    CommentParts,
    RunContext,
    WorkflowDefinition,
)


def success_label(_project_dir: Path) -> str:
    """Return the label a resolved conflict moves the issue back to.

    Args:
        _project_dir: Path to the project directory (unused).

    Returns:
        ``"pr_created"``.
    """
    return "pr_created"


def failed_parts(run: RunContext, reason: str) -> CommentParts:
    """Return the extra parts of a fix_conflict "Failed" comment.

    The verdict comment carries its own fields (Verdict, Reason, Base, ...),
    so the base Stage and Error fields are removed.

    Args:
        run: The run context (unused).
        reason: Failure reason of the abort (unused).

    Returns:
        Removals of the Stage and Error fields and no extra section.
    """
    del run, reason
    return [("Stage", None), ("Error", None)], None


FIX_CONFLICT = WorkflowDefinition(
    display_name="Fix Conflict",
    busy_label_id="fixing_merge_conflict",
    failure_labels={"general": "pr_merge_conflict"},
    step_texts={},
    success_label_id=success_label,
    failed_parts=failed_parts,
    crash_label_id="merge_conflict_failed",
)
