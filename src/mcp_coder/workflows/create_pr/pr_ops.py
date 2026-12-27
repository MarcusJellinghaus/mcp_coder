"""Git and GitHub operations of the create-pr workflow.

Technical helpers: PR creation, branch-issue linkage, PR assignee, cleanup
commit + push and the closing-references fallback. Must not import
``create_pr.core``.
"""

import logging
from pathlib import Path

from mcp_coder.constants import DEFAULT_IGNORED_BUILD_ARTIFACTS
from mcp_coder.mcp_workspace_git import (
    commit_all_changes,
    extract_issue_number_from_branch,
    get_current_branch_name,
    git_push,
    is_working_directory_clean,
)
from mcp_coder.mcp_workspace_github import (
    IssueBranchManager,
    PullRequestData,
    PullRequestManager,
    detect_base_branch,
    get_authenticated_username,
)
from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.utils.repo_config import get_repo_flag
from mcp_coder.workflow_steps.constants import WORKFLOW_PUSH_ATTEMPTS
from mcp_coder.workflow_utils.base_branch import check_base_branch_on_origin
from mcp_coder.workflow_utils.branch_linkage import is_branch_linked_to_issue
from mcp_coder.workflow_utils.phase_log import log_phase
from mcp_coder.workflows.create_pr.cleanup import cleanup_repository
from mcp_coder.workflows.create_pr.helpers import PR_CREATION_LABEL

logger = logging.getLogger(__name__)


@log_phase("pr_create")
def create_pull_request(
    project_dir: Path, title: str, body: str
) -> tuple[PullRequestData | None, str | None]:
    """Create GitHub pull request using PullRequestManager.

    Args:
        project_dir: Path to project directory
        title: PR title
        body: PR body/description

    Returns:
        Tuple of (PullRequestData dict, None) on success,
        (None, error_message) on failure.
    """
    logger.info("Creating GitHub pull request...")

    # Get current and base branches
    current_branch = get_current_branch_name(project_dir)
    if current_branch is None:
        logger.error("Could not determine current branch")
        return None, "Could not determine current branch"

    base_branch = detect_base_branch(project_dir, current_branch=current_branch)
    if base_branch is None:
        logger.error(
            "Could not detect base branch for PR creation.\n"
            "Tip: Add '### Base Branch' section to your GitHub issue (only honoured "
            "when the issue body is trusted — see docs/repository-setup/github.md)."
        )
        return None, "Could not detect base branch for PR creation"

    missing_err = check_base_branch_on_origin(project_dir, base_branch)
    if missing_err:
        logger.error(missing_err)
        return None, missing_err

    try:
        # Create PR using PullRequestManager
        pr_manager = PullRequestManager(project_dir)
        pr_result = pr_manager.create_pull_request(
            title=title,
            head_branch=current_branch,
            base_branch=base_branch,
            body=body,
        )

        return pr_result, None

    except Exception as e:  # pylint: disable=broad-exception-caught  # TODO: narrow exception type
        logger.error(f"Error creating pull request: {e}")
        return None, f"Error creating pull request: {e}"


@log_phase("branch_linkage")
def validate_branch_issue_linkage(project_dir: Path) -> int | None:
    """Validate current branch is linked to an issue.

    "Linked" means the branch is a linked branch of the issue, or the head
    of an open PR that closes the issue.

    Args:
        project_dir: Path to the project directory

    Returns:
        Issue number if branch is linked, None otherwise (not linked,
        lookup failed, or an error occurred)
    """
    try:
        # 1. Get current branch name
        branch_name = get_current_branch_name(project_dir)
        if not branch_name:
            logger.warning("Could not determine current branch name")
            return None

        # 2. Extract issue number from branch name
        issue_number = extract_issue_number_from_branch(branch_name)
        if issue_number is None:
            logger.warning(
                f"Branch name '{branch_name}' does not start with issue number"
            )
            return None

        # 3. Check linked branches and open closing PRs (helper logs outcome)
        branch_manager = IssueBranchManager(project_dir=project_dir)
        if is_branch_linked_to_issue(branch_manager, issue_number, branch_name):
            return issue_number
        return None

    except Exception as e:  # pylint: disable=broad-exception-caught  # TODO: narrow exception type
        logger.error(f"Error validating branch-issue linkage: {e}")
        return None


@log_phase("pr_assignee")
def add_pr_assignee_best_effort(project_dir: Path, pr_number: int) -> None:
    """Assign the PR to the authenticated user on the auto-review path only.

    No-op when auto_review_implementation is off for the repo. Best-effort:
    logs a warning on failure, never raises.

    Args:
        project_dir: Path to the project directory (git remote → repo config).
        pr_number: Number of the freshly created pull request.
    """
    if not get_repo_flag(project_dir, "auto_review_implementation"):
        return

    try:
        username = get_authenticated_username()
        PullRequestManager(project_dir).add_assignees(pr_number, username)
        logger.info("Assigned PR #%s to %s", pr_number, username)
    except Exception as e:  # pylint: disable=broad-exception-caught  # best-effort; never fail the workflow
        logger.warning("assignee-add failed (non-blocking): %s", e)


@log_phase("cleanup")
def cleanup_commit_push(project_dir: Path) -> tuple[str, str] | None:
    """Clean up pr_info/ and profiler output, commit, push.

    Args:
        project_dir: Path to the project directory.

    Returns:
        None on success, else (stage, message) of the failure.
    """
    # Step 3: Clean up repository
    logger.log(OUTPUT, "%s step 3/5: Cleaning up repository...", PR_CREATION_LABEL)
    if not cleanup_repository(project_dir):
        logger.error("Repository cleanup failed")
        return "cleanup", "Repository cleanup failed"

    # Check if there are changes to commit
    if not is_working_directory_clean(
        project_dir, ignore_files=DEFAULT_IGNORED_BUILD_ARTIFACTS
    ):
        # Commit cleanup changes
        logger.info("Committing cleanup changes...")
        commit_result = commit_all_changes(
            f"{PR_CREATION_LABEL}: remove pr_info/", project_dir
        )

        if not commit_result["success"]:
            # Ignore "No staged files" - this is expected when cleanup had no effect
            error_msg = commit_result.get("error") or ""
            if "No staged files" not in error_msg:
                logger.error(
                    f"Failed to commit cleanup changes: {commit_result['error']}"
                )
                return "cleanup", f"Failed to commit cleanup: {commit_result['error']}"
            logger.info("No cleanup changes to commit (files were already clean)")
        else:
            logger.info("Cleanup committed: %s", commit_result["commit_hash"])
    else:
        logger.info("No cleanup changes to commit")

    # Step 4: Push commits
    logger.log(OUTPUT, "%s step 4/5: Pushing commits...", PR_CREATION_LABEL)
    push_result = git_push(project_dir, attempts=WORKFLOW_PUSH_ATTEMPTS)
    if not push_result["success"]:
        logger.error(f"Failed to push commits: {push_result['error']}")
        return "push", push_result.get("error", "Unknown push error")
    logger.info("Commits pushed successfully")
    return None


@log_phase("closing_refs_fallback")
def resolve_issue_from_pr(project_dir: Path, pr_number: int) -> int | None:
    """Closing-references fallback: first issue the PR closes, or None. Never raises.

    Args:
        project_dir: Path to the project directory.
        pr_number: Number of the pull request to query.

    Returns:
        The first closing issue number, or None if none found or lookup failed.
    """
    logger.info("Attempting fallback: querying PR closing issues references...")
    try:
        pr_mgr = PullRequestManager(project_dir)
        closing_issues = pr_mgr.get_closing_issue_numbers(pr_number)
        if len(closing_issues) == 1:
            logger.info("Fallback found closing issue #%s from PR", closing_issues[0])
            return closing_issues[0]
        if len(closing_issues) > 1:
            logger.warning(
                "Multiple closing issues found: %s, using first (#%s)",
                closing_issues,
                closing_issues[0],
            )
            return closing_issues[0]
        logger.debug("No closing issues found for PR #%s", pr_number)
    except Exception as e:  # pylint: disable=broad-exception-caught
        logger.warning("Failed to query closing issues (non-blocking): %s", e)
    return None
