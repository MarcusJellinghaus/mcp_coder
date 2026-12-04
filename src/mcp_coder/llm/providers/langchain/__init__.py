"""LangChain provider package.

Entry point for the LangChain provider. Supports OpenAI, Gemini, and Anthropic backends.
All LangChain library imports are deferred to the backend modules so that
importing this package does not fail when langchain is not installed.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from typing import Any

from mcp_coder.llm.storage.session_storage import require_langchain_history
from mcp_coder.llm.types import LLMResponseDict, StreamEvent

from ._agent_mode import _ask_agent, _ask_agent_stream

# Re-exported from `._config_source` and `._setup`: the call sites below stay in
# this module, so the existing
# `mcp_coder.llm.providers.langchain._load_langchain_config` / `._create_chat_model`
# patches keep resolving through this module's globals.
from ._config_source import _load_langchain_config as _load_langchain_config
from ._errors_404 import _is_404_error as _is_404_error  # re-exported for tests
from ._setup import _build_system_messages as _build_system_messages
from ._setup import _create_chat_model as _create_chat_model
from ._setup import _handle_provider_error as _handle_provider_error
from ._text import _ask_text, _ask_text_stream
from .approval_bridge import ApprovalBridge


def _resolve_session_id(session_id: str | None) -> str:
    """Return the session id to use, validating an explicitly requested one.

    Args:
        session_id: Id the caller asked to resume, or None for a new session.

    Returns:
        The requested id, or a freshly minted UUID when none was requested.
    """  # Also raises ValueError via require_langchain_history for an unknown id.
    if not session_id:
        return str(uuid.uuid4())
    require_langchain_history(session_id)
    return session_id


def ask_langchain(
    question: str,
    session_id: str | None = None,
    timeout: int = 30,
    mcp_config: str | None = None,
    env_vars: dict[str, str] | None = None,
    system_prompt: str | None = None,
    project_prompt: str | None = None,
) -> LLMResponseDict:
    """Entry point called by interface.prompt_llm() for provider='langchain'.

    When *mcp_config* is provided the request is routed through the LangGraph
    ReAct agent (agent mode).  Otherwise the existing text-only backend
    dispatch is used.

    Args:
        question: The user's prompt text.
        session_id: Optional session ID for conversation history.
        timeout: Request timeout in seconds.
        mcp_config: Optional path to .mcp.json for agent mode.
        env_vars: Optional environment variables for agent subprocesses.
        system_prompt: Optional system-level prompt text.
        project_prompt: Optional project-level prompt text.

    Returns:
        LLMResponseDict with the model's response.

    Raises:
        ValueError: If the langchain backend is not configured, or if
            *session_id* was supplied but has no history file.
    """
    config = _load_langchain_config()
    backend = config["backend"]

    if not backend:
        raise ValueError(
            "llm.langchain.backend not configured. "
            "Set [llm.langchain] backend in config.toml "
            "or MCP_CODER_LLM_LANGCHAIN_BACKEND env var."
        )

    sid = _resolve_session_id(session_id)
    sys_msgs = _build_system_messages(system_prompt, project_prompt)

    if mcp_config:
        # Agent mode needs a longer timeout than text mode — MCP tool calls
        # involve multiple subprocess round-trips.
        agent_timeout = max(timeout, 300)
        return _ask_agent(
            question=question,
            config=config,
            session_id=sid,
            mcp_config=mcp_config,
            env_vars=env_vars,
            timeout=agent_timeout,
            system_messages=sys_msgs,
        )

    return _ask_text(
        question=question,
        config=config,
        backend=backend,
        session_id=sid,
        timeout=timeout,
        system_messages=sys_msgs,
    )


def ask_langchain_stream(
    question: str,
    session_id: str | None = None,
    timeout: int = 600,
    mcp_config: str | None = None,
    env_vars: dict[str, str] | None = None,
    tools: list[Any] | None = None,
    system_prompt: str | None = None,
    project_prompt: str | None = None,
    approval_bridge: ApprovalBridge | None = None,
) -> Iterator[StreamEvent]:
    """Stream LangChain responses as events.

    Same parameters as ask_langchain(). For text mode (no mcp_config),
    routes to _ask_text_stream() for real streaming. For agent mode
    (mcp_config present), routes to _ask_agent_stream() for real
    streaming via thread+queue bridge.

    ``approval_bridge`` is the optional runtime approval engine; it only
    reaches the agent branch. The text branch has no tools to gate, so it
    ignores the bridge entirely — non-iCoder CLI callers pass nothing and keep
    working unchanged.

    Yields:
        StreamEvent dicts: text_delta, tool_use_start, tool_result, done, error, raw_line

    Raises:
        ValueError: If the langchain backend is not configured, or if
            *session_id* was supplied but has no history file.
    """
    config = _load_langchain_config()
    backend = config["backend"]

    if not backend:
        raise ValueError(
            "llm.langchain.backend not configured. "
            "Set [llm.langchain] backend in config.toml "
            "or MCP_CODER_LLM_LANGCHAIN_BACKEND env var."
        )

    sid = _resolve_session_id(session_id)
    sys_msgs = _build_system_messages(system_prompt, project_prompt)

    if mcp_config:
        yield from _ask_agent_stream(
            question=question,
            config=config,
            session_id=sid,
            mcp_config=mcp_config,
            env_vars=env_vars,
            timeout=timeout,
            tools=tools,
            system_messages=sys_msgs,
            approval_bridge=approval_bridge,
        )
        return

    yield from _ask_text_stream(
        question=question,
        config=config,
        backend=backend,
        session_id=sid,
        timeout=timeout,
        system_messages=sys_msgs,
    )
