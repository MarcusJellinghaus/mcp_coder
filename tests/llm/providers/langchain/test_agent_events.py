"""Tests for EventTranslator: langgraph events to StreamEvents."""

from collections.abc import Iterator
from typing import Any

import pytest

from mcp_coder.llm.providers.langchain._agent_events import EventTranslator


class _Chunk:
    """Stand-in for an ``AIMessageChunk``: only ``content`` is read."""

    def __init__(self, content: Any) -> None:
        self.content = content


class _ToolOutput:
    """Stand-in for a ``ToolMessage`` with the attributes the translator reads."""

    def __init__(
        self,
        content: Any,
        *,
        status: str = "success",
        tool_call_id: str | None = None,
        artifact: Any = None,
    ) -> None:
        self.content = content
        self.status = status
        self.tool_call_id = tool_call_id
        self.artifact = artifact


class _Usage:
    """Stand-in for an ``AIMessage`` carrying ``usage_metadata``."""

    def __init__(self, input_tokens: int, output_tokens: int) -> None:
        self.usage_metadata = {
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
        }


class _FailingContent(list[Any]):
    """Content list that yields one text block, then raises."""

    def __iter__(self) -> Iterator[Any]:
        yield {"type": "text", "text": "a"}
        raise RuntimeError("block failed")


def _stream(content: Any) -> dict[str, Any]:
    return {"event": "on_chat_model_stream", "data": {"chunk": _Chunk(content)}}


def _all(translator: EventTranslator, event: dict[str, Any]) -> list[Any]:
    return list(translator.translate(event))


class TestTextDeltas:
    """on_chat_model_stream → text_delta events."""

    def test_string_chunk(self) -> None:
        tr = EventTranslator()
        assert _all(tr, _stream("Hello")) == [{"type": "text_delta", "text": "Hello"}]
        assert tr.text == "Hello"

    def test_block_list_chunk(self) -> None:
        tr = EventTranslator()
        content = [
            {"type": "text", "text": "a"},
            {"type": "thinking", "thinking": "x"},
            {"type": "text", "text": "b"},
        ]
        assert _all(tr, _stream(content)) == [
            {"type": "text_delta", "text": "a"},
            {"type": "text_delta", "text": "b"},
        ]
        assert tr.text == "ab"

    def test_mixed_list_chunk(self) -> None:
        tr = EventTranslator()
        out = _all(tr, _stream(["a", {"type": "text", "text": "b"}]))
        assert [e["text"] for e in out] == ["a", "b"]
        assert tr.text == "ab"

    def test_empty_string_yields_nothing(self) -> None:
        tr = EventTranslator()
        assert _all(tr, _stream("")) == []
        assert tr.text == ""

    def test_text_accumulates_across_events(self) -> None:
        tr = EventTranslator()
        _all(tr, _stream("Hel"))
        _all(tr, _stream("lo"))
        assert tr.text == "Hello"

    def test_translate_is_lazy(self) -> None:
        tr = EventTranslator()
        gen = tr.translate(_stream(_FailingContent()))
        assert next(gen) == {"type": "text_delta", "text": "a"}
        with pytest.raises(RuntimeError, match="block failed"):
            next(gen)


class TestToolEvents:
    """on_tool_start / on_tool_end → tool_use_start / tool_result."""

    def test_tool_start(self) -> None:
        event = {
            "event": "on_tool_start",
            "data": {"input": {"q": 1}},
            "run_id": "run-1",
            "name": "search",
        }
        assert _all(EventTranslator(), event) == [
            {
                "type": "tool_use_start",
                "name": "search",
                "args": {"q": 1},
                "tool_call_id": "run-1",
                "tool_run_id": "run-1",
            }
        ]

    def test_tool_end_success(self) -> None:
        event = {
            "event": "on_tool_end",
            "data": {"output": _ToolOutput("ok", tool_call_id="tc1")},
            "run_id": "run-1",
            "name": "search",
        }
        assert _all(EventTranslator(), event) == [
            {
                "type": "tool_result",
                "name": "search",
                "output": "ok",
                "tool_call_id": "tc1",
                "tool_run_id": "run-1",
                "is_error": False,
            }
        ]

    def test_tool_end_error_status(self) -> None:
        event = {
            "event": "on_tool_end",
            "data": {"output": _ToolOutput("boom", status="error")},
            "run_id": "run-1",
            "name": "search",
        }
        (out,) = _all(EventTranslator(), event)
        assert out["is_error"] is True
        assert out["output"] == "boom"

    def test_tool_call_id_falls_back_to_run_id(self) -> None:
        event = {
            "event": "on_tool_end",
            "data": {"output": _ToolOutput("ok")},
            "run_id": "run-7",
            "name": "search",
        }
        (out,) = _all(EventTranslator(), event)
        assert out["tool_call_id"] == "run-7"
        assert out["tool_run_id"] == "run-7"

    def test_structured_content_comes_first(self) -> None:
        output = _ToolOutput(
            "text content", artifact={"structured_content": {"k": [1, 2]}}
        )
        event = {"event": "on_tool_end", "data": {"output": output}, "run_id": "r"}
        (out,) = _all(EventTranslator(), event)
        assert out["output"] == '{"k": [1, 2]}'

    def test_content_blocks_joined_with_newline(self) -> None:
        output = _ToolOutput(
            [
                {"type": "text", "text": "one"},
                {"type": "image", "data": "x"},
                {"type": "text", "text": "two"},
            ]
        )
        event = {"event": "on_tool_end", "data": {"output": output}, "run_id": "r"}
        (out,) = _all(EventTranslator(), event)
        assert out["output"] == "one\ntwo"

    def test_plain_output_uses_str(self) -> None:
        event = {"event": "on_tool_end", "data": {"output": 42}, "run_id": "r"}
        (out,) = _all(EventTranslator(), event)
        assert out["output"] == "42"


class TestUsage:
    """on_chat_model_end → summed usage."""

    def test_usage_summed_over_two_events(self) -> None:
        tr = EventTranslator()
        for msg in (_Usage(10, 2), _Usage(5, 3)):
            assert (
                _all(tr, {"event": "on_chat_model_end", "data": {"output": msg}}) == []
            )
        assert tr.usage["input_tokens"] == 15
        assert tr.usage["output_tokens"] == 5


class TestChainEnd:
    """Root on_chain_end → final_messages and terminal_seen."""

    @staticmethod
    def _start(tr: EventTranslator, run_id: str = "root") -> None:
        _all(tr, {"event": "on_chain_start", "run_id": run_id})

    def test_root_chain_end_with_messages(self) -> None:
        tr = EventTranslator()
        self._start(tr)
        event = {
            "event": "on_chain_end",
            "run_id": "root",
            "data": {"output": {"messages": ("m1", "m2")}},
        }
        assert _all(tr, event) == []
        assert tr.terminal_seen is True
        assert tr.final_messages == ["m1", "m2"]

    def test_child_chain_end_ignored(self) -> None:
        tr = EventTranslator()
        self._start(tr)
        self._start(tr, "child")
        _all(
            tr,
            {
                "event": "on_chain_end",
                "run_id": "child",
                "data": {"output": {"messages": ["m"]}},
            },
        )
        assert tr.terminal_seen is False
        assert tr.final_messages is None

    def test_root_chain_end_without_messages(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        tr = EventTranslator()
        self._start(tr)
        with caplog.at_level("WARNING"):
            _all(
                tr,
                {"event": "on_chain_end", "run_id": "root", "data": {"output": {}}},
            )
        assert tr.terminal_seen is True
        assert tr.final_messages is None
        assert "Terminal graph event carried no 'messages'" in caplog.text

    def test_chain_end_before_any_start_ignored(self) -> None:
        tr = EventTranslator()
        _all(
            tr,
            {
                "event": "on_chain_end",
                "run_id": "root",
                "data": {"output": {"messages": ["m"]}},
            },
        )
        assert tr.terminal_seen is False
