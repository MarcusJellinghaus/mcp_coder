"""Tests for ask_langchain_stream / _ask_agent_stream (agent mode) in langchain provider."""

import asyncio
import threading
from collections.abc import AsyncIterator, Generator
from contextlib import AbstractContextManager, contextmanager
from unittest.mock import MagicMock, patch

import pytest

_MOD_LC = "mcp_coder.llm.providers.langchain"
_TEXT = f"{_MOD_LC}._text"
_AGENT_MODE = f"{_MOD_LC}._agent_mode"
_ENTRY = f"{_MOD_LC}._entry"


class _RaisingAsyncIter:
    """Async iterator that raises on first __anext__ call."""

    def __init__(self, exc: BaseException) -> None:
        self._exc = exc

    def __aiter__(self) -> "_RaisingAsyncIter":
        return self

    async def __anext__(self) -> dict[str, object]:
        raise self._exc


def _make_config(backend: str = "openai") -> dict[str, str | None]:
    return {
        "provider": "langchain",
        "backend": backend,
        "model": "gpt-4o",
        "api_key": None,
        "base_url": None,
        "api_version": None,
    }


def _mock_chunk(content: str) -> MagicMock:
    """Create a mock AIMessageChunk with given content."""
    chunk = MagicMock()
    chunk.content = content
    chunk.model_dump.return_value = {"type": "AIMessageChunk", "content": content}
    return chunk


# --- Helpers for agent stream tests ---


async def _mock_agent_stream_events(
    events: list[dict[str, object]],
) -> AsyncIterator[dict[str, object]]:
    """Create an async generator yielding predetermined StreamEvent dicts."""
    for evt in events:
        yield evt


def _patch_ask_agent_stream(
    stream_events: list[dict[str, object]],
) -> AbstractContextManager[None]:
    """Return a context manager that patches all deps for _ask_agent_stream."""

    async def _fake_run_agent_stream(
        **kwargs: object,
    ) -> AsyncIterator[dict[str, object]]:
        async for evt in _mock_agent_stream_events(stream_events):
            yield evt

    @contextmanager
    def _cm() -> Generator[None, None, None]:
        with (
            patch(f"{_ENTRY}._load_langchain_config", return_value=_make_config()),
            patch(f"{_AGENT_MODE}.load_langchain_history", return_value=[]),
            patch(f"{_AGENT_MODE}._create_chat_model", return_value=MagicMock()),
            patch(
                f"{_MOD_LC}.agent._check_agent_dependencies",
            ),
            patch(
                f"{_MOD_LC}.agent.run_agent_stream",
                side_effect=_fake_run_agent_stream,
            ),
        ):
            yield

    return _cm()


class TestAskLangchainStreamAgentReal:
    """Agent mode streams real events via thread+queue bridge."""

    def test_agent_streams_text_deltas(self) -> None:
        """Agent mode yields text_delta events from run_agent_stream."""
        stream_events: list[dict[str, object]] = [
            {"type": "text_delta", "text": "Hello"},
            {"type": "text_delta", "text": " world"},
        ]
        with _patch_ask_agent_stream(stream_events):
            from mcp_coder.llm.providers.langchain import ask_langchain_stream

            events = list(ask_langchain_stream("Hi", mcp_config="/tmp/mcp.json"))

        text_deltas = [e for e in events if e["type"] == "text_delta"]
        assert len(text_deltas) == 2
        assert text_deltas[0]["text"] == "Hello"
        assert text_deltas[1]["text"] == " world"

    def test_agent_streams_tool_events(self) -> None:
        """Agent mode yields tool_use_start and tool_result events."""
        stream_events: list[dict[str, object]] = [
            {
                "type": "tool_use_start",
                "name": "search",
                "args": '{"q": "test"}',
                "tool_call_id": "tc-1",
            },
            {
                "type": "tool_result",
                "name": "search",
                "output": "found it",
                "tool_call_id": "tc-1",
            },
        ]
        with _patch_ask_agent_stream(stream_events):
            from mcp_coder.llm.providers.langchain import ask_langchain_stream

            events = list(ask_langchain_stream("Hi", mcp_config="/tmp/mcp.json"))

        tool_starts = [e for e in events if e["type"] == "tool_use_start"]
        assert len(tool_starts) == 1
        assert tool_starts[0]["tool_call_id"] == "tc-1"

        tool_results = [e for e in events if e["type"] == "tool_result"]
        assert len(tool_results) == 1
        assert tool_results[0]["tool_call_id"] == "tc-1"

    def test_agent_streams_raw_lines(self) -> None:
        """Agent mode yields raw_line events."""
        stream_events: list[dict[str, object]] = [
            {"type": "raw_line", "line": '{"event": "on_chat_model_stream"}'},
        ]
        with _patch_ask_agent_stream(stream_events):
            from mcp_coder.llm.providers.langchain import ask_langchain_stream

            events = list(ask_langchain_stream("Hi", mcp_config="/tmp/mcp.json"))

        raw_lines = [e for e in events if e["type"] == "raw_line"]
        assert len(raw_lines) == 1

    def test_agent_streams_done_event(self, skip_langchain_history_guard: None) -> None:
        """Agent mode ends with done event."""
        stream_events: list[dict[str, object]] = [
            {"type": "text_delta", "text": "Hi"},
            {"type": "done", "session_id": "s1"},
        ]
        with _patch_ask_agent_stream(stream_events):
            from mcp_coder.llm.providers.langchain import ask_langchain_stream

            events = list(
                ask_langchain_stream("Hi", session_id="s1", mcp_config="/tmp/mcp.json")
            )

        done_events = [e for e in events if e["type"] == "done"]
        assert len(done_events) == 1
        assert done_events[0]["session_id"] == "s1"

    def test_agent_error_propagation(self) -> None:
        """Errors from run_agent_stream propagate to caller."""

        def _error_stream(
            **kwargs: object,
        ) -> _RaisingAsyncIter:
            return _RaisingAsyncIter(RuntimeError("agent boom"))

        with (
            patch(f"{_ENTRY}._load_langchain_config", return_value=_make_config()),
            patch(f"{_AGENT_MODE}.load_langchain_history", return_value=[]),
            patch(f"{_AGENT_MODE}._create_chat_model", return_value=MagicMock()),
            patch(f"{_MOD_LC}.agent._check_agent_dependencies"),
            patch(
                f"{_MOD_LC}.agent.run_agent_stream",
                side_effect=_error_stream,
            ),
        ):
            from mcp_coder.llm.providers.langchain import ask_langchain_stream

            with pytest.raises(RuntimeError, match="agent boom"):
                list(ask_langchain_stream("Hi", mcp_config="/tmp/mcp.json"))


class TestAskLangchainStreamAgentNodeCancelled:
    """A langgraph ``NodeCancelledError`` is a hard cancel, not a failed turn."""

    def test_node_cancelled_is_not_an_error(self) -> None:
        """The event before the cancel is yielded; nothing is raised or reported."""
        from tests.llm.providers.langchain.approval_harness import (
            require_real_langchain,
        )

        require_real_langchain("langgraph")
        import langgraph.errors

        node_cancelled = getattr(langgraph.errors, "NodeCancelledError", None)
        if node_cancelled is None:
            pytest.skip("langgraph.errors has no NodeCancelledError")

        async def _cancelled_stream(
            **kwargs: object,
        ) -> AsyncIterator[dict[str, object]]:
            yield {"type": "text_delta", "text": "before"}
            raise node_cancelled("node cancelled")

        with (
            patch(f"{_ENTRY}._load_langchain_config", return_value=_make_config()),
            patch(f"{_AGENT_MODE}.load_langchain_history", return_value=[]),
            patch(f"{_AGENT_MODE}._create_chat_model", return_value=MagicMock()),
            patch(f"{_MOD_LC}.agent._check_agent_dependencies"),
            patch(
                f"{_MOD_LC}.agent.run_agent_stream",
                side_effect=_cancelled_stream,
            ),
            patch(f"{_AGENT_MODE}._handle_provider_error") as mock_handle,
        ):
            from mcp_coder.llm.providers.langchain import ask_langchain_stream

            events = list(ask_langchain_stream("Hi", mcp_config="/tmp/mcp.json"))

        assert events == [{"type": "text_delta", "text": "before"}]
        mock_handle.assert_not_called()


class TestAskLangchainStreamAgentAuthError:
    """Auth errors from agent thread are transformed to LLMAuthError."""

    def test_auth_error_transformed_to_llm_auth_error(self) -> None:
        """AuthenticationError from agent is re-raised as LLMAuthError."""
        try:
            import anthropic
        except ImportError:
            pytest.skip("anthropic not installed")

        def _auth_error_stream(
            **kwargs: object,
        ) -> _RaisingAsyncIter:
            return _RaisingAsyncIter(
                anthropic.AuthenticationError(
                    message="invalid api key",
                    response=MagicMock(status_code=401),
                    body=None,
                )
            )

        from mcp_coder.llm.providers.langchain._exceptions import LLMAuthError

        with (
            patch(
                f"{_ENTRY}._load_langchain_config",
                return_value=_make_config("anthropic"),
            ),
            patch(f"{_AGENT_MODE}.load_langchain_history", return_value=[]),
            patch(f"{_AGENT_MODE}._create_chat_model", return_value=MagicMock()),
            patch(f"{_MOD_LC}.agent._check_agent_dependencies"),
            patch(
                f"{_MOD_LC}.agent.run_agent_stream",
                side_effect=_auth_error_stream,
            ),
        ):
            from mcp_coder.llm.providers.langchain import ask_langchain_stream

            with pytest.raises(LLMAuthError, match="Authentication"):
                list(ask_langchain_stream("Hi", mcp_config="/tmp/mcp.json"))


class TestAskLangchainStreamAgentTimeouts:
    """Timeout and cancellation behavior for agent streaming."""

    def test_no_progress_timeout_raises(self) -> None:
        """If agent produces no events for timeout seconds, TimeoutError raised."""

        async def _blocking_stream(
            **kwargs: object,
        ) -> AsyncIterator[dict[str, object]]:
            # Block until the consumer cancels, so the worker thread ends
            # as soon as the timeout fires instead of running into the join.
            cancel_evt: threading.Event | None = kwargs.get("cancel_event")  # type: ignore[assignment]
            while cancel_evt is None or not cancel_evt.is_set():
                await asyncio.sleep(0.01)
            # Never true at runtime; the yield keeps this an async generator.
            if cancel_evt is None or not cancel_evt.is_set():
                yield {}

        with (
            patch(f"{_ENTRY}._load_langchain_config", return_value=_make_config()),
            patch(f"{_AGENT_MODE}.load_langchain_history", return_value=[]),
            patch(f"{_AGENT_MODE}._create_chat_model", return_value=MagicMock()),
            patch(f"{_MOD_LC}.agent._check_agent_dependencies"),
            patch(
                f"{_MOD_LC}.agent.run_agent_stream",
                side_effect=_blocking_stream,
            ),
        ):
            from mcp_coder.llm.providers.langchain import ask_langchain_stream

            with pytest.raises(TimeoutError, match="no response for"):
                # Pass a very short timeout so the test completes quickly
                list(ask_langchain_stream("Hi", mcp_config="/tmp/mcp.json", timeout=1))

    def test_overall_timeout_raises(self) -> None:
        """If total time exceeds OVERALL_TIMEOUT, TimeoutError raised."""

        async def _slow_stream(**kwargs: object) -> AsyncIterator[dict[str, object]]:
            cancel_evt: threading.Event | None = kwargs.get("cancel_event")  # type: ignore[assignment]
            for i in range(20):
                await asyncio.sleep(0.2)
                if cancel_evt is not None and cancel_evt.is_set():
                    return
                yield {"type": "text_delta", "text": f"chunk{i}"}

        with (
            patch(f"{_ENTRY}._load_langchain_config", return_value=_make_config()),
            patch(f"{_AGENT_MODE}.load_langchain_history", return_value=[]),
            patch(f"{_AGENT_MODE}._create_chat_model", return_value=MagicMock()),
            patch(f"{_MOD_LC}.agent._check_agent_dependencies"),
            patch(
                f"{_MOD_LC}.agent.run_agent_stream",
                side_effect=_slow_stream,
            ),
            patch(f"{_AGENT_MODE}._AGENT_OVERALL_TIMEOUT", 0.5),
        ):
            from mcp_coder.llm.providers.langchain import ask_langchain_stream

            with pytest.raises(TimeoutError, match="overall timeout"):
                # Use a long per-event timeout so overall timeout triggers first
                list(ask_langchain_stream("Hi", mcp_config="/tmp/mcp.json", timeout=5))

    def test_generator_exit_sets_cancel(self) -> None:
        """When consumer stops iterating, cancel_event is set."""
        cancel_was_set = threading.Event()

        async def _many_events_stream(
            **kwargs: object,
        ) -> AsyncIterator[dict[str, object]]:
            cancel_evt: threading.Event | None = kwargs.get("cancel_event")  # type: ignore[assignment]
            for i in range(100):
                if cancel_evt and cancel_evt.is_set():
                    cancel_was_set.set()
                    break
                yield {"type": "text_delta", "text": f"chunk{i}"}
                await asyncio.sleep(0.05)

        with (
            patch(f"{_ENTRY}._load_langchain_config", return_value=_make_config()),
            patch(f"{_AGENT_MODE}.load_langchain_history", return_value=[]),
            patch(f"{_AGENT_MODE}._create_chat_model", return_value=MagicMock()),
            patch(f"{_MOD_LC}.agent._check_agent_dependencies"),
            patch(
                f"{_MOD_LC}.agent.run_agent_stream",
                side_effect=_many_events_stream,
            ),
        ):
            from mcp_coder.llm.providers.langchain import ask_langchain_stream

            gen = ask_langchain_stream("Hi", mcp_config="/tmp/mcp.json")
            # Consume only first event, then close the generator
            first = next(gen)
            assert first["type"] == "text_delta"
            gen.close()  # type: ignore[attr-defined]

            # Give the background thread a moment to notice the cancel
            cancel_was_set.wait(timeout=2)
            assert cancel_was_set.is_set()


class TestAskLangchainStreamToolsPassthrough:
    """ask_langchain_stream passes tools parameter to _ask_agent_stream → run_agent_stream."""

    def test_tools_forwarded_to_run_agent_stream(self) -> None:
        """When tools kwarg is provided, it reaches run_agent_stream."""
        captured_kwargs: dict[str, object] = {}

        async def _capturing_stream(
            **kwargs: object,
        ) -> AsyncIterator[dict[str, object]]:
            captured_kwargs.update(kwargs)
            yield {"type": "done", "session_id": "s1"}

        mock_tool = MagicMock()
        mock_tool.name = "my_tool"

        with (
            patch(f"{_ENTRY}._load_langchain_config", return_value=_make_config()),
            patch(f"{_AGENT_MODE}.load_langchain_history", return_value=[]),
            patch(f"{_AGENT_MODE}._create_chat_model", return_value=MagicMock()),
            patch(f"{_MOD_LC}.agent._check_agent_dependencies"),
            patch(
                f"{_MOD_LC}.agent.run_agent_stream",
                side_effect=_capturing_stream,
            ),
        ):
            from mcp_coder.llm.providers.langchain import ask_langchain_stream

            list(
                ask_langchain_stream(
                    "Hi", mcp_config="/tmp/mcp.json", tools=[mock_tool]
                )
            )

        assert "tools" in captured_kwargs
        assert captured_kwargs["tools"] == [mock_tool]

    def test_tools_none_by_default(self) -> None:
        """When tools kwarg is omitted, run_agent_stream receives tools=None."""
        captured_kwargs: dict[str, object] = {}

        async def _capturing_stream(
            **kwargs: object,
        ) -> AsyncIterator[dict[str, object]]:
            captured_kwargs.update(kwargs)
            yield {"type": "done", "session_id": "s1"}

        with (
            patch(f"{_ENTRY}._load_langchain_config", return_value=_make_config()),
            patch(f"{_AGENT_MODE}.load_langchain_history", return_value=[]),
            patch(f"{_AGENT_MODE}._create_chat_model", return_value=MagicMock()),
            patch(f"{_MOD_LC}.agent._check_agent_dependencies"),
            patch(
                f"{_MOD_LC}.agent.run_agent_stream",
                side_effect=_capturing_stream,
            ),
        ):
            from mcp_coder.llm.providers.langchain import ask_langchain_stream

            list(ask_langchain_stream("Hi", mcp_config="/tmp/mcp.json"))

        assert "tools" in captured_kwargs
        assert captured_kwargs["tools"] is None

    def test_tools_not_passed_to_text_mode(self) -> None:
        """In text mode (no mcp_config), tools param doesn't cause errors."""
        mock_model = MagicMock()
        mock_model.stream.return_value = iter([_mock_chunk("hi")])

        with (
            patch(f"{_ENTRY}._load_langchain_config", return_value=_make_config()),
            patch(f"{_TEXT}.load_langchain_history", return_value=[]),
            patch(f"{_TEXT}.store_langchain_history"),
            patch(f"{_TEXT}._create_chat_model", return_value=mock_model),
        ):
            from mcp_coder.llm.providers.langchain import ask_langchain_stream

            events = list(ask_langchain_stream("Hi", tools=[MagicMock()]))

        # Should still work fine — text mode ignores tools
        text_deltas = [e for e in events if e["type"] == "text_delta"]
        assert len(text_deltas) == 1
