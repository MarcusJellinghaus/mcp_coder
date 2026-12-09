"""Prerequisites validation for the create_plan workflow.

Functions for validating git state, GitHub issues, branch management,
pr_info directory setup, and output file validation.
"""

import logging
import sys
from pathlib import Path

from mcp_coder.mcp_workspace_git import checkout_branch
from mcp_coder.mcp_workspace_github import (
    BodyTrust,
    GitHubRateLimitError,
    IssueBranchManager,
    IssueData,
    IssueManager,
    create_empty_issue_data,
)
from mcp_coder.utils.repo_config import get_repo_flag
from mcp_coder.utils.text_io import write_repo_text
from mcp_coder.workflow_utils.base_branch import check_base_branch_on_origin
from mcp_coder.workflow_utils.issue_trust import evaluate_body_trust
from mcp_coder.workflow_utils.label_transitions import apply_final_label
from mcp_coder.workflow_utils.phase_log import log_phase
from mcp_coder.workflow_utils.task_tracker import TASK_TRACKER_TEMPLATE

# Setup logger
logger = logging.getLogger(__name__)


class BaseBranchMissingError(Exception):
    """The issue's base branch does not exist on origin."""


@log_phase("prerequisites")
def check_prerequisites(project_dir: Path, issue_number: int) -> tuple[bool, IssueData]:
    """Validate prerequisites for plan creation workflow.

    Validates that the specified GitHub issue exists and is accessible.

    Note: Git working directory cleanliness is checked by the orchestrator
    in ``run_create_plan_workflow`` before this function runs, so this
    function does not re-check it.

    Args:
        project_dir: Path to the project directory containing git repository
        issue_number: GitHub issue number to validate

    Returns:
        Tuple of (success: bool, issue_data: IssueData)
        - success: True if all prerequisites pass, False otherwise
        - issue_data: IssueData object with issue details, or empty IssueData on failure
    """
    logger.info("Checking prerequisites for plan creation...")

    # Create empty IssueData for failure cases
    empty_issue_data = create_empty_issue_data()

    # Fetch and validate GitHub issue
    try:
        issue_manager = IssueManager(project_dir)
        issue_data = issue_manager.get_issue(issue_number)  # pylint: disable=no-member

        # Check if issue was found (number == 0 indicates not found)
        if issue_data["number"] == 0:
            logger.error(f"✗ Issue #{issue_number} not found or not accessible")
            return (False, empty_issue_data)

        logger.info(f"✓ Issue #{issue_data['number']} exists: '{issue_data['title']}'")

    except Exception as e:  # pylint: disable=broad-exception-caught  # TODO: narrow exception type
        logger.error(f"✗ Error fetching issue #{issue_number}: {e}")
        return (False, empty_issue_data)

    # Warn only: the plan run continues on an untrusted body
    try:
        trust = evaluate_body_trust(issue_manager, issue_data)
        if trust.status is BodyTrust.UNTRUSTED:
            logger.warning(
                "⚠ Issue #%d body is untrusted (%s) — continuing; "
                "plan input is not vetted",
                issue_number,
                trust.reason,
            )
        elif trust.status is BodyTrust.LOOKUP_FAILED:
            logger.warning(
                "⚠ Could not verify body trust for issue #%d (%s) — continuing",
                issue_number,
                trust.reason,
            )
    except GitHubRateLimitError:
        logger.warning(
            "⚠ GitHub rate limit while checking body trust for issue #%d — continuing",
            issue_number,
        )

    logger.info("All prerequisites passed")
    return (True, issue_data)


@log_phase("branch")
def manage_branch(
    project_dir: Path,
    issue_number: int,
    issue_title: str,  # pylint: disable=unused-argument
    base_branch: str | None = None,
) -> str | None:
    """Get existing linked branch or create new one.

    Args:
        project_dir: Path to the project directory containing git repository
        issue_number: GitHub issue number to link branch to
        issue_title: GitHub issue title for branch name generation
        base_branch: Optional base branch to create from (uses repo default if None)

    Returns:
        Branch name if successful, None on error

    Raises:
        BaseBranchMissingError: If a new branch is needed and ``base_branch``
            does not exist on origin.
    """
    logger.info("Managing branch for issue #%d...", issue_number)

    try:
        # Create IssueBranchManager instance
        manager = IssueBranchManager(project_dir)

        # Get linked branches
        linked_branches = manager.get_linked_branches(issue_number)

        # If linked branches exist, use the first one
        if linked_branches:
            branch_name = linked_branches[0]
            logger.info("Using existing linked branch: %s", branch_name)
        else:
            if base_branch:
                missing_err = check_base_branch_on_origin(project_dir, base_branch)
                if missing_err:
                    raise BaseBranchMissingError(missing_err)

            # Create new branch on GitHub
            result = manager.create_remote_branch_for_issue(
                issue_number,
                base_branch=base_branch,
            )
            if not result["success"]:
                logger.error(
                    "Failed to create branch: %s", result.get("error", "Unknown error")
                )
                return None
            branch_name = result["branch_name"]
            logger.info("Created new branch: %s", branch_name)

        # Checkout the branch locally
        if not checkout_branch(branch_name, project_dir):
            logger.error("Failed to checkout branch: %s", branch_name)
            return None

        logger.info("Switched to branch: %s", branch_name)
        return branch_name

    except BaseBranchMissingError:
        raise
    except Exception as e:  # pylint: disable=broad-exception-caught  # TODO: narrow exception type
        logger.error("Error managing branch: %s", e)
        return None


def check_pr_info_not_exists(project_dir: Path) -> bool:
    """Check that pr_info/ directory does not exist.

    Args:
        project_dir: Path to the project directory

    Returns:
        True if pr_info/ does not exist, False if it exists
    """
    pr_info_dir = project_dir / "pr_info"

    return not pr_info_dir.exists()


@log_phase("output_validation")
def validate_output_files(project_dir: Path) -> bool:
    """Validate required output files exist.

    Args:
        project_dir: Path to the project directory

    Returns:
        True if files exist, False otherwise
    """
    logger.info("Validating output files...")

    summary_path = project_dir / "pr_info" / "steps" / "summary.md"
    step_1_path = project_dir / "pr_info" / "steps" / "step_1.md"

    if not summary_path.exists():
        logger.error(f"Required file not found: {summary_path}")
        return False

    if not step_1_path.exists():
        logger.error(f"Required file not found: {step_1_path}")
        return False

    logger.info("✓ Required output files exist")
    return True


@log_phase("pr_info_setup")
def create_pr_info_structure(project_dir: Path) -> bool:
    """Create pr_info/ directory structure and TASK_TRACKER.md.

    Creates:
    - pr_info/
    - pr_info/steps/
    - pr_info/TASK_TRACKER.md (from template)

    Args:
        project_dir: Path to the project directory

    Returns:
        True if successful, False on error
    """
    try:
        # Build base path
        pr_info_dir = project_dir / "pr_info"

        # Create pr_info/ directory
        pr_info_dir.mkdir(parents=True, exist_ok=False)

        # Create pr_info/steps/ directory
        steps_dir = pr_info_dir / "steps"
        steps_dir.mkdir()

        # Write TASK_TRACKER_TEMPLATE to pr_info/TASK_TRACKER.md
        task_tracker_path = pr_info_dir / "TASK_TRACKER.md"
        write_repo_text(task_tracker_path, TASK_TRACKER_TEMPLATE)

        logger.info("Created pr_info/ directory structure successfully")
        return True

    except Exception as e:  # pylint: disable=broad-exception-caught  # TODO: narrow exception type
        logger.error(f"Failed to create pr_info/ directory structure: {e}")
        return False


def resolve_project_dir(project_dir_arg: str | None) -> Path:
    """Convert project directory argument to absolute Path, with validation.

    Args:
        project_dir_arg: Optional project directory path string, uses current directory if None

    Returns:
        Validated absolute Path to the project directory. Calls sys.exit(1) on validation failure.
    """
    # Use current directory if no argument provided
    project_path = Path.cwd() if project_dir_arg is None else Path(project_dir_arg)

    # Resolve to absolute path
    try:
        project_path = project_path.resolve()
    except (OSError, ValueError) as e:
        logger.error(f"Invalid project directory path: {e}")
        sys.exit(1)

    # Validate directory exists
    if not project_path.exists():
        logger.error(f"Project directory does not exist: {project_path}")
        sys.exit(1)

    # Validate it's a directory
    if not project_path.is_dir():
        logger.error(f"Project path is not a directory: {project_path}")
        sys.exit(1)

    # Validate directory is accessible
    try:
        # Test read access by listing directory
        list(project_path.iterdir())
    except PermissionError:
        logger.error(f"No read access to project directory: {project_path}")
        sys.exit(1)

    # Validate directory contains .git subdirectory
    git_dir = project_path / ".git"
    if not git_dir.exists():
        logger.error(f"Project directory is not a git repository: {project_path}")
        sys.exit(1)

    return project_path


def update_success_label(project_dir: Path, issue_number: int) -> int:
    """Transition the issue label after a successful plan run.

    Selects the review label based on the ``auto_review_plan`` repo flag
    (``plan_review_bot`` when enabled, otherwise ``plan_review``) and applies
    it via ``apply_final_label`` (one retry).

    Args:
        project_dir: Path to the project directory
        issue_number: GitHub issue number whose label should be updated

    Returns:
        0 if the label was applied, 1 if it could not be applied.
    """
    to_label_id = (
        "plan_review_bot"
        if get_repo_flag(project_dir, "auto_review_plan")
        else "plan_review"
    )
    return apply_final_label(project_dir, "planning", to_label_id, issue_number)
