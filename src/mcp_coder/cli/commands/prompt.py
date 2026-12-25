"""Prompt command for the MCP Coder CLI."""

import argparse
import json
import logging
from pathlib import Path
from typing import Any

from ...llm.env import prepare_llm_environment
from ...llm.error_summary import summarize_exception
from ...llm.formatting.formatters import make_stream_printer
from ...llm.interface import prompt_llm, prompt_llm_stream
from ...llm.mlflow_conversation_logger import mlflow_conversation, utc_timestamp
from ...llm.storage import (
    extract_langchain_session_id,
    extract_session_id,
    find_latest_session,
    store_session,
)
from ...llm.types import ResponseAssembler
from ...utils.git_utils import get_branch_name_for_logging
from ...utils.log_utils import OUTPUT
from ..shared_args import (
    add_llm_method_arg,
    add_mcp_config_arg,
    add_project_dir_arg,
    add_settings_arg,
)
from ..utils import (
    parse_llm_method_from_args,
    resolve_claude_cwd,
    resolve_claude_settings_path,
    resolve_existing_project_dir,
    resolve_llm_method,
    resolve_mcp_config_path,
)

logger = logging.getLogger(__name__)

# Output formats served by prompt_llm_stream()
_STREAMING_FORMATS = ("rendered", "text", "ndjson", "json-raw")


def _resolve_resume_session_id(
    args: argparse.Namespace, provider: str, project_dir: Path
) -> str | None:
    """Resolve the session ID to resume, if any.

    Priority: --session-id > --continue-session-from > --continue-session.

    Args:
        args: Command line arguments with the session-continuation options
        provider: LLM provider name; selects the session-file lookup and
            extraction
        project_dir: Project folder whose stored responses
            --continue-session searches

    Returns:
        Session ID to resume, or None to start a new conversation
    """
    resume_session_id: str | None = getattr(args, "session_id", None)
    continue_file_path = None

    # Only check file-based continuation if --session-id not provided
    if not resume_session_id:
        if getattr(args, "continue_session_from", None):
            continue_file_path = args.continue_session_from
        elif getattr(args, "continue_session", False):
            # Newest stored response of this project and provider
            continue_file_path = find_latest_session(project_dir, provider)
            if continue_file_path is None:
                logger.log(
                    OUTPUT,
                    "No previous response files found, starting new conversation. Save conversations with --store-response",
                )
                # Continue execution without session resumption

        if continue_file_path:
            # Extract session_id from the stored response file
            if provider == "langchain":
                resume_session_id = extract_langchain_session_id(continue_file_path)
            else:
                extracted_session_id = extract_session_id(continue_file_path)
                if extracted_session_id:
                    resume_session_id = extracted_session_id
            if resume_session_id:
                logger.log(OUTPUT, "Resuming session: %s...", resume_session_id[:16])
            else:
                logger.log(
                    OUTPUT,
                    "Warning: No session_id found in stored response, starting new conversation",
                )
    else:
        # User provided explicit --session-id, inform them it takes priority
        if getattr(args, "continue_session_from", None) or getattr(
            args, "continue_session", False
        ):
            logger.log(
                OUTPUT,
                "Using explicit session ID (ignoring file-based continuation)",
            )

    return resume_session_id


def _run_streaming(
    args: argparse.Namespace,
    provider: str,
    output_format: str,
    llm_kwargs: dict[str, Any],
) -> int:
    """Run the prompt through prompt_llm_stream() and print each event.

    Args:
        args: Command line arguments with prompt and store_response
        provider: LLM provider name
        output_format: One of the streaming output formats
        llm_kwargs: Keyword arguments shared by all prompt_llm* calls

    Returns:
        Exit code (0 for success, 1 when the stream reported an error)
    """
    project_dir = Path(llm_kwargs["project_dir"])
    branch_name = get_branch_name_for_logging(project_dir)
    assembler = ResponseAssembler(provider)
    # The stream runs before mlflow_conversation, so record the start here
    started_at = utc_timestamp()
    printer = make_stream_printer(output_format)
    for event in prompt_llm_stream(args.prompt, branch_name=branch_name, **llm_kwargs):
        assembler.add(event)
        printer.print(event)

    llm_response = assembler.result()

    # MLflow logging (mirrors non-streaming path)
    metadata = {
        "branch_name": branch_name,
        "working_directory": str(project_dir),
        "started_at": started_at,
    }
    with mlflow_conversation(
        args.prompt, provider, llm_kwargs["session_id"], metadata
    ) as mlflow_ctx:
        mlflow_ctx["response_data"] = llm_response

    # Store response to file if requested
    if getattr(args, "store_response", False):
        stored_path = store_session(
            llm_response,
            args.prompt,
            branch_name=branch_name,
            project_dir=project_dir,
        )
        logger.info("Response stored to: %s", stored_path)

    if assembler.has_error:
        logger.error("Prompt command completed with errors")
        return 1
    return 0


def _run_session_id(args: argparse.Namespace, llm_kwargs: dict[str, Any]) -> int:
    """Run the prompt blocking and print only the session ID.

    Args:
        args: Command line arguments with prompt and store_response
        llm_kwargs: Keyword arguments shared by all prompt_llm* calls

    Returns:
        Exit code (0 for success, 1 when the response has no session ID)
    """
    # Session ID only mode - return only the session_id for shell script capture
    response_dict = prompt_llm(args.prompt, **llm_kwargs)

    # Stored before the session-id check: a response without an id is kept too
    if getattr(args, "store_response", False):
        project_dir = Path(llm_kwargs["project_dir"])
        stored_path = store_session(
            response_dict,
            args.prompt,
            branch_name=get_branch_name_for_logging(project_dir),
            project_dir=project_dir,
        )
        logger.info("Response stored to: %s", stored_path)

    session_id = response_dict.get("session_id", "")
    if not session_id:
        logger.error("No session_id in response")
        return 1

    print(session_id)
    return 0


def _run_json(args: argparse.Namespace, llm_kwargs: dict[str, Any]) -> int:
    """Run the prompt blocking and print the full response as JSON.

    Args:
        args: Command line arguments with prompt and store_response
        llm_kwargs: Keyword arguments shared by all prompt_llm* calls

    Returns:
        Exit code (always 0; errors propagate as exceptions)
    """
    # JSON output mode - return full LLMResponseDict
    project_dir = Path(llm_kwargs["project_dir"])
    branch_name = get_branch_name_for_logging(project_dir)
    response_dict = prompt_llm(args.prompt, branch_name=branch_name, **llm_kwargs)
    # Output complete response as JSON (includes session_id)
    print(json.dumps(response_dict, indent=2, default=str))

    # Store response to file if requested
    if getattr(args, "store_response", False):
        stored_path = store_session(
            response_dict,
            args.prompt,
            branch_name=branch_name,
            project_dir=project_dir,
        )
        logger.info("Response stored to: %s", stored_path)
    return 0


def execute_prompt(args: argparse.Namespace) -> int:
    """Execute prompt command to ask Claude a question.

    Args:
        args: Command line arguments with prompt attribute and optional verbosity

    Returns:
        Exit code (0 for success, 1 for error)
    """
    logger.info("Executing prompt command")

    try:
        # Project directory from args or current directory (no git requirement)
        resolved_dir = resolve_existing_project_dir(getattr(args, "project_dir", None))
        if resolved_dir is None:
            return 1

        # Prepare environment variables for LLM subprocess
        try:
            env_vars = prepare_llm_environment(resolved_dir)
        except RuntimeError as e:
            # No venv found - continue without env vars for backward compat
            logger.warning(f"Could not prepare environment: {e}")
            env_vars = None

        project_dir = resolve_claude_cwd(resolved_dir)

        # Resolve LLM method early (CLI arg > config > default)
        raw_llm_method = getattr(args, "llm_method", None)
        llm_method, _ = resolve_llm_method(raw_llm_method)
        provider = parse_llm_method_from_args(llm_method)

        # Handle continuation from previous session if requested
        resume_session_id = _resolve_resume_session_id(args, provider, project_dir)

        # Determine whether the system/project prompts should be injected
        inject_prompts = getattr(args, "add_system_prompts", False)

        # Get user-specified timeout, output_format, and mcp_config
        timeout = getattr(args, "timeout", 30)
        output_format = getattr(args, "output_format", "text")
        mcp_config = resolve_mcp_config_path(
            args.mcp_config, project_dir=args.project_dir
        )
        settings_file = resolve_claude_settings_path(
            args.settings, project_dir=args.project_dir
        )

        llm_kwargs: dict[str, Any] = {
            "provider": provider,
            "timeout": timeout,
            "session_id": resume_session_id,
            "env_vars": env_vars,
            "project_dir": str(project_dir),
            "mcp_config": mcp_config,
            "settings_file": settings_file,
            "inject_prompts": inject_prompts,
        }

        exit_code = 0
        if output_format in _STREAMING_FORMATS:
            exit_code = _run_streaming(args, provider, output_format, llm_kwargs)
        elif output_format == "session-id":
            return _run_session_id(args, llm_kwargs)
        elif output_format == "json":
            exit_code = _run_json(args, llm_kwargs)
        if exit_code != 0:
            return exit_code

        logger.info("Prompt command completed successfully")
        return 0

    except Exception as e:  # pylint: disable=broad-exception-caught  # top-level CLI error boundary
        # Handle API errors
        logger.error("Prompt command failed: %s", summarize_exception(e))
        return 1


def configure_prompt(parser: argparse.ArgumentParser) -> None:
    """Add the prompt command's arguments."""
    parser.add_argument("prompt", help="The prompt to send to Claude")
    add_project_dir_arg(parser)
    parser.add_argument(
        "--store-response",
        action="store_true",
        help="Save session to <project-dir>/.mcp-coder/responses/ for later continuation",
    )

    # Session continuation options (mutually exclusive with each other)
    continue_group = parser.add_mutually_exclusive_group()
    continue_group.add_argument(
        "--continue-session-from",
        type=str,
        metavar="FILE",
        help="Resume conversation from specific stored session file",
    )
    continue_group.add_argument(
        "--continue-session",
        action="store_true",
        help="Resume the most recent session of this project and provider (needs an earlier --store-response)",
    )

    parser.add_argument(
        "--session-id",
        type=str,
        metavar="ID",
        help="Direct session ID for continuation (overrides file-based options)",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=60,
        metavar="SECONDS",
        help="API request timeout in seconds (default: 60)",
    )
    add_llm_method_arg(parser)
    parser.add_argument(
        "--output-format",
        choices=["rendered", "text", "json", "session-id", "ndjson", "json-raw"],
        default="rendered",
        metavar="FORMAT",
        help="Output format: rendered (default, human-friendly streaming), text (plain streaming), ndjson (streaming NDJSON events), json-raw (streaming raw events), json (blocking, complete response), session-id (blocking, only session_id)",
    )
    add_mcp_config_arg(parser)
    add_settings_arg(parser)
    parser.add_argument(
        "--add-system-prompts",
        action="store_true",
        help="Inject system and project prompts into the LLM request",
    )
