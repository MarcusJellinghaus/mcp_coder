"""Definition of the create_plan workflow: labels, step texts, comment parts."""

from pathlib import Path

from mcp_coder.utils.repo_config import get_repo_flag
from mcp_coder.workflow_utils.failure_handling import (
    format_elapsed_time,
    get_diff_stat,
)
from mcp_coder.workflow_utils.runtime import (
    CommentParts,
    RunContext,
    WorkflowDefinition,
)

# Names the plan commit and opens each step's console section.
PLAN_CREATION_LABEL = "Plan creation"


def success_label(project_dir: Path) -> str:
    """Return the review label a successful plan run moves the issue to.

    Args:
        project_dir: Path to the project directory.

    Returns:
        ``"plan_review_bot"`` when the ``auto_review_plan`` repo flag is set,
        otherwise ``"plan_review"``.
    """
    if get_repo_flag(project_dir, "auto_review_plan"):
        return "plan_review_bot"
    return "plan_review"


def failed_parts(run: RunContext, reason: str) -> CommentParts:
    """Return the extra parts of a create_plan "Failed" comment.

    The same for every reason: no extra fields, and the uncommitted changes
    as an extra section when the working tree has any.

    Args:
        run: The run context; only its project directory is used.
        reason: Failure reason of the abort (unused).

    Returns:
        No extra fields and the "Uncommitted Changes" section, or ``None``.
    """
    del reason
    diff_stat = get_diff_stat(run.project_dir)
    extra = f"### Uncommitted Changes\n```\n{diff_stat}\n```" if diff_stat else None
    return [], extra


def end_line(result: object, elapsed: float) -> str:
    """Return the line logged after a successful plan run.

    Args:
        result: Return value of the workflow script (unused).
        elapsed: Seconds since the workflow started.

    Returns:
        The end line with the formatted elapsed time.
    """
    del result
    return f"Create plan workflow completed successfully in {format_elapsed_time(elapsed)}!"


CREATE_PLAN = WorkflowDefinition(
    display_name="Planning",
    busy_label_id="planning",
    # Other reasons (e.g. "auth") fall back to planning_failed.
    failure_labels={
        "general": "planning_failed",
        "timeout": "planning_llm_timeout",
        "mcp_unavailable": "planning_mcp",
        "prereq": "planning_prereq_failed",
    },
    step_texts={
        "prerequisites": f"{PLAN_CREATION_LABEL} step 1/7: Validating prerequisites...",
        "branch": f"{PLAN_CREATION_LABEL} step 2/7: Managing branch...",
        "pr_info": (
            f"{PLAN_CREATION_LABEL} step 3/7: "
            "Setting up pr_info/ directory structure..."
        ),
        "analysis": (
            f"{PLAN_CREATION_LABEL} step 4/7: "
            "Running initial analysis for issue #{number} '{title}'..."
        ),
        "simplification": (
            f"{PLAN_CREATION_LABEL} step 5/7: Running simplification review..."
        ),
        "plan": f"{PLAN_CREATION_LABEL} step 6/7: Generating implementation plan...",
        "validation": f"{PLAN_CREATION_LABEL} step 7/7: Validating output files...",
    },
    success_label_id=success_label,
    failed_parts=failed_parts,
    end_line=end_line,
)
