"""Steps of the create_plan workflow.

Each step takes the run context, calls a technical helper and returns its
result or raises :class:`WorkflowAbort`. Steps never return exit codes and
never touch labels or comments; the workflow runtime reports an abort.
"""

import logging

from mcp_coder.constants import DEFAULT_IGNORED_BUILD_ARTIFACTS
from mcp_coder.mcp_workspace_git import (
    commit_all_changes,
    git_push,
    is_working_directory_clean,
)
from mcp_coder.mcp_workspace_github import IssueData
from mcp_coder.workflow_steps import commit
from mcp_coder.workflow_steps.commit import format_best_effort
from mcp_coder.workflow_steps.constants import WORKFLOW_PUSH_ATTEMPTS
from mcp_coder.workflow_utils.failure_handling import WorkflowAbort
from mcp_coder.workflow_utils.phase_log import log_phase
from mcp_coder.workflow_utils.runtime import RunContext, log_step

from .definition import PLAN_CREATION_LABEL
from .prerequisites import (
    BaseBranchMissingError,
    IssueReadError,
    check_pr_info_not_exists,
    check_prerequisites,
    create_pr_info_structure,
    manage_branch,
    validate_output_files,
)
from .prompts import run_planning_prompts

logger = logging.getLogger(__name__)


def require_clean_tree(run: RunContext) -> None:
    """Open step 1 and stop when the git working directory is not clean.

    Args:
        run: The run context.

    Raises:
        WorkflowAbort: ``prereq`` when the tree is dirty or cannot be checked.
    """
    log_step(run.definition, "prerequisites")
    stage = "Prerequisites (git working directory not clean)"
    try:
        clean = is_working_directory_clean(
            run.project_dir, ignore_files=DEFAULT_IGNORED_BUILD_ARTIFACTS
        )
    except ValueError as e:
        raise WorkflowAbort("prereq", stage, str(e)) from e
    if not clean:
        raise WorkflowAbort("prereq", stage, "Git working directory is not clean")


def require_issue(run: RunContext) -> IssueData:
    """Fetch the run's issue and check the plan prerequisites.

    Args:
        run: The run context.

    Returns:
        The fetched issue.

    Raises:
        WorkflowAbort: ``prereq`` when the run has no issue number, the issue
            is not found, or it cannot be read from GitHub.
    """
    if run.issue_number is not None:
        try:
            success, issue = check_prerequisites(run.project_dir, run.issue_number)
        except IssueReadError as e:
            logger.error("%s", e)
            raise WorkflowAbort(
                "prereq", "Prerequisites (GitHub read failed)", str(e)
            ) from e
        if success:
            return issue
    logger.error("Prerequisites validation failed")
    raise WorkflowAbort(
        "prereq",
        "Prerequisites (issue not found)",
        f"Issue #{run.issue_number} not found or prerequisites failed",
    )


def checkout_issue_branch(run: RunContext, issue: IssueData) -> None:
    """Open step 2: get or create the issue's branch and check it out.

    Args:
        run: The run context.
        issue: The issue whose branch is checked out.

    Raises:
        WorkflowAbort: ``prereq`` when the base branch is missing on origin or
            the branch cannot be created or checked out.
    """
    log_step(run.definition, "branch")
    base_branch = issue.get("base_branch")
    if base_branch:
        logger.info("Using base branch from issue: %s", base_branch)
    try:
        branch_name = manage_branch(
            run.project_dir,
            issue["number"],
            issue["title"],
            base_branch=base_branch,
        )
    except BaseBranchMissingError as e:
        logger.error("%s", e)
        raise WorkflowAbort(
            "prereq", "Branch management (base branch missing)", str(e)
        ) from e
    if branch_name is None:
        logger.error("Branch management failed")
        raise WorkflowAbort(
            "prereq",
            "Branch management (branch creation failed)",
            "Failed to create or checkout branch",
        )


def require_formatter_config(run: RunContext) -> None:
    """Stop the run when the formatter configuration cannot be used.

    Args:
        run: The run context.

    Raises:
        WorkflowAbort: ``prereq`` when the formatter config has an error.
    """  # noqa: DOC502 - raised by the shared step
    commit.require_formatter_config(
        run, reason="prereq", stage="Prerequisites (formatter config)"
    )


def create_pr_info(run: RunContext) -> None:
    """Open step 3: create the pr_info/ directory structure.

    Args:
        run: The run context.

    Raises:
        WorkflowAbort: ``prereq`` when pr_info/ already exists or cannot be
            created.
    """
    log_step(run.definition, "pr_info")
    if not check_pr_info_not_exists(run.project_dir):
        logger.error(
            "pr_info/ directory already exists. Please clean up before creating a new plan."
        )
        raise WorkflowAbort(
            "prereq",
            "Workspace setup (pr_info/ already exists)",
            "pr_info/ directory already exists",
        )
    if not create_pr_info_structure(run.project_dir):
        logger.error("Failed to create pr_info/ directory structure")
        raise WorkflowAbort(
            "prereq",
            "Workspace setup (directory creation failed)",
            "Failed to create pr_info/ directory structure",
        )


def plan_with_llm(run: RunContext, issue: IssueData) -> None:
    """Run the planning prompt chain; it logs steps 4-6 as each prompt starts.

    Args:
        run: The run context.
        issue: The issue the plan is created for.

    Raises:
        WorkflowAbort: From the prompt chain when a prompt fails.
    """  # noqa: DOC502 - raised by run_planning_prompts
    run_planning_prompts(
        run.project_dir,
        issue,
        run.provider,
        run.mcp_config,
        run.settings_file,
    )


def require_plan_files(run: RunContext) -> None:
    """Open step 7: check that the plan's required output files exist.

    Args:
        run: The run context.

    Raises:
        WorkflowAbort: ``general`` when a required output file is missing.
    """
    log_step(run.definition, "validation")
    if not validate_output_files(run.project_dir):
        logger.error("Output files validation failed")
        raise WorkflowAbort(
            "general", "Output validation", "Required output files not found"
        )


def commit_and_push(run: RunContext, message: str) -> None:
    """Format, commit all changes and push them.

    Each abort is raised after its ``log_phase`` block has closed, so the
    phase end line is logged before the failure is reported.

    Args:
        run: The run context.
        message: Commit message, prefixed with the plan creation label.

    Raises:
        WorkflowAbort: ``general`` when the commit or the push fails.
    """
    logger.info("Committing generated plan...")
    format_best_effort(run.project_dir, "plan commit")
    with log_phase("plan_commit") as phase:
        commit_result = commit_all_changes(
            f"{PLAN_CREATION_LABEL}: {message}", run.project_dir
        )
        if not commit_result["success"]:
            phase.fail()
    if not commit_result["success"]:
        commit_error = commit_result.get("error") or "unknown error"
        logger.error(f"Commit failed: {commit_error}")
        raise WorkflowAbort(
            "general", "Commit & push", f"Commit failed: {commit_error}"
        )
    logger.info(f"Committed with hash: {commit_result['commit_hash']}")

    logger.info("Pushing changes to remote...")
    with log_phase("plan_push") as phase:
        push_result = git_push(run.project_dir, attempts=WORKFLOW_PUSH_ATTEMPTS)
        if not push_result["success"]:
            phase.fail()
    if not push_result["success"]:
        push_error = push_result.get("error") or "unknown error"
        logger.error(f"Push failed: {push_error}")
        raise WorkflowAbort("general", "Commit & push", f"Push failed: {push_error}")
    logger.info("Successfully pushed changes to remote")
