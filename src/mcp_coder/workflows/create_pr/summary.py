"""LLM-generated PR title and body for the create-pr workflow.

Must not import ``create_pr.core``.
"""

import logging
from pathlib import Path

from mcp_coder.constants import PROMPTS_FILE_PATH
from mcp_coder.llm.env import prepare_llm_environment
from mcp_coder.llm.interface import prompt_llm
from mcp_coder.mcp_workspace_git import get_current_branch_name
from mcp_coder.mcp_workspace_github import detect_base_branch
from mcp_coder.prompt_manager import get_prompt
from mcp_coder.utils.git_utils import get_branch_name_for_logging
from mcp_coder.workflow_steps.pr_description import get_pr_diff
from mcp_coder.workflow_utils.phase_log import log_phase
from mcp_coder.workflows.create_pr.helpers import parse_pr_summary

logger = logging.getLogger(__name__)


@log_phase("pr_summary")
def generate_pr_summary(
    project_dir: Path,
    provider: str,
    mcp_config: str | None = None,
    settings_file: str | None = None,
) -> tuple[str, str]:
    """Generate PR title and body using LLM and git diff.

    Args:
        project_dir: Path to project directory
        provider: LLM provider (e.g., 'claude')
        mcp_config: Optional path to MCP configuration file
        settings_file: Optional path to .claude/settings.local.json; forwarded to prompt_llm.

    Returns:
        Tuple of (title, body) strings

    Raises:
        ValueError: If LLM returns an empty response.
        FileNotFoundError: If the prompt template file cannot be found.
    """
    logger.info("Generating PR summary...")

    # Get base branch for diff
    current_branch = get_current_branch_name(project_dir)
    base_branch = detect_base_branch(project_dir, current_branch=current_branch)
    if base_branch is None:
        logger.error("Could not detect base branch for PR summary generation")
        return "Pull Request", "Could not generate summary - base branch unknown"

    # Get branch diff
    logger.info("Getting branch diff...")
    diff_content = get_pr_diff(project_dir, base_branch)

    if not diff_content or not diff_content.strip():
        logger.warning("No diff content found, using fallback PR summary")
        return "Pull Request", "Pull Request"

    # Load prompt template
    logger.info("Loading PR summary prompt template...")
    try:
        prompt_template = get_prompt(str(PROMPTS_FILE_PATH), "PR Summary Generation")
    except (FileNotFoundError, ValueError) as e:
        logger.error(
            f"Critical error: Cannot load prompt 'PR Summary Generation' from {PROMPTS_FILE_PATH}: {e}"
        )
        raise
    except Exception as e:  # pylint: disable=broad-exception-caught  # TODO: narrow exception type
        logger.error(f"Unexpected error loading prompt 'PR Summary Generation': {e}")
        raise

    # Generate summary
    full_prompt = prompt_template.replace("[git_diff_content]", diff_content)

    logger.info(f"Calling LLM for PR summary using provider={provider}...")
    try:
        branch_name = get_branch_name_for_logging(project_dir)
        env_vars = prepare_llm_environment(project_dir)
        llm_response = prompt_llm(
            full_prompt,
            provider=provider,
            # Inactivity budget (was wall-clock), kept below the CI step cap.
            timeout=300,
            env_vars=env_vars,
            project_dir=str(project_dir),
            mcp_config=mcp_config,
            settings_file=settings_file,
            branch_name=branch_name,
            step_name="pr_summary",
        )["text"]

        if not llm_response or not llm_response.strip():
            logger.error(
                "LLM returned empty response - cannot generate meaningful PR summary"
            )
            logger.error("This indicates a configuration issue with the LLM provider.")
            raise ValueError("LLM returned empty response")

        title, body = parse_pr_summary(llm_response)
        logger.info("PR summary generated successfully")
        return title, body

    except Exception as e:  # pylint: disable=broad-exception-caught  # TODO: narrow exception type
        logger.error(f"Critical error: LLM API failed: {e}")
        logger.error("Cannot generate PR summary without working LLM connection.")
        logger.error("Please fix LLM configuration before creating PR.")
        raise
