"""Core orchestration for the create_plan workflow.

Contains the main workflow orchestrator and helper functions.
"""

import logging
import time
from dataclasses import replace
from pathlib import Path

from mcp_coder.constants import DEFAULT_IGNORED_BUILD_ARTIFACTS
from mcp_coder.mcp_workspace_git import (
    commit_all_changes,
    git_push,
    is_working_directory_clean,
)
from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflow_steps.commit import check_formatter_config, format_best_effort
from mcp_coder.workflow_utils.failure_handling import (
    WorkflowFailure,
    build_failure_comment,
    format_elapsed_time,
    get_diff_stat,
    handle_workflow_failure,
    run_guarded,
)
from mcp_coder.workflow_utils.phase_log import log_phase

from .constants import FAILURE_LABELS, PLAN_CREATION_LABEL
from .prerequisites import (
    BaseBranchMissingError,
    check_pr_info_not_exists,
    check_prerequisites,
    create_pr_info_structure,
    manage_branch,
    update_success_label,
    validate_output_files,
)
from .prompts import run_planning_prompts

# Setup logger
logger = logging.getLogger(__name__)


def _handle_workflow_failure(
    failure: WorkflowFailure,
    project_dir: Path,
    update_issue_labels: bool,
    post_issue_comments: bool,
    issue_number: int,
) -> None:
    """Build the failure comment and delegate to the shared handler.

    ``failure`` is already the shared :class:`WorkflowFailure` (its ``category``
    is the resolved label ID), so no conversion is needed.
    """
    diff_stat = get_diff_stat(project_dir)
    extra = f"### Uncommitted Changes\n```\n{diff_stat}\n```" if diff_stat else None
    comment_body = build_failure_comment(
        project_dir,
        title="Planning",
        kind="Failed",
        fields=[("Stage", failure.stage), ("Error", failure.message)],
        elapsed=failure.elapsed_time,
        extra_section=extra,
    )
    handle_workflow_failure(
        failure=failure,
        comment_body=comment_body,
        project_dir=project_dir,
        from_label_id="planning",
        update_issue_labels=update_issue_labels,
        post_issue_comments=post_issue_comments,
        issue_number=issue_number,
    )


def run_create_plan_workflow(  # noqa: C901  # complexity baseline, #1886
    issue_number: int,
    project_dir: Path,
    provider: str,
    mcp_config: str | None = None,
    settings_file: str | None = None,
    update_issue_labels: bool = False,
    post_issue_comments: bool = False,
) -> int:
    """Main workflow orchestration function - creates implementation plan for GitHub issue.

    Args:
        issue_number: GitHub issue number to create plan for
        project_dir: Path to the project directory
        provider: LLM provider (e.g., 'claude')
        mcp_config: Optional path to MCP configuration file
        settings_file: Optional path to .claude/settings.local.json; forwarded to prompt_llm.
        update_issue_labels: If True, update GitHub issue labels on success
        post_issue_comments: If True, post failure comments on the issue when
            the workflow fails

    Returns:
        int: Exit code (0 for success, 1 for error)

    Note:
        The orchestrator body is wrapped in :func:`run_guarded`, which nets
        SIGTERM / ``sys.exit(1)`` (from ``_load_prompt_or_exit``) / unexpected
        exits into the general ``planning_failed`` label. Deliberate failure
        sites still call :func:`_handle_workflow_failure` with a precise label
        and ``return 1``.
    """
    # Note: Logging already setup by CLI layer
    # Note: project_dir already resolved and validated by CLI layer

    start_time = time.time()

    logger.info(f"Starting create plan workflow for project: {project_dir}")
    logger.info(f"GitHub issue number: {issue_number}")
    logger.info(f"LLM provider: {provider}")

    def body() -> int:  # noqa: C901  # complexity baseline, #1886
        # Step 1: Validate prerequisites
        logger.log(
            OUTPUT, "%s step 1/7: Validating prerequisites...", PLAN_CREATION_LABEL
        )

        # Check git working directory first (separate from check_prerequisites)
        try:
            if not is_working_directory_clean(
                project_dir, ignore_files=DEFAULT_IGNORED_BUILD_ARTIFACTS
            ):
                failure = WorkflowFailure(
                    category=FAILURE_LABELS["prereq"],
                    stage="Prerequisites (git working directory not clean)",
                    message="Git working directory is not clean",
                    elapsed_time=time.time() - start_time,
                )
                _handle_workflow_failure(
                    failure,
                    project_dir,
                    update_issue_labels,
                    post_issue_comments,
                    issue_number=issue_number,
                )
                return 1
        except ValueError as e:
            failure = WorkflowFailure(
                category=FAILURE_LABELS["prereq"],
                stage="Prerequisites (git working directory not clean)",
                message=str(e),
                elapsed_time=time.time() - start_time,
            )
            _handle_workflow_failure(
                failure,
                project_dir,
                update_issue_labels,
                post_issue_comments,
                issue_number=issue_number,
            )
            return 1

        success, issue_data = check_prerequisites(project_dir, issue_number)
        if not success:
            logger.error("Prerequisites validation failed")
            failure = WorkflowFailure(
                category=FAILURE_LABELS["prereq"],
                stage="Prerequisites (issue not found)",
                message=f"Issue #{issue_number} not found or prerequisites failed",
                elapsed_time=time.time() - start_time,
            )
            _handle_workflow_failure(
                failure,
                project_dir,
                update_issue_labels,
                post_issue_comments,
                issue_number=issue_number,
            )
            return 1

        # Step 2: Manage branch
        logger.log(OUTPUT, "%s step 2/7: Managing branch...", PLAN_CREATION_LABEL)
        base_branch = issue_data.get("base_branch")
        if base_branch:
            logger.info(f"Using base branch from issue: {base_branch}")
        try:
            branch_name = manage_branch(
                project_dir,
                issue_number,
                issue_data["title"],
                base_branch=base_branch,
            )
        except BaseBranchMissingError as e:
            logger.error("%s", e)
            failure = WorkflowFailure(
                category=FAILURE_LABELS["prereq"],
                stage="Branch management (base branch missing)",
                message=str(e),
                elapsed_time=time.time() - start_time,
            )
            _handle_workflow_failure(
                failure,
                project_dir,
                update_issue_labels,
                post_issue_comments,
                issue_number=issue_number,
            )
            return 1
        if branch_name is None:
            logger.error("Branch management failed")
            failure = WorkflowFailure(
                category=FAILURE_LABELS["prereq"],
                stage="Branch management (branch creation failed)",
                message="Failed to create or checkout branch",
                elapsed_time=time.time() - start_time,
            )
            _handle_workflow_failure(
                failure,
                project_dir,
                update_issue_labels,
                post_issue_comments,
                issue_number=issue_number,
            )
            return 1

        # After manage_branch: the plan branch may start from a base with a
        # different formatter config. Before create_pr_info_structure: a
        # failure here leaves no pr_info/ behind.
        formatter_err = check_formatter_config(project_dir, warn_legacy_key=True)
        if formatter_err:
            failure = WorkflowFailure(
                category=FAILURE_LABELS["prereq"],
                stage="Prerequisites (formatter config)",
                message=formatter_err,
                elapsed_time=time.time() - start_time,
            )
            _handle_workflow_failure(
                failure,
                project_dir,
                update_issue_labels,
                post_issue_comments,
                issue_number=issue_number,
            )
            return 1

        # Step 3: Check pr_info/ doesn't exist and create structure
        logger.log(
            OUTPUT,
            "%s step 3/7: Setting up pr_info/ directory structure...",
            PLAN_CREATION_LABEL,
        )
        if not check_pr_info_not_exists(project_dir):
            logger.error(
                "pr_info/ directory already exists. Please clean up before creating a new plan."
            )
            failure = WorkflowFailure(
                category=FAILURE_LABELS["prereq"],
                stage="Workspace setup (pr_info/ already exists)",
                message="pr_info/ directory already exists",
                elapsed_time=time.time() - start_time,
            )
            _handle_workflow_failure(
                failure,
                project_dir,
                update_issue_labels,
                post_issue_comments,
                issue_number=issue_number,
            )
            return 1

        if not create_pr_info_structure(project_dir):
            logger.error("Failed to create pr_info/ directory structure")
            failure = WorkflowFailure(
                category=FAILURE_LABELS["prereq"],
                stage="Workspace setup (directory creation failed)",
                message="Failed to create pr_info/ directory structure",
                elapsed_time=time.time() - start_time,
            )
            _handle_workflow_failure(
                failure,
                project_dir,
                update_issue_labels,
                post_issue_comments,
                issue_number=issue_number,
            )
            return 1

        # Steps 4-6: run_planning_prompts logs each one as it starts
        prompt_success, prompt_failure = run_planning_prompts(
            project_dir,
            issue_data,
            provider,
            mcp_config,
            settings_file,
        )
        if not prompt_success:
            logger.error("Planning prompts execution failed")
            # prompt_failure is set whenever prompt_success is falsy.
            assert prompt_failure is not None  # noqa: S101
            prompt_failure = replace(
                prompt_failure, elapsed_time=time.time() - start_time
            )
            _handle_workflow_failure(
                prompt_failure,
                project_dir,
                update_issue_labels,
                post_issue_comments,
                issue_number=issue_number,
            )
            return 1

        # Step 7: Validate output files
        logger.log(
            OUTPUT, "%s step 7/7: Validating output files...", PLAN_CREATION_LABEL
        )
        if not validate_output_files(project_dir):
            logger.error("Output files validation failed")
            failure = WorkflowFailure(
                category=FAILURE_LABELS["general"],
                stage="Output validation",
                message="Required output files not found",
                elapsed_time=time.time() - start_time,
            )
            _handle_workflow_failure(
                failure,
                project_dir,
                update_issue_labels,
                post_issue_comments,
                issue_number=issue_number,
            )
            return 1

        # Commit changes
        logger.info("Committing generated plan...")
        commit_message = f"{PLAN_CREATION_LABEL}: add plan for issue #{issue_number}"
        format_best_effort(project_dir, "plan commit")
        with log_phase("plan_commit") as phase:
            commit_result = commit_all_changes(commit_message, project_dir)
            if not commit_result["success"]:
                phase.fail()
        if not commit_result["success"]:
            commit_error = commit_result.get("error") or "unknown error"
            logger.error(f"Commit failed: {commit_error}")
            failure = WorkflowFailure(
                category=FAILURE_LABELS["general"],
                stage="Commit & push",
                message=f"Commit failed: {commit_error}",
                elapsed_time=time.time() - start_time,
            )
            _handle_workflow_failure(
                failure,
                project_dir,
                update_issue_labels,
                post_issue_comments,
                issue_number=issue_number,
            )
            return 1
        logger.info(f"Committed with hash: {commit_result['commit_hash']}")

        # Push changes
        logger.info("Pushing changes to remote...")
        with log_phase("plan_push") as phase:
            push_result = git_push(project_dir)
            if not push_result["success"]:
                phase.fail()
        if not push_result["success"]:
            push_error = push_result.get("error") or "unknown error"
            logger.error(f"Push failed: {push_error}")
            failure = WorkflowFailure(
                category=FAILURE_LABELS["general"],
                stage="Commit & push",
                message=f"Push failed: {push_error}",
                elapsed_time=time.time() - start_time,
            )
            _handle_workflow_failure(
                failure,
                project_dir,
                update_issue_labels,
                post_issue_comments,
                issue_number=issue_number,
            )
            return 1
        logger.info("Successfully pushed changes to remote")

        # Update GitHub issue label if requested
        if update_issue_labels:
            rc = update_success_label(project_dir, issue_number)
            if rc:
                return rc

        logger.log(
            OUTPUT,
            "Create plan workflow completed successfully in %s!",
            format_elapsed_time(time.time() - start_time),
        )
        return 0

    return run_guarded(
        body,
        project_dir=project_dir,
        from_label_id="planning",
        general_category=FAILURE_LABELS["general"],
        workflow_title="Planning",
        update_issue_labels=update_issue_labels,
        post_issue_comments=post_issue_comments,
        issue_number=issue_number,
    )
