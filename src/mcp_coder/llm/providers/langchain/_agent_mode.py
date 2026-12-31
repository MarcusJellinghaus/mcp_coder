"""Agent (MCP tool) request path of the LangChain provider."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Iterator, Sequence
from datetime import datetime
from typing import TYPE_CHECKING, Any

from mcp_coder.llm.storage.session_storage import load_langchain_history
from mcp_coder.llm.types import LLM_RESPONSE_VERSION, LLMResponseDict, StreamEvent

from ._config_diagnostics import dialed_url
from ._preflight import _ollama_preflight
from ._setup import _create_chat_model, _handle_provider_error
from ._thread_stream import stream_in_thread
from .approval_bridge import ApprovalBridge

if TYPE_CHECKING:
    import threading

# Agent streaming timeout constants (seconds)
_AGENT_OVERALL_TIMEOUT = 3600  # 60 minutes


def _ask_agent(
    question: str,
    config: dict[str, str | None],
    session_id: str,
    mcp_config: str,
    env_vars: dict[str, str] | None = None,
    timeout: int = 30,
    system_messages: list[Any] | None = None,
    blocked_tools: Sequence[str] | None = None,
) -> LLMResponseDict:
    """Agent mode: route through LangGraph ReAct agent with MCP tools.

    Args:
        question: The user's prompt text.
        config: LangChain configuration dict.
        session_id: Session ID for conversation history.
        mcp_config: Path to .mcp.json configuration file.
        env_vars: Optional environment variables for agent subprocesses.
        timeout: Request timeout in seconds.
        system_messages: Optional list of system messages to prepend.
        blocked_tools: Full ``mcp__<server>__<tool>`` names the agent must not get.

    Returns:
        LLMResponseDict with the agent's text response and tool usage stats.
        ``session_id`` is None when no history file exists for the session; a
        resumed session whose turn stored nothing keeps its id. The rule lives
        in ``run_agent_stream``'s done event and ``run_agent`` relays it.
    """  # Also raises LLMAuthError / LLMConnectionError via _handle_provider_error.
    from .agent import _check_agent_dependencies, run_agent

    _check_agent_dependencies()
    _ollama_preflight(config)

    chat_model = _create_chat_model(config, timeout=timeout)
    history: list[dict[str, Any]] = load_langchain_history(session_id)

    agent_backend = config.get("backend")
    try:
        text, messages, stats, resumable_sid = asyncio.run(
            run_agent(
                question=question,
                chat_model=chat_model,
                messages=history,
                mcp_config_path=mcp_config,
                session_id=session_id,
                env_vars=env_vars,
                timeout=timeout,
                system_messages=system_messages,
                blocked_tools=blocked_tools,
            )
        )
    except Exception as exc:
        _handle_provider_error(exc, agent_backend, dialed_url(chat_model))
        raise

    # No storage here: run_agent drains run_agent_stream, which is the single
    # persistence site for the agent path.
    raw_response: dict[str, Any] = {
        "messages": messages,
        "backend": config.get("backend", ""),
        "model": config.get("model", ""),
        **stats,
    }

    return LLMResponseDict(
        version=LLM_RESPONSE_VERSION,
        timestamp=datetime.now().isoformat(),
        text=text,
        session_id=resumable_sid,
        provider="langchain",
        raw_response=raw_response,
    )


#: ``done`` keys that exist only for the in-process drainer of
#: ``run_agent_stream`` and must not cross the provider boundary.
_INTERNAL_DONE_KEYS = ("messages", "stats")


def _strip_internal_done_keys(event: StreamEvent) -> StreamEvent:
    """Return *event* without the drainer-only ``done`` keys.

    ``done["messages"]`` is the whole serialized conversation and
    ``done["stats"]["tool_trace"]`` repeats every tool call's name/args/result.
    Both are consumed only by the in-process drainer, which reads
    ``run_agent_stream`` directly; every consumer above this boundary instead
    *persists* the event — into ``raw_response["events"]`` via
    ``ResponseAssembler`` and into the icoder JSONL event log via
    ``AppCore.stream_llm`` — so leaving ``messages`` on would grow both sinks
    quadratically with turn count. Stripping both here, once, is what keeps
    those consumers free of their own filters.

    ``result`` is deliberately *not* stripped: ``ResponseAssembler`` uses it as
    the response text when no ``text_delta`` was seen.

    Args:
        event: A stream event from ``run_agent_stream``.

    Returns:
        Non-``done`` events unchanged; ``done`` events as a shallow copy
        without the internal keys.
    """
    if event.get("type") != "done":
        return event
    return {k: v for k, v in event.items() if k not in _INTERNAL_DONE_KEYS}


def _ask_agent_stream(
    question: str,
    config: dict[str, str | None],
    session_id: str,
    mcp_config: str,
    env_vars: dict[str, str] | None = None,
    timeout: int = 30,
    tools: list[Any] | None = None,
    system_messages: list[Any] | None = None,
    approval_bridge: ApprovalBridge | None = None,
) -> Iterator[StreamEvent]:
    """Stream agent events via thread+queue bridge from async to sync.

    Runs ``run_agent_stream()`` in a background thread with ``asyncio.run()``
    through ``stream_in_thread``, which bridges events through a ``queue.Queue``.

    Args:
        question: The user's prompt text.
        config: LangChain configuration dict.
        session_id: Session ID for conversation history.
        mcp_config: Path to .mcp.json configuration file.
        env_vars: Optional environment variables for agent subprocesses.
        timeout: Request timeout in seconds.
        tools: Optional pre-built LangChain tools (e.g. from MCPManager).
            When provided, skips MultiServerMCPClient creation.
        system_messages: Optional list of system messages to prepend.
        approval_bridge: Optional runtime approval engine. Attached to this
            turn's queue for the whole turn, so an ``ask``-gated tool call can
            emit an ``approval_request`` and park on a human decision. Both
            streaming timeouts are suspended while it reports pending work.

    Yields:
        StreamEvent dicts from the agent.

    Raises:
        TimeoutError: If no-progress or overall timeout is exceeded.
    """  # noqa: DOC502 - raised by stream_in_thread
    from .agent import _check_agent_dependencies, run_agent_stream

    _check_agent_dependencies()
    _ollama_preflight(config)
    chat_model = _create_chat_model(config, timeout=timeout)
    history: list[dict[str, Any]] = load_langchain_history(session_id)

    async def _events(cancel: threading.Event) -> AsyncIterator[StreamEvent]:
        async for event in run_agent_stream(
            question=question,
            chat_model=chat_model,
            messages=history,
            mcp_config_path=mcp_config,
            session_id=session_id,
            cancel_event=cancel,
            env_vars=env_vars,
            tools=tools,
            system_messages=system_messages,
        ):
            yield _strip_internal_done_keys(event)

    def _on_error(exc: Exception) -> None:
        _handle_provider_error(exc, config.get("backend"), dialed_url(chat_model))

    yield from stream_in_thread(
        _events,
        inactivity_timeout=timeout,
        overall_timeout=_AGENT_OVERALL_TIMEOUT,
        approval_bridge=approval_bridge,
        on_error=_on_error,
    )
