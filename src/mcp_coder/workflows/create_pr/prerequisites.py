"""Pre-PR checks for the create-pr workflow.

Must not import ``create_pr.core``.
"""

import logging
from pathlib import Path

from mcp_coder.mcp_workspace_git import get_current_branch_name
from mcp_coder.mcp_workspace_github import detect_base_branch
from mcp_coder.workflow_steps.prerequisites import check_git_clean, is_branch_not_base
from mcp_coder.workflow_utils.phase_log import log_phase
from mcp_coder.workflow_utils.task_tracker import (
    TaskTrackerFileNotFoundError,
    get_incomplete_tasks,
)

logger = logging.getLogger(__name__)


@log_phase("prerequisites")
def check_prerequisites(project_dir: Path) -> bool:
    """Validate prerequisites for PR creation workflow.

    Checks:
    1. Git working directory is clean
    2. No incomplete tasks exist
    3. Current branch is not the parent branch
    4. Current branch can be determined

    Args:
        project_dir: Path to project directory

    Returns:
        True if all prerequisites pass, False otherwise
    """
    logger.info("Checking prerequisites for PR creation...")

    # Check if git working directory is clean (shared workflow step)
    if not check_git_clean(project_dir):
        return False

    # Check for incomplete tasks
    try:
        pr_info_dir = str(project_dir / "pr_info")
        incomplete_tasks = get_incomplete_tasks(pr_info_dir)
        if incomplete_tasks:
            logger.error(f"Found {len(incomplete_tasks)} incomplete tasks:")
            for task in incomplete_tasks:
                logger.error(f"  - {task}")
            logger.error("Please complete all tasks before creating PR.")
            return False
        logger.info("✓ No incomplete tasks found")
    except TaskTrackerFileNotFoundError:
        logger.info("TASK_TRACKER.md not found - skipping task completeness check")
        # Continue with other prerequisites - task tracker is optional
    except Exception as e:  # pylint: disable=broad-exception-caught  # TODO: narrow exception type
        logger.error(f"Error checking incomplete tasks: {e}")
        return False

    # Check current branch (custom base resolved by the orchestrator; the
    # shared step only compares current vs base).
    try:
        current_branch = get_current_branch_name(project_dir)
        base_branch = detect_base_branch(project_dir, current_branch=current_branch)
    except Exception as e:  # pylint: disable=broad-exception-caught  # TODO: narrow exception type
        logger.error(f"Error checking branch status: {e}")
        return False

    if not is_branch_not_base(current_branch, base_branch):
        return False

    logger.info("All prerequisites passed")
    return True
