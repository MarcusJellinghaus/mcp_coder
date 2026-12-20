"""Tests for inactivity timeout in _ask_text_stream chunk loop."""

from collections.abc import Iterator
from unittest.mock import MagicMock, patch

import pytest

_MOD_LC = "mcp_coder.llm.providers.langchain"
_TEXT = f"{_MOD_LC}._text"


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


class TestTextStreamInactivityTimeout:
    """Inactivity timeout between chunks in _ask_text_stream."""

    def test_text_stream_inactivity_timeout(self) -> None:
        """Mock model yields one chunk then blocks; TimeoutError raised."""

        # The timeout is checked only when the next chunk arrives, so
        # advancing a fake clock between chunks is equivalent to sleeping.
        clock = [0.0]
        fake_time = MagicMock()
        fake_time.time.side_effect = lambda: clock[0]

        def _slow_stream(messages: object) -> Iterator[MagicMock]:
            yield _mock_chunk("first")
            clock[0] += 2  # exceeds timeout=1
            yield _mock_chunk("second")

        mock_model = MagicMock()
        mock_model.stream.side_effect = _slow_stream

        with (
            patch(f"{_TEXT}.load_langchain_history", return_value=[]),
            patch(f"{_TEXT}.store_langchain_history"),
            patch(f"{_TEXT}._create_chat_model", return_value=mock_model),
            patch(f"{_TEXT}.time", fake_time),
        ):
            from mcp_coder.llm.providers.langchain._text import _ask_text_stream

            with pytest.raises(
                TimeoutError,
                match=r"LLM inactivity timeout \(langchain\): no output for 1s\. Stream stalled\.",
            ):
                list(
                    _ask_text_stream(
                        question="Hi",
                        config=_make_config(),
                        backend="openai",
                        session_id="s1",
                        timeout=1,
                    )
                )

    def test_text_stream_active_no_timeout(self) -> None:
        """Model yields 3 chunks with no delay; all events received, no error."""
        chunks = [_mock_chunk("a"), _mock_chunk("b"), _mock_chunk("c")]
        mock_model = MagicMock()
        mock_model.stream.return_value = iter(chunks)

        with (
            patch(f"{_TEXT}.load_langchain_history", return_value=[]),
            patch(f"{_TEXT}.store_langchain_history"),
            patch(f"{_TEXT}._create_chat_model", return_value=mock_model),
        ):
            from mcp_coder.llm.providers.langchain._text import _ask_text_stream

            events = list(
                _ask_text_stream(
                    question="Hi",
                    config=_make_config(),
                    backend="openai",
                    session_id="s1",
                    timeout=2,
                )
            )

        text_deltas = [e for e in events if e["type"] == "text_delta"]
        assert len(text_deltas) == 3
        assert text_deltas[0]["text"] == "a"
        assert text_deltas[1]["text"] == "b"
        assert text_deltas[2]["text"] == "c"

        done_events = [e for e in events if e["type"] == "done"]
        assert len(done_events) == 1
