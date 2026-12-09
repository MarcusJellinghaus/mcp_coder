"""Core orchestration for the create_plan workflow.

Contains the main workflow orchestrator, LLM prompt execution,
and helper functions.
"""

import logging
import sys
import time
from dataclasses import replace
from pathlib import Path

from mcp_coder.constants import DEFAULT_IGNORED_BUILD_ARTIFACTS, PROMPTS_FILE_PATH
from mcp_coder.llm.env import prepare_llm_environment
from mcp_coder.llm.interface import prompt_llm
from mcp_coder.llm.providers.claude.claude_code_cli import McpServersUnavailableError
from mcp_coder.llm.storage.session_storage import store_session
from mcp_coder.mcp_workspace_git import (
    commit_all_changes,
    git_push,
    is_working_directory_clean,
)
from mcp_coder.mcp_workspace_github import IssueData
from mcp_coder.prompt_manager import get_prompt
from mcp_coder.utils.git_utils import get_branch_name_for_logging
from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.utils.prompt_slots import fill_prompt, resolve_prompt_slots
from mcp_coder.workflow_steps.commit import check_formatter_config, format_best_effort
from mcp_coder.workflow_utils.failure_handling import (
    WorkflowFailure,
    build_failure_comment,
    format_elapsed_time,
    format_mcp_unavailable_message,
    get_diff_stat,
    handle_workflow_failure,
    llm_failure_reason,
    run_guarded,
)
from mcp_coder.workflow_utils.phase_log import log_phase

from .prerequisites import (
    BaseBranchMissingError,
    check_pr_info_not_exists,
    check_prerequisites,
    create_pr_info_structure,
    manage_branch,
    update_success_label,
    validate_output_files,
)

# Setup logger
logger = logging.getLogger(__name__)

# create-plan failure taxonomy: reason string -> label ID in labels.json.
# Includes the non-LLM ``prereq`` reason alongside the shared LLM reasons
# (``timeout`` / ``mcp_unavailable``) produced by ``llm_failure_reason``.
# Other reasons (e.g. ``auth``) fall back to ``planning_failed``.
FAILURE_LABELS: dict[str, str] = {
    "general": "planning_failed",
    "timeout": "planning_llm_timeout",
    "mcp_unavailable": "planning_mcp",
    "prereq": "planning_prereq_failed",
}

# Names the plan commit and opens each step's console section.
PLAN_CREATION_LABEL = "Plan creation"

# Inactivity budget (was wall-clock), kept below the CI step cap. This is the max
# seconds with no stdout line from `claude`, NOT total runtime; lowered 900 -> 600 for
# uniformity with the other create-plan prompts now that the blocking path drains the
# streaming core with an inactivity watchdog.
PROMPT_3_TIMEOUT = 600  # 10 minutes of silence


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


def _load_prompt_or_exit(header: str) -> str:
    """Load prompt template or exit with clear error message.

    Returns:
        The loaded prompt template string.
    """
    try:
        return get_prompt(str(PROMPTS_FILE_PATH), header)
    except (FileNotFoundError, ValueError) as e:
        logger.error(f"Critical error: Cannot load prompt '{header}': {e}")
        logger.error(f"Expected prompt file: {PROMPTS_FILE_PATH}")
        sys.exit(1)
    except Exception as e:  # pylint: disable=broad-exception-caught  # TODO: narrow exception type
        logger.error(f"Unexpected error loading prompt '{header}': {e}")
        sys.exit(1)


def format_initial_prompt(prompt_template: str, issue_data: IssueData) -> str:
    """Format initial analysis prompt with issue content.

    Args:
        prompt_template: The prompt template string
        issue_data: IssueData object with issue details

    Returns:
        Combined prompt text with issue data appended
    """
    # Create issue section
    issue_section = (
        "---\n"
        "## Issue to Implement:\n"
        f"**Title:** {issue_data['title']}\n"
        f"**Number:** #{issue_data['number']}\n"
        "**Description:**\n"
        f"{issue_data['body']}"
    )

    # Append to prompt template
    return prompt_template + "\n\n" + issue_section


def _prompt_failure(prompt_number: int, exc: Exception) -> WorkflowFailure:
    """Classify a prompt-execution exception into a shared WorkflowFailure.

    Routes via the shared :func:`llm_failure_reason` classifier: an
    :class:`LLMTimeoutError` -> ``planning_llm_timeout``, an
    :class:`McpServersUnavailableError` -> ``planning_mcp`` (with a
    server-naming message), and any other exception -> ``planning_failed``.
    Other reasons (e.g. ``auth``) keep their reason in the stage and fall back
    to ``planning_failed``.

    Args:
        prompt_number: 1-based prompt index for the stage label.
        exc: The exception raised while executing the prompt.

    Returns:
        A shared :class:`WorkflowFailure` with the resolved label category.
    """
    reason = llm_failure_reason(exc) or "general"
    message = (
        format_mcp_unavailable_message(exc)
        if isinstance(exc, McpServersUnavailableError)
        else str(exc)
    )
    return WorkflowFailure(
        category=FAILURE_LABELS.get(reason, FAILURE_LABELS["general"]),
        stage=f"Prompt {prompt_number} ({reason})",
        message=message,
    )


def run_planning_prompts(
    project_dir: Path,
    issue_data: IssueData,
    provider: str,
    mcp_config: str | None = None,
    settings_file: str | None = None,
) -> tuple[bool, WorkflowFailure | None]:
    """Execute three planning prompts with session continuation.

    Args:
        project_dir: Path to the project directory
        issue_data: IssueData object with issue details
        provider: LLM provider name (e.g., "claude" or "langchain")
        mcp_config: Optional path to MCP configuration file
        settings_file: Optional path to .claude/settings.local.json; forwarded to prompt_llm.

    Returns:
        Tuple of (success, failure). On success: (True, None).
        On failure: (False, WorkflowFailure with the resolved label category
        and stage info).
    """
    logger.info("Starting planning prompt execution...")

    # Prepare environment variables for LLM subprocess
    env_vars = prepare_llm_environment(project_dir)
    logger.debug(f"Environment variables prepared: {list(env_vars.keys())}")

    # Get branch name for logging (with issue_id fallback)
    branch_name = get_branch_name_for_logging(project_dir, issue_data["number"])

    # Prepare session storage path (relative to project directory)
    session_storage_path = str(project_dir / ".mcp-coder" / "create_plan_sessions")
    logger.info(f"Conversation logs will be stored in: {session_storage_path}")

    # Load all three prompts
    logger.info("Loading prompt templates...")
    prompt_1 = _load_prompt_or_exit("Initial Analysis")
    logger.debug(f"Prompt 1 loaded: {len(prompt_1)} chars")

    prompt_2 = _load_prompt_or_exit("Simplification Review")
    logger.debug(f"Prompt 2 loaded: {len(prompt_2)} chars")

    prompt_3 = _load_prompt_or_exit("Implementation Plan Creation")
    # create_plan's prompt_llm calls pass no Bash grants
    prompt_3 = fill_prompt(
        prompt_3, {}, resolve_prompt_slots(prompt_3, project_dir, provider, None)
    )
    logger.debug(f"Prompt 3 loaded: {len(prompt_3)} chars")

    # Format initial prompt with issue data
    formatted_prompt_1 = format_initial_prompt(prompt_1, issue_data)
    logger.debug(
        f"Formatted prompt 1: {len(formatted_prompt_1)} chars (includes issue data)"
    )

    logger.debug(f"LLM provider: {provider}")

    # Execute first prompt
    logger.log(
        OUTPUT,
        "%s step 4/7: Running initial analysis for issue #%s '%s'...",
        PLAN_CREATION_LABEL,
        issue_data["number"],
        issue_data["title"],
    )
    logger.debug(f"Sending {len(formatted_prompt_1)} chars to LLM with timeout=600s")
    try:
        response_1 = prompt_llm(
            formatted_prompt_1,
            provider=provider,
            session_id=None,
            # Inactivity budget (was wall-clock), kept below the CI step cap.
            timeout=600,
            env_vars=env_vars,
            project_dir=str(project_dir),
            mcp_config=mcp_config,
            settings_file=settings_file,
            branch_name=branch_name,
            step_name="plan_analysis",
        )

        if not response_1 or not response_1.get("text"):
            logger.error("Prompt 1 returned empty response")
            return (
                False,
                WorkflowFailure(
                    category=FAILURE_LABELS["general"],
                    stage="Prompt 1 (empty response)",
                    message="Prompt returned empty response",
                ),
            )

        # A missing id is not a prompt 1 failure: prompt 1 answered, and its
        # conversation is still worth storing below. Only prompts 2 and 3,
        # which resume it, cannot proceed - see the check before prompt 2.
        session_id = response_1.get("session_id")

        logger.info(f"Prompt 1 completed (session: {session_id})")

        # Store conversation for logging/debugging
        try:
            stored_path = store_session(
                response_1, "Initial Analysis", store_path=session_storage_path
            )
            logger.info(f"Prompt 1 conversation logged to file: {stored_path}")
            logger.debug(f"  Response length: {len(response_1['text'])} chars")
        except Exception as storage_error:  # pylint: disable=broad-exception-caught  # TODO: narrow exception type
            logger.warning(f"Failed to store prompt 1 conversation: {storage_error}")

    except Exception as e:  # pylint: disable=broad-exception-caught  # TODO: narrow exception type
        logger.error(f"Error executing prompt 1: {e}")
        return (False, _prompt_failure(1, e))

    # Prompt 2 reviews prompt 1's answer, so it must resume that conversation.
    # A provider reports no session id when the turn was not recorded (langchain
    # drops an id nothing was stored under); resuming with None would quietly
    # review a blank conversation instead of prompt 1's output.
    if not session_id:
        logger.error(
            "Prompt 1 produced no resumable session; the turn was not recorded "
            "by provider '%s', so prompts 2 and 3 cannot continue it",
            provider,
        )
        return (
            False,
            WorkflowFailure(
                category=FAILURE_LABELS["general"],
                stage="Prompt 2 (no session to resume)",
                message=(
                    "Prompt 1 returned no resumable session_id: the turn was "
                    "not recorded, so the Simplification Review cannot "
                    "continue that conversation"
                ),
            ),
        )

    # Execute second prompt with session continuation
    logger.log(
        OUTPUT, "%s step 5/7: Running simplification review...", PLAN_CREATION_LABEL
    )
    logger.debug(
        f"Sending {len(prompt_2)} chars to LLM with session_id={session_id[:16]}... timeout=600s"
    )
    try:
        response_2 = prompt_llm(
            prompt_2,
            provider=provider,
            session_id=session_id,
            # Inactivity budget (was wall-clock), kept below the CI step cap.
            timeout=600,
            env_vars=env_vars,
            project_dir=str(project_dir),
            mcp_config=mcp_config,
            settings_file=settings_file,
            branch_name=branch_name,
            step_name="plan_simplify",
        )

        if not response_2 or not response_2.get("text"):
            logger.error("Prompt 2 returned empty response")
            return (
                False,
                WorkflowFailure(
                    category=FAILURE_LABELS["general"],
                    stage="Prompt 2 (empty response)",
                    message="Prompt returned empty response",
                ),
            )

        logger.info("Prompt 2 completed")

        # Store conversation for logging/debugging
        try:
            stored_path = store_session(
                response_2, "Simplification Review", store_path=session_storage_path
            )
            logger.info(f"Prompt 2 conversation logged to file: {stored_path}")
            logger.debug(f"  Response length: {len(response_2['text'])} chars")
        except Exception as storage_error:  # pylint: disable=broad-exception-caught  # TODO: narrow exception type
            logger.warning(f"Failed to store prompt 2 conversation: {storage_error}")

    except Exception as e:  # pylint: disable=broad-exception-caught  # TODO: narrow exception type
        logger.error(f"Error executing prompt 2: {e}")
        return (False, _prompt_failure(2, e))

    # Execute third prompt with session continuation
    logger.log(
        OUTPUT, "%s step 6/7: Generating implementation plan...", PLAN_CREATION_LABEL
    )
    logger.debug(
        f"Sending {len(prompt_3)} chars to LLM with session_id={session_id[:16]}... timeout={PROMPT_3_TIMEOUT}s"
    )
    try:
        response_3 = prompt_llm(
            prompt_3,
            provider=provider,
            session_id=session_id,
            timeout=PROMPT_3_TIMEOUT,
            env_vars=env_vars,
            project_dir=str(project_dir),
            mcp_config=mcp_config,
            settings_file=settings_file,
            branch_name=branch_name,
            step_name="plan_create",
        )

        if not response_3 or not response_3.get("text"):
            logger.error("Prompt 3 returned empty response")
            return (
                False,
                WorkflowFailure(
                    category=FAILURE_LABELS["general"],
                    stage="Prompt 3 (empty response)",
                    message="Prompt returned empty response",
                ),
            )

        logger.info("Prompt 3 completed")

        # Store conversation for logging/debugging
        try:
            stored_path = store_session(
                response_3,
                "Implementation Plan Creation",
                store_path=session_storage_path,
            )
            logger.info(f"Prompt 3 conversation logged to file: {stored_path}")
            logger.debug(f"  Response length: {len(response_3['text'])} chars")
        except Exception as storage_error:  # pylint: disable=broad-exception-caught  # TODO: narrow exception type
            logger.warning(f"Failed to store prompt 3 conversation: {storage_error}")

    except Exception as e:  # pylint: disable=broad-exception-caught  # TODO: narrow exception type
        logger.error(f"Error executing prompt 3: {e}")
        return (False, _prompt_failure(3, e))

    logger.info("All planning prompts executed successfully")
    logger.info(f"Full conversation session ID: {session_id}")
    logger.info(f"Conversation logs stored in: {session_storage_path}/")
    return (True, None)


def run_create_plan_workflow(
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

    def body() -> int:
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
