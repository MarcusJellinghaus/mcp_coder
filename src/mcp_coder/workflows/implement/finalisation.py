"""Finalisation stage for the implement workflow.

Verifies and completes any remaining tasks after the main task loop, then
commits and pushes the resulting changes.
"""

import logging
from pathlib import Path

from mcp_coder.constants import PROMPTS_FILE_PATH
from mcp_coder.llm.env import prepare_llm_environment
from mcp_coder.llm.interface import prompt_llm
from mcp_coder.llm.storage.session_storage import store_session
from mcp_coder.mcp_workspace_git import commit_all_changes, get_full_status
from mcp_coder.prompt_manager import get_prompt
from mcp_coder.utils.git_utils import get_branch_name_for_logging
from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.utils.prompt_slots import fill_prompt, resolve_prompt_slots
from mcp_coder.utils.toolkit_runner import bash_grants_of, llm_permissions
from mcp_coder.workflow_steps.commit import format_best_effort, push_changes
from mcp_coder.workflow_utils.commit_operations import (
    generate_commit_message_with_llm,
    strip_claude_footers,
)
from mcp_coder.workflow_utils.phase_log import log_phase
from mcp_coder.workflow_utils.task_tracker import (
    TaskTrackerFileNotFoundError,
    has_incomplete_work,
)

from .blocked import read_and_clear_blocked
from .constants import (
    COMMIT_MESSAGE_FILE,
    LLM_FINALISATION_TIMEOUT_SECONDS,
    PR_INFO_DIR,
    implement_label,
)

logger = logging.getLogger(__name__)


@log_phase("finalisation")
def run_finalisation(
    project_dir: Path,
    provider: str,
    mcp_config: str | None = None,
    settings_file: str | None = None,
) -> bool:
    """Run implementation finalisation to verify and complete remaining tasks.

    Args:
        project_dir: Path to the project directory
        provider: LLM provider (e.g., 'claude')
        mcp_config: Optional path to MCP configuration file
        settings_file: Optional path to .claude/settings.local.json; forwarded to prompt_llm.

    Returns:
        bool: True if finalisation succeeded or was skipped (no tasks), False on error
    """
    logger.info("Running implementation finalisation...")

    # 1. Check if there are incomplete tasks
    try:
        pr_info_path = str(project_dir / PR_INFO_DIR)
        if not has_incomplete_work(pr_info_path):
            logger.info("No incomplete tasks - skipping finalisation")
            return True
    except TaskTrackerFileNotFoundError:
        logger.error("Task tracker not found - cannot run finalisation")
        return False

    logger.log(OUTPUT, "%s: finalisation", implement_label())

    # 2. Prepare environment and call LLM with finalisation prompt
    env_vars = prepare_llm_environment(project_dir)
    branch_name = get_branch_name_for_logging(project_dir)

    # Least privilege: finalisation's work is checked against implement_final
    bash_grants = bash_grants_of(
        llm_permissions(project_dir, provider, "implement_final")
    )
    template = get_prompt(str(PROMPTS_FILE_PATH), "Finalisation Prompt")
    finalisation_prompt = fill_prompt(
        template,
        {
            "pr_info_dir": PR_INFO_DIR,
            # COMMIT_MESSAGE_FILE already carries the pr_info/ prefix.
            "commit_message_path": COMMIT_MESSAGE_FILE,
        },
        resolve_prompt_slots(template, project_dir, provider, bash_grants),
    )

    try:
        llm_response = prompt_llm(
            finalisation_prompt,
            provider=provider,
            # Inactivity budget (was wall-clock), kept below the CI step cap.
            timeout=LLM_FINALISATION_TIMEOUT_SECONDS,
            env_vars=env_vars,
            project_dir=str(project_dir),
            mcp_config=mcp_config,
            settings_file=settings_file,
            branch_name=branch_name,
            bash_grants=bash_grants,
            step_name="finalisation",
        )
    finally:
        # Never let a marker reach a commit: commit_all_changes stages everything.
        # Must run after the LLM turn (to catch a marker the agent just wrote),
        # before the changes check below, and on the early exits too. Return value
        # unused - run_finalisation has no blocked outcome.
        read_and_clear_blocked(project_dir)

    response = llm_response["text"]
    try:
        store_session(
            llm_response,
            finalisation_prompt,
            store_path=str(project_dir / ".mcp-coder" / "implement_sessions"),
            step_name="finalisation",
            branch_name=branch_name,
        )
    except Exception as e:
        logger.warning("Failed to store finalisation session: %s", e)

    # 3. Check for empty/failed response
    if not response or not response.strip():
        logger.error("Finalisation LLM returned empty response")
        return False

    logger.debug("Finalisation LLM response received")

    # 4. Format before the changes check, so a tree only the formatter
    # changed is committed too
    format_best_effort(project_dir, "finalisation commit")

    # 5. Check if there are changes to commit
    status = get_full_status(project_dir)
    if not status["staged"] and not status["modified"] and not status["untracked"]:
        logger.info("No changes after finalisation - nothing to commit")
        return True

    # 6. Get commit message (3-level fallback: file → LLM → default)
    commit_message = None
    commit_msg_path = project_dir / COMMIT_MESSAGE_FILE

    # Level 1: Read from file
    if commit_msg_path.exists():
        commit_message = strip_claude_footers(
            commit_msg_path.read_text(encoding="utf-8").strip()
        )
        # Always delete file after reading (even if empty)
        commit_msg_path.unlink()
        if commit_message:
            logger.debug("Read and deleted commit message file")
        else:
            logger.debug("Commit message file was empty, deleted")

    # Level 2: Generate with LLM
    if not commit_message:
        logger.info("Generating commit message with LLM...")
        success, llm_message, error = generate_commit_message_with_llm(
            project_dir,
            provider=provider,
            mcp_config=mcp_config,
            settings_file=settings_file,
        )
        if success and llm_message:
            commit_message = llm_message
            logger.debug("Commit message generated by LLM")
        else:
            logger.warning(f"LLM commit message generation failed: {error}")

    # Level 3: Use default
    if not commit_message:
        commit_message = "Finalisation: complete remaining tasks"
        logger.warning("Using default commit message")

    # 7. Stage all changes and commit
    logger.info("Committing finalisation changes...")
    commit_result = commit_all_changes(commit_message, project_dir)
    if not commit_result["success"]:
        logger.error(f"Failed to commit finalisation changes: {commit_result['error']}")
        return False

    # 8. Push changes
    logger.info("Pushing finalisation changes...")
    if not push_changes(project_dir):
        logger.warning("Failed to push finalisation changes")
        return False

    return True
