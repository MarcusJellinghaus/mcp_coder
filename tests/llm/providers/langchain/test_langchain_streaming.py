"""Tests for ask_langchain_stream / _ask_text_stream in langchain provider."""

import json
from unittest.mock import MagicMock, patch

import pytest

_MOD_LC = "mcp_coder.llm.providers.langchain"
_TEXT = f"{_MOD_LC}._text"
_ENTRY = f"{_MOD_LC}._entry"


def _make_config(backend: str = "openai") -> dict[str, str | None]:
    return {
        "provider": "langchain",
        "backend": backend,
        "model": "gpt-4o",
        "api_key": None,
        "base_url": None,
        "api_version": None,
    }


def _mock_chunk(content: str | list[object]) -> MagicMock:
    """Create a mock AIMessageChunk with given content."""
    chunk = MagicMock()
    chunk.content = content
    chunk.model_dump.return_value = {"type": "AIMessageChunk", "content": content}
    return chunk


class TestAskLangchainStreamTextYieldsDeltas:
    """ask_langchain_stream yields text_delta events from chat_model.stream()."""

    def test_text_yields_deltas(self) -> None:
        """Each chunk from chat_model.stream() becomes a text_delta event."""
        chunks = [_mock_chunk("Hello"), _mock_chunk(" world")]
        mock_model = MagicMock()
        mock_model.stream.return_value = iter(chunks)

        with (
            patch(f"{_ENTRY}._load_langchain_config", return_value=_make_config()),
            patch(f"{_TEXT}.load_langchain_history", return_value=[]),
            patch(f"{_TEXT}.store_langchain_history"),
            patch(f"{_TEXT}._create_chat_model", return_value=mock_model),
        ):
            from mcp_coder.llm.providers.langchain import ask_langchain_stream

            events = list(ask_langchain_stream("Hi"))

        text_deltas = [e for e in events if e["type"] == "text_delta"]
        assert len(text_deltas) == 2
        assert text_deltas[0]["text"] == "Hello"
        assert text_deltas[1]["text"] == " world"


class TestAskLangchainStreamTextYieldsRawLines:
    """ask_langchain_stream yields raw_line events for each chunk."""

    def test_text_yields_raw_lines(self) -> None:
        """Each chunk yields a raw_line event with JSON serialization."""
        chunks = [_mock_chunk("tok")]
        mock_model = MagicMock()
        mock_model.stream.return_value = iter(chunks)

        with (
            patch(f"{_ENTRY}._load_langchain_config", return_value=_make_config()),
            patch(f"{_TEXT}.load_langchain_history", return_value=[]),
            patch(f"{_TEXT}.store_langchain_history"),
            patch(f"{_TEXT}._create_chat_model", return_value=mock_model),
        ):
            from mcp_coder.llm.providers.langchain import ask_langchain_stream

            events = list(ask_langchain_stream("Hi"))

        raw_lines = [e for e in events if e["type"] == "raw_line"]
        assert len(raw_lines) == 1
        parsed = json.loads(str(raw_lines[0]["line"]))
        assert parsed["content"] == "tok"


class TestAskLangchainStreamTextYieldsDone:
    """ask_langchain_stream yields a done event with session_id."""

    def test_text_yields_done(self, skip_langchain_history_guard: None) -> None:
        """Stream ends with a done event containing the session_id."""
        mock_model = MagicMock()
        mock_model.stream.return_value = iter([_mock_chunk("x")])

        with (
            patch(f"{_ENTRY}._load_langchain_config", return_value=_make_config()),
            patch(f"{_TEXT}.load_langchain_history", return_value=[]),
            patch(f"{_TEXT}.store_langchain_history"),
            patch(f"{_TEXT}._create_chat_model", return_value=mock_model),
        ):
            from mcp_coder.llm.providers.langchain import ask_langchain_stream

            events = list(ask_langchain_stream("Hi", session_id="sess-1"))

        done_events = [e for e in events if e["type"] == "done"]
        assert len(done_events) == 1
        assert done_events[0]["session_id"] == "sess-1"


class TestAskLangchainStreamTextStoresHistory:
    """ask_langchain_stream stores session history after streaming."""

    def test_text_stores_history(self, skip_langchain_history_guard: None) -> None:
        """store_langchain_history is called with correct messages."""
        chunks = [_mock_chunk("answer")]
        mock_model = MagicMock()
        mock_model.stream.return_value = iter(chunks)
        store_mock = MagicMock()

        with (
            patch(f"{_ENTRY}._load_langchain_config", return_value=_make_config()),
            patch(f"{_TEXT}.load_langchain_history", return_value=[]),
            patch(f"{_TEXT}.store_langchain_history", store_mock),
            patch(f"{_TEXT}._create_chat_model", return_value=mock_model),
        ):
            from mcp_coder.llm.providers.langchain import ask_langchain_stream

            list(ask_langchain_stream("q", session_id="sid"))

        store_mock.assert_called_once()
        args = store_mock.call_args[0]
        assert args[0] == "sid"  # session_id
        stored = args[1]
        types = [m["type"] for m in stored]
        assert types == ["human", "ai"]


class TestAskLangchainStreamTextBlockContent:
    """Block-list chunks stream and store their plain text."""

    def test_block_chunks_yield_text_parts_only(
        self, skip_langchain_history_guard: None
    ) -> None:
        """A text block, an empty list and a string give exactly two deltas."""
        chunks = [
            _mock_chunk([{"type": "text", "text": "Hi"}]),
            _mock_chunk([]),
            _mock_chunk(" there"),
        ]
        mock_model = MagicMock()
        mock_model.stream.return_value = iter(chunks)
        store_mock = MagicMock()

        with (
            patch(f"{_ENTRY}._load_langchain_config", return_value=_make_config()),
            patch(f"{_TEXT}.load_langchain_history", return_value=[]),
            patch(f"{_TEXT}.store_langchain_history", store_mock),
            patch(f"{_TEXT}._create_chat_model", return_value=mock_model),
        ):
            from mcp_coder.llm.providers.langchain import ask_langchain_stream

            events = list(ask_langchain_stream("Hi", session_id="sid"))

        deltas = [e["text"] for e in events if e["type"] == "text_delta"]
        assert deltas == ["Hi", " there"]
        stored = store_mock.call_args[0][1]
        assert stored[-1]["type"] == "ai"
        assert stored[-1]["data"]["content"] == "Hi there"


class TestAskLangchainStreamRoutesToText:
    """Without mcp_config, ask_langchain_stream routes to _ask_text_stream."""

    def test_routes_to_text_without_mcp_config(self) -> None:
        """No mcp_config means _ask_text_stream is used (chat_model.stream called)."""
        mock_model = MagicMock()
        mock_model.stream.return_value = iter([_mock_chunk("hi")])

        with (
            patch(f"{_ENTRY}._load_langchain_config", return_value=_make_config()),
            patch(f"{_TEXT}.load_langchain_history", return_value=[]),
            patch(f"{_TEXT}.store_langchain_history"),
            patch(f"{_TEXT}._create_chat_model", return_value=mock_model),
        ):
            from mcp_coder.llm.providers.langchain import ask_langchain_stream

            list(ask_langchain_stream("Hi"))

        mock_model.stream.assert_called_once()


class TestAskLangchainStreamErrorHandling:
    """ask_langchain_stream yields error event on provider errors."""

    def test_error_handling(self) -> None:
        """Provider error yields an error event and re-raises."""
        mock_model = MagicMock()
        mock_model.stream.side_effect = RuntimeError("boom")

        with (
            patch(f"{_ENTRY}._load_langchain_config", return_value=_make_config()),
            patch(f"{_TEXT}.load_langchain_history", return_value=[]),
            patch(f"{_TEXT}.store_langchain_history"),
            patch(f"{_TEXT}._create_chat_model", return_value=mock_model),
        ):
            from mcp_coder.llm.providers.langchain import ask_langchain_stream

            with pytest.raises(RuntimeError, match="boom"):
                list(ask_langchain_stream("Hi"))


def _mock_chunk_with_usage(
    content: str, usage_metadata: dict[str, object] | None
) -> MagicMock:
    """Create a mock AIMessageChunk with content and optional usage_metadata."""
    chunk = MagicMock()
    chunk.content = content
    chunk.usage_metadata = usage_metadata
    chunk.model_dump.return_value = {
        "type": "AIMessageChunk",
        "content": content,
        "usage_metadata": usage_metadata,
    }
    return chunk


class TestAskLangchainStreamTextUsage:
    """_ask_text_stream emits usage in the done event."""

    def test_text_stream_done_event_includes_usage(self) -> None:
        """Last chunk with usage_metadata populates usage in done event."""
        chunks = [
            _mock_chunk_with_usage("Hi", None),
            _mock_chunk_with_usage(
                "",
                {
                    "input_tokens": 120,
                    "output_tokens": 34,
                    "input_token_details": {
                        "cache_read": 40,
                        "cache_creation": 5,
                    },
                },
            ),
        ]
        mock_model = MagicMock()
        mock_model.stream.return_value = iter(chunks)

        with (
            patch(f"{_ENTRY}._load_langchain_config", return_value=_make_config()),
            patch(f"{_TEXT}.load_langchain_history", return_value=[]),
            patch(f"{_TEXT}.store_langchain_history"),
            patch(f"{_TEXT}._create_chat_model", return_value=mock_model),
        ):
            from mcp_coder.llm.providers.langchain import ask_langchain_stream

            events = list(ask_langchain_stream("Hi"))

        done_events = [e for e in events if e["type"] == "done"]
        assert len(done_events) == 1
        assert done_events[0]["usage"] == {
            "input_tokens": 120,
            "output_tokens": 34,
            "cache_read_input_tokens": 40,
            "cache_creation_input_tokens": 5,
        }

    def test_text_stream_done_event_no_usage_metadata(self) -> None:
        """Chunks without usage_metadata yield empty usage dict in done event."""
        chunks = [_mock_chunk_with_usage("a", None), _mock_chunk_with_usage("b", None)]
        mock_model = MagicMock()
        mock_model.stream.return_value = iter(chunks)

        with (
            patch(f"{_ENTRY}._load_langchain_config", return_value=_make_config()),
            patch(f"{_TEXT}.load_langchain_history", return_value=[]),
            patch(f"{_TEXT}.store_langchain_history"),
            patch(f"{_TEXT}._create_chat_model", return_value=mock_model),
        ):
            from mcp_coder.llm.providers.langchain import ask_langchain_stream

            events = list(ask_langchain_stream("Hi"))

        done_events = [e for e in events if e["type"] == "done"]
        assert len(done_events) == 1
        assert done_events[0]["usage"] == {}

    def test_text_stream_usage_on_middle_chunk(self) -> None:
        """Usage on a middle chunk is still extracted (regression: last-wins)."""
        chunks = [
            _mock_chunk_with_usage("start", None),
            _mock_chunk_with_usage(
                "mid",
                {
                    "input_tokens": 80,
                    "output_tokens": 10,
                    "input_token_details": {"cache_read": 20},
                },
            ),
            _mock_chunk_with_usage("end", None),
        ]
        mock_model = MagicMock()
        mock_model.stream.return_value = iter(chunks)

        with (
            patch(f"{_ENTRY}._load_langchain_config", return_value=_make_config()),
            patch(f"{_TEXT}.load_langchain_history", return_value=[]),
            patch(f"{_TEXT}.store_langchain_history"),
            patch(f"{_TEXT}._create_chat_model", return_value=mock_model),
        ):
            from mcp_coder.llm.providers.langchain import ask_langchain_stream

            events = list(ask_langchain_stream("Hi"))

        done_events = [e for e in events if e["type"] == "done"]
        assert len(done_events) == 1
        assert done_events[0]["usage"] == {
            "input_tokens": 80,
            "output_tokens": 10,
            "cache_read_input_tokens": 20,
        }


class TestAskTextStreamUsageFlowsToRawResponse:
    """_ask_text_stream → ResponseAssembler → LLMResponseDict carries all 4 fields."""

    def test_ask_text_stream_usage_flows_to_raw_response(self) -> None:
        """All 4 usage fields flow from done event into raw_response['usage']."""
        from mcp_coder.llm.types import ResponseAssembler

        chunks = [
            _mock_chunk_with_usage("Hello", None),
            _mock_chunk_with_usage(
                "",
                {
                    "input_tokens": 900,
                    "output_tokens": 150,
                    "input_token_details": {
                        "cache_read": 300,
                        "cache_creation": 25,
                    },
                },
            ),
        ]
        mock_model = MagicMock()
        mock_model.stream.return_value = iter(chunks)

        with (
            patch(f"{_ENTRY}._load_langchain_config", return_value=_make_config()),
            patch(f"{_TEXT}.load_langchain_history", return_value=[]),
            patch(f"{_TEXT}.store_langchain_history"),
            patch(f"{_TEXT}._create_chat_model", return_value=mock_model),
        ):
            from mcp_coder.llm.providers.langchain import ask_langchain_stream

            assembler = ResponseAssembler(provider="langchain")
            for event in ask_langchain_stream("Hi"):
                assembler.add(event)
            result = assembler.result()

        assert result["raw_response"]["usage"] == {
            "input_tokens": 900,
            "output_tokens": 150,
            "cache_read_input_tokens": 300,
            "cache_creation_input_tokens": 25,
        }
