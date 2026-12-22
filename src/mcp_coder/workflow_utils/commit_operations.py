"""Commit operations for the MCP Coder utilities.

This module provides functions for generating commit messages using LLM services.
"""

import logging
import re
from pathlib import Path

from mcp_coder.mcp_workspace_git import get_git_diff_for_commit, stage_all_changes

from ..constants import PROMPTS_FILE_PATH
from ..llm.env import prepare_llm_environment
from ..llm.interface import prompt_llm
from ..llm.providers.claude.errors import ClaudeAPIError
from ..prompt_manager import get_prompt
from ..utils.git_utils import get_branch_name_for_logging

# Constants
# Inactivity/silence budget (max seconds with no stdout line from `claude`), NOT wall-clock.
# Commit-message generation needs no MCP tools, but when the caller supplies session params
# (mcp_config/settings_file) it runs scoped/hermetic exactly like the workflow's
# main sessions. 120s is safe: an LLM emits a token quickly. Kept below the external CI step cap.
LLM_COMMIT_TIMEOUT_SECONDS = 120  # 2 minutes of silence for commit message generation

logger = logging.getLogger(__name__)


_CLAUDE_LINE = re.compile(
    r"^(?:🤖"
    r"|co-authored-by:\s*claude[^<]*<noreply@anthropic\.com>$"
    r"|claude-session:(?:\s|$)"
    r"|https://claude\.ai/code/session_\S*$)",
    re.IGNORECASE,
)
_TRAILER_LIKE = re.compile(r"^[^\s:]+:(?:\s|$)")


def _is_region_line(stripped: str) -> bool:
    """Return True if a stripped line may belong to the trailing region."""
    return (
        not stripped
        or _CLAUDE_LINE.match(stripped) is not None
        or _TRAILER_LIKE.match(stripped) is not None
    )


def strip_claude_footers(message: str) -> str:
    """Remove Claude footer and trailer lines from a commit message or PR body.

    Claude lines (matched case-insensitively, after stripping whitespace):

    - any line starting with 🤖;
    - ``Co-Authored-By: Claude[ <model>] <noreply@anthropic.com>``;
    - ``Claude-Session:`` with or without a value;
    - a bare ``https://claude.ai/code/session_...`` URL.

    Only the trailing region is cleaned: the longest run of lines at the end of
    the message made of blank lines, Claude lines and trailer-like lines
    (``Key: value`` with a key without spaces). Claude lines inside that region
    are dropped and runs of blank lines are collapsed to one. Lines above the
    region and non-Claude lines inside it are kept as written. CRLF line
    endings are normalised to LF and trailing blank lines are removed.

    Args:
        message: The commit message or PR body to clean

    Returns:
        The cleaned message, or "" if it held only trailers and blank lines
    """
    if not message:
        return ""

    lines = message.replace("\r\n", "\n").split("\n")

    start = len(lines)
    while start and _is_region_line(lines[start - 1].strip()):
        start -= 1

    out = lines[:start]
    for line in lines[start:]:
        stripped = line.strip()
        if _CLAUDE_LINE.match(stripped):
            continue
        if not stripped:
            if out and not out[-1].strip():
                continue
            out.append("")
        else:
            out.append(line)

    while out and not out[-1].strip():
        out.pop()

    return "\n".join(out)


def _stage_changes(project_dir: Path) -> str | None:
    """Stage all changes in the repository.

    Returns:
        The error message, or None when staging succeeded
    """
    logger.debug("Staging all changes in repository")
    try:
        if not stage_all_changes(project_dir):
            error_msg = f"Failed to stage changes in repository at {project_dir}. Check if you have write permissions and the repository is in a valid state."
            logger.error(error_msg)
            return error_msg
    except Exception as e:  # pylint: disable=broad-exception-caught  # TODO: narrow exception type
        error_msg = f"Error staging changes: {str(e)}. Ensure the git repository is accessible and not corrupted."
        logger.error("Git staging operation failed: %s", e, exc_info=True)
        return error_msg
    return None


def _read_staged_diff(project_dir: Path) -> tuple[str | None, str | None]:
    """Read the diff of the staged changes.

    Returns:
        Tuple of (diff, None), or (None, error_message) when it is missing or empty
    """
    logger.debug("Retrieving git diff for staged changes")
    try:
        git_diff = get_git_diff_for_commit(project_dir)
        if git_diff is None:
            error_msg = f"Failed to retrieve git diff from repository at {project_dir}. The repository may be in an invalid state."
            logger.error(error_msg)
            return None, error_msg

        if not git_diff.strip():
            error_msg = "No changes to commit. Ensure you have modified, added, or deleted files before running commit."
            logger.warning(error_msg)
            return None, error_msg

        logger.debug("Git diff retrieved successfully, %d characters", len(git_diff))
        return git_diff, None
    except Exception as e:  # pylint: disable=broad-exception-caught  # TODO: narrow exception type
        error_msg = f"Error retrieving git diff: {str(e)}. Check if git is properly installed and the repository is accessible."
        logger.error("Git diff operation failed: %s", e, exc_info=True)
        return None, error_msg


def _load_commit_prompt() -> tuple[str | None, str | None]:
    """Load the commit message prompt template.

    Returns:
        Tuple of (prompt, None), or (None, error_message) when loading failed
    """
    logger.debug("Loading commit message generation prompt")
    try:
        base_prompt = get_prompt(
            str(PROMPTS_FILE_PATH), "Git Commit Message Generation"
        )
        logger.debug(
            "Commit prompt loaded successfully, %d characters", len(base_prompt)
        )
        return base_prompt, None
    except FileNotFoundError as e:
        error_msg = f"Commit prompt template not found: {str(e)}. The prompts.md file may be missing or corrupted."
        logger.error("Prompt file not found: %s", e, exc_info=True)
        return None, error_msg
    except Exception as e:  # pylint: disable=broad-exception-caught  # TODO: narrow exception type
        error_msg = f"Failed to load commit prompt template: {str(e)}. Check if the prompts.md file is readable and properly formatted."
        logger.error("Prompt loading failed: %s", e, exc_info=True)
        return None, error_msg


def _request_commit_message(
    project_dir: Path,
    base_prompt: str,
    git_diff: str,
    *,
    provider: str,
    env_vars: dict[str, str],
    mcp_config: str | None,
    settings_file: str | None,
) -> tuple[str | None, str | None]:
    """Send the prompt and the diff to the LLM.

    Returns:
        Tuple of (response_text, None), or (None, error_message) when the call
        failed or the response was empty
    """
    logger.debug("Preparing LLM request with git diff")
    try:
        # Combine prompt with git diff
        full_prompt = f"{base_prompt}\n\n=== GIT DIFF ===\n{git_diff}"

        # Validate prompt size (avoid extremely large prompts)
        if len(full_prompt) > 100000:  # 100KB limit
            logger.warning(
                "Git diff is very large (%d chars), may cause LLM issues", len(git_diff)
            )

        logger.debug("Sending request to LLM (prompt size: %d chars)", len(full_prompt))
        logger.debug("Calling LLM for auto generated commit message...")
        branch_name = get_branch_name_for_logging(project_dir)
        response = prompt_llm(
            full_prompt,
            provider=provider,
            timeout=LLM_COMMIT_TIMEOUT_SECONDS,
            env_vars=env_vars,
            project_dir=str(project_dir),
            mcp_config=mcp_config,
            settings_file=settings_file,
            branch_name=branch_name,
            step_name="commit_message",
        )["text"]

        if not response or not response.strip():
            error_msg = "LLM returned empty or null response. The AI service may be unavailable or overloaded. Try again in a moment."
            logger.error(error_msg)
            return None, error_msg

        logger.debug("LLM response received successfully, %d characters", len(response))
        return response, None

    except ClaudeAPIError as e:
        # Clean error message from ClaudeAPIError - no stack trace needed
        error_msg = str(e)
        logger.error("Claude API error: %s", error_msg)
        return None, error_msg
    except Exception as e:  # pylint: disable=broad-exception-caught  # TODO: narrow exception type
        error_msg = f"LLM communication failed: {str(e)}. Check your internet connection and API credentials. If the error persists, the AI service may be temporarily unavailable."
        logger.error("LLM request failed: %s", e, exc_info=True)
        return None, error_msg


def _validate_commit_message(response: str) -> tuple[str | None, str | None]:
    """Parse the LLM response into a commit message and validate it.

    Returns:
        Tuple of (commit_message, None), or (None, error_message) when the
        message is empty or invalid
    """
    logger.debug("Parsing LLM response into commit message")
    try:
        commit_message, _ = parse_llm_commit_response(response)

        # Strip Claude Code footers from commit message
        commit_message = strip_claude_footers(commit_message)

        if not commit_message or not commit_message.strip():
            error_msg = "LLM generated an empty commit message. The AI may not have understood the changes. Try modifying your changes or running the command again."
            logger.error(error_msg)
            return None, error_msg

        # Basic validation of commit message format
        lines = commit_message.split("\n")  # Don't strip the whole message first
        first_line = lines[0].strip() if lines else ""

        if len(first_line) > 100:
            logger.warning(
                "Generated commit summary is very long (%d chars): %s",
                len(first_line),
                first_line[:50] + "...",
            )

        if not first_line:
            error_msg = "LLM generated a commit message with empty first line. This is invalid for git commits."
            logger.error(error_msg)
            return None, error_msg

        logger.debug("Successfully generated commit message: %s", first_line)
        return commit_message, None

    except Exception as e:  # pylint: disable=broad-exception-caught  # TODO: narrow exception type
        error_msg = f"Error parsing LLM response: {str(e)}. The AI response may be in an unexpected format."
        logger.error("Response parsing failed: %s", e, exc_info=True)
        return None, error_msg


def generate_commit_message_with_llm(
    project_dir: Path,
    provider: str = "claude",
    mcp_config: str | None = None,
    settings_file: str | None = None,
) -> tuple[bool, str, str | None]:
    """Generate commit message using LLM. Returns (success, message, error).

    Args:
        project_dir: Path to the project directory
        provider: LLM provider (e.g., 'claude')
        mcp_config: Optional path to an MCP configuration file; forwarded to
            prompt_llm so the call runs scoped (--mcp-config/--strict-mcp-config)
        settings_file: Optional path to a Claude settings file; forwarded to prompt_llm

    Returns:
        Tuple of (success, commit_message, error_message)
    """
    logger.debug("Generating commit message with LLM for %s", project_dir)

    # Prepare environment variables for LLM
    env_vars = prepare_llm_environment(project_dir)

    error = _stage_changes(project_dir)
    if error is not None:
        return False, "", error

    git_diff, error = _read_staged_diff(project_dir)
    if git_diff is None:
        return False, "", error

    base_prompt, error = _load_commit_prompt()
    if base_prompt is None:
        return False, "", error

    response, error = _request_commit_message(
        project_dir,
        base_prompt,
        git_diff,
        provider=provider,
        env_vars=env_vars,
        mcp_config=mcp_config,
        settings_file=settings_file,
    )
    if response is None:
        return False, "", error

    commit_message, error = _validate_commit_message(response)
    if commit_message is None:
        return False, "", error
    return True, commit_message, None


def parse_llm_commit_response(response: str | None) -> tuple[str, str | None]:
    """Parse LLM response into commit summary and body.

    Args:
        response: Raw LLM response text, or None

    Returns:
        Tuple of (commit_message, body) where commit_message is the full formatted
        message (summary + body) and body is the body text alone, or None if no body.
    """
    if not response or not response.strip():
        return "", None

    # Split response into lines and strip surrounding whitespace from the entire response
    lines = response.strip().split("\n")

    # Find the first non-empty line as the summary
    summary_line = ""
    body_start_index = -1

    for i, line in enumerate(lines):
        stripped_line = line.strip()
        if stripped_line:
            summary_line = stripped_line
            body_start_index = i + 1
            break

    if not summary_line:
        return "", None

    # Collect body lines starting from after the summary
    body_lines = []
    if body_start_index < len(lines):
        # Skip any immediate empty lines after summary
        body_start = body_start_index
        while body_start < len(lines) and not lines[body_start].strip():
            body_start += 1

        # Collect all remaining lines, preserving single empty lines between content
        for i in range(body_start, len(lines)):
            line = lines[i].strip()
            if line:  # Non-empty line
                body_lines.append(line)
            elif body_lines:  # Empty line, but only if we already have content
                # Check if there's more non-empty content after this empty line
                has_more_content = any(
                    lines[j].strip() for j in range(i + 1, len(lines))
                )
                if has_more_content and (not body_lines or body_lines[-1] != ""):
                    # Only add one empty line, even if there are multiple consecutive empty lines
                    body_lines.append("")  # Preserve single empty line between content

    # Create body string if we have content
    body = "\n".join(body_lines) if body_lines else None

    # If we have a body, combine summary and body with blank line
    if body:
        return f"{summary_line}\n\n{body}", body
    else:
        return summary_line, None
