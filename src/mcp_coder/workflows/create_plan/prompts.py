"""LLM prompt chain of the create_plan workflow and classification of its failures."""

import logging
import sys
from pathlib import Path

from mcp_coder.constants import PROMPTS_FILE_PATH
from mcp_coder.llm.env import prepare_llm_environment
from mcp_coder.llm.interface import prompt_llm
from mcp_coder.llm.providers.claude.claude_code_cli import McpServersUnavailableError
from mcp_coder.llm.storage.session_storage import store_session
from mcp_coder.mcp_workspace_github import IssueData
from mcp_coder.prompt_manager import get_prompt
from mcp_coder.utils.git_utils import get_branch_name_for_logging
from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.utils.prompt_slots import fill_prompt, resolve_prompt_slots
from mcp_coder.workflow_utils.failure_handling import (
    WorkflowFailure,
    format_mcp_unavailable_message,
    llm_failure_reason,
)

from .constants import FAILURE_LABELS, PLAN_CREATION_LABEL

logger = logging.getLogger(__name__)

# Inactivity budget (was wall-clock), kept below the CI step cap. This is the max
# seconds with no stdout line from `claude`, NOT total runtime; lowered 900 -> 600 for
# uniformity with the other create-plan prompts now that the blocking path drains the
# streaming core with an inactivity watchdog.
PROMPT_3_TIMEOUT = 600  # 10 minutes of silence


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
