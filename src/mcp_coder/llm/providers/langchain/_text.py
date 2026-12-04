"""Text-only request path of the LangChain provider."""

from __future__ import annotations

import json
import time
from collections.abc import Iterator
from datetime import datetime
from typing import Any

from mcp_coder.llm.storage.session_storage import (
    load_langchain_history,
    store_langchain_history,
)
from mcp_coder.llm.types import LLM_RESPONSE_VERSION, LLMResponseDict, StreamEvent

from ._config_diagnostics import dialed_url
from ._errors_404 import _format_404_hint, _is_404_error
from ._messages import assemble_messages, serialize_messages
from ._setup import _create_chat_model, _handle_provider_error
from ._usage import _extract_usage


def _ask_text(
    question: str,
    config: dict[str, str | None],
    backend: str | None,
    session_id: str,
    timeout: int,
    system_messages: list[Any] | None = None,
) -> LLMResponseDict:
    """Text-only backend dispatch using unified chat model factory.

    Args:
        question: The user's prompt text.
        config: LangChain configuration dict.
        backend: Backend name ("openai", "gemini", "anthropic").
        session_id: Session ID for conversation history.
        timeout: Request timeout in seconds.
        system_messages: Optional list of system messages to prepend.

    Returns:
        LLMResponseDict with the model's text response.

    Raises:
        ValueError: If the model is not found on the configured backend.
    """  # Also raises LLMAuthError / LLMConnectionError via _handle_provider_error.
    history = load_langchain_history(session_id)
    lc_messages = assemble_messages(system_messages, history, question)

    chat_model = _create_chat_model(config, timeout=timeout)

    try:
        ai_msg = chat_model.invoke(lc_messages)
    except Exception as exc:
        _handle_provider_error(exc, backend, dialed_url(chat_model))
        if _is_404_error(exc):
            raise ValueError(_format_404_hint(config)) from exc
        raise

    text = ai_msg.content if isinstance(ai_msg.content, str) else str(ai_msg.content)

    raw: dict[str, object] = {
        "backend": backend,
        "model": config.get("model", ""),
        "response_content": text,
        "usage": _extract_usage(ai_msg),
    }

    store_langchain_history(session_id, serialize_messages(lc_messages + [ai_msg]))

    return LLMResponseDict(
        version=LLM_RESPONSE_VERSION,
        timestamp=datetime.now().isoformat(),
        text=text,
        session_id=session_id,
        provider="langchain",
        raw_response=raw,
    )


def _ask_text_stream(
    question: str,
    config: dict[str, str | None],
    backend: str | None,
    session_id: str,
    timeout: int,
    system_messages: list[Any] | None = None,
) -> Iterator[StreamEvent]:
    """Stream text-only responses using chat_model.stream().

    Yields:
        raw_line events for each chunk (JSON serialization),
        text_delta events for each chunk, then done event.

    Raises:
        ValueError: If the model is not found (404/NOT_FOUND in error).
        TimeoutError: If no LLM output is received within the timeout period.
    """
    from langchain_core.messages import AIMessage

    history = load_langchain_history(session_id)
    lc_messages = assemble_messages(system_messages, history, question)

    chat_model = _create_chat_model(config, timeout=timeout)

    try:
        all_text_parts: list[str] = []
        last_chunk_with_usage: Any = None
        last_activity = time.time()
        for chunk in chat_model.stream(lc_messages):
            if time.time() - last_activity > timeout:
                raise TimeoutError(
                    f"LLM inactivity timeout (langchain): no output for {timeout}s. "
                    "Stream stalled. You can retry, or use --timeout to increase the limit."
                )
            last_activity = time.time()
            if getattr(chunk, "usage_metadata", None):
                last_chunk_with_usage = chunk
            chunk_dict = (
                chunk.model_dump() if hasattr(chunk, "model_dump") else chunk.dict()
            )
            yield {"type": "raw_line", "line": json.dumps(chunk_dict)}
            content = (
                chunk.content if isinstance(chunk.content, str) else str(chunk.content)
            )
            yield {"type": "text_delta", "text": content}
            all_text_parts.append(content)

        # Store history with the complete AI response
        full_text = "".join(all_text_parts)
        ai_msg = AIMessage(content=full_text)
        store_langchain_history(session_id, serialize_messages(lc_messages + [ai_msg]))

        usage = _extract_usage(last_chunk_with_usage) if last_chunk_with_usage else {}
        yield {"type": "done", "session_id": session_id, "usage": usage}
    except TimeoutError:
        raise
    except Exception as exc:
        _handle_provider_error(exc, backend, dialed_url(chat_model))
        # Handle 404/model-not-found errors (mirrors _ask_text() path)
        if _is_404_error(exc):
            hint = _format_404_hint(config)
            yield {"type": "error", "message": hint}
            raise ValueError(hint) from exc
        yield {"type": "error", "message": str(exc)}
        raise
