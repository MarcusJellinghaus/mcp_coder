"""Agent (MCP tool) request path of the LangChain provider."""

from __future__ import annotations

import asyncio
import queue
import threading
import time
from collections.abc import Iterator
from datetime import datetime
from typing import Any

from mcp_coder.llm.storage.session_storage import load_langchain_history
from mcp_coder.llm.types import LLM_RESPONSE_VERSION, LLMResponseDict, StreamEvent

from ._config_diagnostics import dialed_url
from ._preflight import _ollama_preflight
from ._setup import _create_chat_model, _handle_provider_error
from .approval_bridge import ApprovalBridge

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


def _ask_agent_stream(  # noqa: C901  # complexity baseline, #1892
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
    and bridges events through a ``queue.Queue``.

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
    """
    from .agent import _check_agent_dependencies, _is_node_cancelled, run_agent_stream

    _check_agent_dependencies()
    _ollama_preflight(config)
    chat_model = _create_chat_model(config, timeout=timeout)
    history: list[dict[str, Any]] = load_langchain_history(session_id)

    q: queue.Queue[StreamEvent | None] = queue.Queue()
    error_holder: list[Exception] = []
    cancel = threading.Event()
    cancelled = False

    # Cleanup is conditioned on its own setup having succeeded: `thread` is bound
    # inside the `try` below, so an `attach()` failure would leave it unbound and
    # a `thread.start()` failure would leave it unstarted — either would raise
    # out of the `finally` and mask the original exception.
    thread: threading.Thread | None = None
    thread_started = False
    attached = False

    # A pending approval suspends both timeouts as a timestamped *window*, not as
    # keepalive events: the overall cap is checked inside the consumer loop after
    # `q.get()` returns, so keepalives would arm it rather than reset it, and they
    # would also reach the session .jsonl and the replay path.
    start = time.monotonic()
    paused = 0.0
    pause_began: float | None = None
    pause_epoch = 0

    def _sync_pause() -> None:
        """Open or close the pending window from the bridge's count."""
        nonlocal paused, pause_began, pause_epoch
        waiting = approval_bridge is not None and approval_bridge.pending() > 0
        now = time.monotonic()
        if waiting and pause_began is None:
            pause_began = now
        elif not waiting and pause_began is not None:
            paused += now - pause_began  # real wall time, not `timeout` units
            pause_began = None
            # ... and the inactivity budget of any wait this window overlapped
            # is void (see the `queue.Empty` branch).
            pause_epoch += 1

    def _elapsed() -> float:
        """Return the turn's elapsed time with every human pause deducted."""
        now = time.monotonic()
        open_window = now - pause_began if pause_began is not None else 0.0
        return (now - start) - paused - open_window

    try:
        # First statement in the try: everything below can fail, and the engine
        # must never stay attached to a dead turn.
        if approval_bridge is not None:
            approval_bridge.attach(q.put)
            attached = True

        async def _run() -> None:
            try:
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
                    q.put(_strip_internal_done_keys(event))
            except asyncio.CancelledError:
                # Hard cancel: the approval engine cancelled the future a parked
                # interceptor was awaiting, which unwinds the whole turn. This is
                # expected, not an error, so `error_holder` stays empty. It needs
                # its own clause because `CancelledError` is a `BaseException`:
                # `agent.py`'s `except Exception` misses it and so does the one
                # below, and `_thread_main` is a bare `asyncio.run`, which would
                # print the traceback on stderr — i.e. onto a live Textual screen.
                pass
            except Exception as exc:  # pylint: disable=broad-except
                if _is_node_cancelled(exc):
                    # The same hard cancel in the shape langgraph gives it when
                    # a node body raises `CancelledError`: still not an error.
                    pass
                else:
                    error_holder.append(exc)
            finally:
                q.put(None)  # sentinel

        def _thread_main() -> None:
            asyncio.run(_run())

        thread = threading.Thread(target=_thread_main, daemon=True)
        thread.start()
        thread_started = True

        while True:
            epoch_at_wait_start = pause_epoch  # snapshot BEFORE the wait
            try:
                event = q.get(timeout=timeout)
            except queue.Empty as exc:
                _sync_pause()
                # Re-wait on a still-open pause, and equally on one that opened
                # and closed inside this wait: `q.get` gives every call a fresh
                # `timeout`, so a pause overlapping the wait would otherwise eat
                # the whole budget and trip the inactivity error moments after
                # the user approved. Only a wait with no pause at all may raise.
                if pause_began is not None or pause_epoch != epoch_at_wait_start:
                    continue
                cancel.set()
                raise TimeoutError(
                    f"LLM inactivity timeout (langchain): no response for {timeout}s. "
                    "Connection closed. You can retry, or use --timeout to increase the limit."
                ) from exc
            _sync_pause()  # sampled before the yield blocks on the UI
            if event is None:
                break
            if _elapsed() > _AGENT_OVERALL_TIMEOUT:
                cancel.set()
                raise TimeoutError(
                    f"Agent execution exceeded {_AGENT_OVERALL_TIMEOUT}s overall timeout"
                )
            yield event
    except GeneratorExit:
        cancel.set()
        cancelled = True
    finally:
        # Detach BEFORE the join, never after: detach cancels every still-pending
        # future, which is the only thing that can unpark an interceptor blocked
        # on one. Joining first would burn the full 5s and return with the agent
        # thread still parked. On the normal path the registry is already empty
        # and this is a no-op.
        if attached and approval_bridge is not None:
            approval_bridge.detach()
        if thread is not None and thread_started:
            thread.join(timeout=5)

    # If the async thread raised an exception but the consumer exited
    # normally (sentinel received), re-raise that error. Skipped when
    # cancelled (GeneratorExit) to avoid masking the exit.
    if error_holder and not cancelled:
        held_exc = error_holder[0]
        _handle_provider_error(held_exc, config.get("backend"), dialed_url(chat_model))
        raise held_exc
