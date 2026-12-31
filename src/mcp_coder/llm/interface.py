"""High-level LLM interface for extensible provider support."""

import logging
import os
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any

from mcp_coder.prompts.prompt_loader import (
    get_project_prompt_path,
    is_claude_md,
    load_prompts,
)
from mcp_coder.utils.prompt_slots import fill_prompt, resolve_prompt_slots
from mcp_coder.utils.subprocess_runner import TimeoutExpired

from ..constants import SUPPORTED_PROVIDERS
from .mlflow_conversation_logger import mlflow_conversation
from .providers.claude.claude_code_cli import ask_claude_code_cli

# Serialization functions are now in .serialization module
from .types import LLMAuthError, LLMResponseDict, StreamEvent

if TYPE_CHECKING:
    # String-annotated below: the langchain provider package must stay lazily
    # imported (every `ask_langchain*` import in this module is function-local
    # on purpose), so this one may not become an eager module-level import.
    from mcp_coder.llm.providers.langchain.approval_bridge import ApprovalBridge
    from mcp_coder.utils.pyproject_config import PromptsConfig


logger = logging.getLogger(__name__)

# Constants
LLM_DEFAULT_TIMEOUT_SECONDS = 30  # Default timeout for LLM requests


class LLMTimeoutError(TimeoutError):
    """Normalized timeout error for all LLM providers."""


__all__ = [
    "LLMAuthError",
    "LLMTimeoutError",
    "prompt_llm",
    "prompt_llm_stream",
]


def _fill_injected_prompts(
    system_prompt: str | None,
    project_prompt: str | None,
    project_dir: Path,
    provider: str,
    bash_grants: Sequence[str] | None,
) -> tuple[str | None, str | None]:
    """Fill toolkit slots in the injected system and project prompts.

    Prompts without slots are returned unchanged and load no toolkit.

    Returns:
        (system_prompt, project_prompt), filled; None stays None.
    """
    text = (system_prompt or "") + "\n" + (project_prompt or "")
    slots = resolve_prompt_slots(text, project_dir, provider, bash_grants)
    if not slots:
        return system_prompt, project_prompt

    def fill(prompt: str | None) -> str | None:
        return None if prompt is None else fill_prompt(prompt, {}, slots)

    return fill(system_prompt), fill(project_prompt)


def _build_claude_system_prompts(
    system_prompt: str | None,
    project_prompt: str | None,
    config: "PromptsConfig",
    project_dir: str | None,
) -> tuple[str | None, str | None]:
    """Build append_system_prompt / system_prompt_replace for Claude CLI.

    Returns:
        (append_system_prompt, system_prompt_replace) — one will be set, the other None.
    """
    parts: list[str] = []
    if system_prompt:
        parts.append(f"## System Prompt\n\n{system_prompt}")
    if project_prompt:
        # Skip if pointing at CLAUDE.md (Claude reads it natively)
        prompt_path = get_project_prompt_path(
            Path(project_dir) if project_dir else None
        )
        if not is_claude_md(prompt_path, project_dir):
            parts.append(f"## Project Prompt\n\n{project_prompt}")

    combined = "\n\n".join(parts) if parts else None

    if config.claude_system_prompt_mode == "replace":
        return (None, combined)
    return (combined, None)


def prompt_llm(
    question: str,
    *,
    project_dir: str | Path,
    provider: str | None = None,
    session_id: str | None = None,
    timeout: int = LLM_DEFAULT_TIMEOUT_SECONDS,
    env_vars: dict[str, str] | None = None,
    mcp_config: str | None = None,
    settings_file: str | None = None,
    branch_name: str | None = None,
    inject_prompts: bool = False,
    bash_grants: Sequence[str] | None = None,
    step_name: str | None = None,
    blocked_tools: Sequence[str] | None = None,
) -> LLMResponseDict:
    """Ask a question to an LLM provider with full session management.

    This function returns complete response data including session_id and metadata,
    enabling conversation continuity and comprehensive logging.

    Args:
        question: The question to ask the LLM
        project_dir: Project directory. Used as the working directory (cwd) of the
            LLM subprocess.
        provider: Explicit LLM provider to use ("claude", "langchain" or
            "copilot"). An explicitly passed provider always wins; when omitted,
            the MCP_CODER_LLM_PROVIDER env var is used, then "claude".
        session_id: Optional session ID to resume previous conversation
        timeout: Timeout in seconds for the request (default: 30)
        env_vars: Optional environment variables to pass to the LLM subprocess.
            MCP server configuration (e.g. MCP_CODER_PROJECT_DIR) is passed here
            via prepare_llm_environment().
        mcp_config: Optional path to MCP configuration file
        settings_file: Optional path to Claude Code settings file (.claude/settings.local.json).
            Forwarded to Claude via --settings when the provider is "claude", overriding
            matching keys in Claude's cwd-discovered settings. None means Claude uses its
            cwd-based discovery as today. Ignored for non-Claude providers.
        branch_name: Optional git branch name to include in log filename
        inject_prompts: When True, load the system and project prompts from
            project_dir and pass them to the provider. Default False: headless
            runs inject nothing.
        bash_grants: Exact `Bash(...)` grants; enables the Bash tool only when
            non-empty. Claude provider only; ignored for other providers.
        step_name: Workflow step label logged to MLflow; unrelated to MLflow's
            step_N artifact counter.
        blocked_tools: Full `mcp__<server>__<tool>` names the session must not
            use. None or empty blocks nothing.

    Returns:
        LLMResponseDict containing:
        - version: Serialization format version
        - timestamp: ISO format timestamp
        - text: The response text
        - session_id: Session ID for conversation continuity
        - provider: LLM provider name ("claude" or "langchain")
        - raw_response: Complete metadata (duration, cost, usage, etc.)

    Raises:
        ValueError: If the provider is not supported, or if input validation fails
        LLMTimeoutError: If any LLM provider times out (normalizes TimeoutExpired
            and asyncio.TimeoutError). Subclasses TimeoutError for backward compatibility.
        LLMAuthError: If the provider rejects the credentials (Claude CLI logged
            out or token expired, langchain API-key failures).

    Examples:
        >>> # Start new conversation
        >>> result = prompt_llm("My favorite color is blue", project_dir=".")
        >>> print(result["text"])
        >>> session_id = result["session_id"]

        >>> # Continue conversation
        >>> result2 = prompt_llm(
        ...     "What's my favorite color?", project_dir=".", session_id=session_id
        ... )
        >>> print(result2["text"])  # "Your favorite color is blue"

        >>> # Access metadata
        >>> print(f"Cost: ${result2['raw_response'].get('cost_usd', 0)}")
        >>> print(f"Duration: {result2['raw_response'].get('duration_ms')}ms")

    Note:
        For simple text-only responses, use ``prompt_llm(...)["text"]``.
        This function is designed for:
        - Conversation continuity across multiple turns
        - Comprehensive logging and analysis
        - Cost tracking and usage monitoring
        - Parallel usage safety (each conversation has unique session_id)
    """  # noqa: DOC502 - LLMAuthError propagates from the providers, part of the contract
    # Input validation
    if not question or not question.strip():
        raise ValueError("Question cannot be empty or whitespace only")

    if timeout <= 0:
        raise ValueError("Timeout must be a positive number")

    # Explicit argument wins; the env var only fills an omitted provider
    provider = provider or os.environ.get("MCP_CODER_LLM_PROVIDER") or "claude"

    # Normalise once; resolution belongs to resolve_claude_cwd
    project_path = Path(project_dir)

    # Load prompts only when explicitly requested
    system_prompt: str | None = None
    project_prompt: str | None = None
    prompts_config = None
    if inject_prompts:
        system_prompt, project_prompt, prompts_config = load_prompts(project_path)
        system_prompt, project_prompt = _fill_injected_prompts(
            system_prompt, project_prompt, project_path, provider, bash_grants
        )

    # Unsupported provider check — before context manager (no MLflow run needed)
    if provider not in SUPPORTED_PROVIDERS:
        raise ValueError(
            f"Unsupported provider: {provider}. "
            f"Supported: {', '.join(repr(p) for p in sorted(SUPPORTED_PROVIDERS))}"
        )

    cwd = str(project_path)
    metadata = {
        "branch_name": branch_name,
        "working_directory": cwd,
        "step_name": step_name,
    }

    with mlflow_conversation(question, provider, session_id, metadata) as mlflow_ctx:
        if provider == "langchain":
            from .providers.langchain import (  # noqa: PLC0415  # provider loading
                ask_langchain,
            )

            try:
                response = ask_langchain(
                    question,
                    session_id=session_id,
                    timeout=timeout,
                    mcp_config=mcp_config,
                    env_vars=env_vars,
                    system_prompt=system_prompt,
                    project_prompt=project_prompt,
                    blocked_tools=blocked_tools,
                )
            except TimeoutError as e:
                logger.error("LLM request timed out after %ds", timeout)
                logger.error(
                    "Prompt length: %d characters (%d words)",
                    len(question),
                    len(question.split()),
                )
                logger.error("LLM provider: %s", provider)
                logger.error(
                    "Consider: checking network, simplifying prompt, increasing timeout"
                )
                raise LLMTimeoutError(f"LLM request timed out after {timeout}s") from e
        elif provider == "copilot":
            from .providers.copilot import (  # noqa: PLC0415  # provider loading
                ask_copilot_cli,
            )

            # Derive logs_dir from env_vars (same as Claude)
            logs_dir = None
            if env_vars and "MCP_CODER_PROJECT_DIR" in env_vars:
                logs_dir = str(Path(env_vars["MCP_CODER_PROJECT_DIR"]) / "logs")

            # System prompt: pass on new sessions only; skip project prompt
            # (Copilot reads CLAUDE.md natively)
            copilot_system_prompt = system_prompt if session_id is None else None

            try:
                response = ask_copilot_cli(
                    question,
                    session_id=session_id,
                    timeout=timeout,
                    env_vars=env_vars,
                    cwd=cwd,
                    logs_dir=logs_dir,
                    branch_name=branch_name,
                    system_prompt=copilot_system_prompt,
                    blocked_tools=blocked_tools,
                )
            except TimeoutExpired as e:
                logger.error("LLM request timed out after %ds", timeout)
                logger.error(
                    "Prompt length: %d characters (%d words)",
                    len(question),
                    len(question.split()),
                )
                logger.error("LLM provider: %s", provider)
                logger.error(
                    "Consider: checking network, simplifying prompt, increasing timeout"
                )
                raise LLMTimeoutError(f"LLM request timed out after {timeout}s") from e
        else:
            # Claude provider — always uses CLI
            # Derive logs_dir from env_vars to store logs in mcp-coder's project dir
            logs_dir = None
            if env_vars and "MCP_CODER_PROJECT_DIR" in env_vars:
                logs_dir = str(Path(env_vars["MCP_CODER_PROJECT_DIR"]) / "logs")

            # Build system prompt flags for Claude CLI
            claude_append: str | None = None
            claude_replace: str | None = None
            if prompts_config is not None:
                claude_append, claude_replace = _build_claude_system_prompts(
                    system_prompt, project_prompt, prompts_config, str(project_path)
                )

            try:
                response = ask_claude_code_cli(
                    question,
                    session_id=session_id,
                    timeout=timeout,
                    env_vars=env_vars,
                    cwd=cwd,
                    mcp_config=mcp_config,
                    settings_file=settings_file,
                    branch_name=branch_name,
                    logs_dir=logs_dir,
                    append_system_prompt=claude_append,
                    system_prompt_replace=claude_replace,
                    bash_grants=bash_grants,
                    blocked_tools=blocked_tools,
                    on_stream_file=mlflow_ctx["on_stream_file"],
                )
            except TimeoutExpired as e:
                logger.error("LLM request timed out after %ds", timeout)
                logger.error(
                    "Prompt length: %d characters (%d words)",
                    len(question),
                    len(question.split()),
                )
                logger.error("LLM provider: %s", provider)
                logger.error(
                    "Consider: checking network, simplifying prompt, increasing timeout"
                )
                raise LLMTimeoutError(f"LLM request timed out after {timeout}s") from e

        mlflow_ctx["response_data"] = response

    return response


def prompt_llm_stream(
    question: str,
    *,
    project_dir: str | Path,
    provider: str | None = None,
    session_id: str | None = None,
    timeout: int = LLM_DEFAULT_TIMEOUT_SECONDS,
    env_vars: dict[str, str] | None = None,
    mcp_config: str | None = None,
    settings_file: str | None = None,
    branch_name: str | None = None,
    tools: list[Any] | None = None,
    inject_prompts: bool = False,
    approval_bridge: "ApprovalBridge | None" = None,
    bash_grants: Sequence[str] | None = None,
) -> Iterator[StreamEvent]:
    """Stream LLM responses as events.

    Same parameters as prompt_llm(), except step_name and blocked_tools.
    Returns an iterator of StreamEvent
    dicts instead of a single LLMResponseDict.

    Does NOT wrap in mlflow_conversation context — the caller should handle
    mlflow logging after assembling the final response.

    Args:
        question: The question to ask the LLM.
        project_dir: Project directory. Used as the working directory (cwd) of the
            LLM subprocess.
        provider: Explicit LLM provider to use ("claude", "langchain", or
            "copilot"). An explicitly passed provider always wins; when omitted,
            the MCP_CODER_LLM_PROVIDER env var is used, then "claude".
        session_id: Optional session ID to resume previous conversation.
        timeout: Timeout in seconds for the request.
        env_vars: Optional environment variables to pass to the LLM subprocess.
        mcp_config: Optional path to MCP configuration file.
        settings_file: Optional path to Claude Code settings file (.claude/settings.local.json).
            Forwarded to Claude via --settings when the provider is "claude", overriding
            matching keys in Claude's cwd-discovered settings. None means Claude uses its
            cwd-based discovery as today. Ignored for non-Claude providers.
        branch_name: Optional git branch name to include in log filename.
        tools: Optional list of langchain tools (langchain provider only).
        inject_prompts: When True, load the system and project prompts from
            project_dir and pass them to the provider. Default False: headless
            runs inject nothing.
        approval_bridge: Optional runtime approval engine (langchain provider
            only). Attached for the duration of the turn so an ``ask``-gated
            tool call can pause the stream on a human decision.
        bash_grants: Exact `Bash(...)` grants; enables the Bash tool only when
            non-empty. Claude provider only; ignored for other providers.

    Yields:
        StreamEvent dicts from the underlying provider.

    Raises:
        ValueError: If provider is not supported or input validation fails.
    """
    # Input validation (same as prompt_llm)
    if not question or not question.strip():
        raise ValueError("Question cannot be empty or whitespace only")

    if timeout <= 0:
        raise ValueError("Timeout must be a positive number")

    # Explicit argument wins; the env var only fills an omitted provider
    provider = provider or os.environ.get("MCP_CODER_LLM_PROVIDER") or "claude"

    # Normalise once; resolution belongs to resolve_claude_cwd
    project_path = Path(project_dir)
    cwd = str(project_path)

    # Load prompts only when explicitly requested
    system_prompt: str | None = None
    project_prompt: str | None = None
    prompts_config = None
    if inject_prompts:
        system_prompt, project_prompt, prompts_config = load_prompts(project_path)
        system_prompt, project_prompt = _fill_injected_prompts(
            system_prompt, project_prompt, project_path, provider, bash_grants
        )

    if provider not in SUPPORTED_PROVIDERS:
        raise ValueError(
            f"Unsupported provider: {provider}. "
            f"Supported: {', '.join(repr(p) for p in sorted(SUPPORTED_PROVIDERS))}"
        )

    if provider == "langchain":
        from .providers.langchain import (  # noqa: PLC0415  # provider loading
            ask_langchain_stream,
        )

        yield from ask_langchain_stream(
            question,
            session_id=session_id,
            timeout=timeout,
            mcp_config=mcp_config,
            env_vars=env_vars,
            tools=tools,
            system_prompt=system_prompt,
            project_prompt=project_prompt,
            approval_bridge=approval_bridge,
        )
    elif provider == "copilot":
        from .providers.copilot import (  # noqa: PLC0415  # provider loading
            ask_copilot_cli_stream,
        )

        # Derive logs_dir from env_vars (same as Claude)
        logs_dir = None
        if env_vars and "MCP_CODER_PROJECT_DIR" in env_vars:
            logs_dir = str(Path(env_vars["MCP_CODER_PROJECT_DIR"]) / "logs")

        # System prompt: pass on new sessions only; skip project prompt
        # (Copilot reads CLAUDE.md natively)
        copilot_system_prompt = system_prompt if session_id is None else None

        yield from ask_copilot_cli_stream(
            question,
            session_id=session_id,
            timeout=timeout,
            env_vars=env_vars,
            cwd=cwd,
            logs_dir=logs_dir,
            branch_name=branch_name,
            system_prompt=copilot_system_prompt,
        )
    else:
        from .providers.claude.claude_code_cli_streaming import (  # noqa: PLC0415  # provider loading
            ask_claude_code_cli_stream,
        )

        # Derive logs_dir from env_vars to store logs in mcp-coder's project dir
        logs_dir = None
        if env_vars and "MCP_CODER_PROJECT_DIR" in env_vars:
            logs_dir = str(Path(env_vars["MCP_CODER_PROJECT_DIR"]) / "logs")

        # Build system prompt flags for Claude CLI
        claude_append: str | None = None
        claude_replace: str | None = None
        if prompts_config is not None:
            claude_append, claude_replace = _build_claude_system_prompts(
                system_prompt, project_prompt, prompts_config, str(project_path)
            )

        yield from ask_claude_code_cli_stream(
            question,
            session_id=session_id,
            timeout=timeout,
            env_vars=env_vars,
            cwd=cwd,
            mcp_config=mcp_config,
            settings_file=settings_file,
            branch_name=branch_name,
            logs_dir=logs_dir,
            append_system_prompt=claude_append,
            system_prompt_replace=claude_replace,
            bash_grants=bash_grants,
        )
