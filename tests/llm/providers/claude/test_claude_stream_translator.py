"""Tests for the Claude stream-json → StreamEvent translator."""

from typing import Any, cast

from mcp_coder.llm.providers.claude.claude_mcp_guard import StreamMessage
from mcp_coder.llm.providers.claude.claude_stream_translator import (
    ClaudeEventTranslator,
    tool_result_text,
)
from mcp_coder.llm.types import StreamEvent


def _msg(data: dict[str, Any]) -> StreamMessage:
    return cast(StreamMessage, data)


def _tool_use(tool_id: str, name: str, args: dict[str, Any]) -> StreamMessage:
    return _msg(
        {
            "type": "assistant",
            "message": {
                "content": [
                    {"type": "tool_use", "id": tool_id, "name": name, "input": args}
                ]
            },
        }
    )


def _user(blocks: list[dict[str, Any]]) -> StreamMessage:
    return _msg({"type": "user", "message": {"role": "user", "content": blocks}})


def _result_block(tool_id: str, content: object, **extra: Any) -> dict[str, Any]:
    return {"type": "tool_result", "tool_use_id": tool_id, "content": content, **extra}


def _translate(
    translator: ClaudeEventTranslator, msg: StreamMessage
) -> list[StreamEvent]:
    return list(translator.translate(msg))


class TestToolResultText:
    """Plain-text conversion of tool_result content."""

    def test_none_is_empty(self) -> None:
        assert tool_result_text(None) == ""

    def test_string_content(self) -> None:
        assert tool_result_text("file.txt\nother.txt") == "file.txt\nother.txt"

    def test_list_of_text_blocks_joined_by_newline(self) -> None:
        content = [{"type": "text", "text": "a"}, {"type": "text", "text": "b"}]
        assert tool_result_text(content) == "a\nb"

    def test_tool_reference_and_image_become_markers(self) -> None:
        content = [
            {"type": "text", "text": "found"},
            {"type": "tool_reference", "tool_name": "mcp__x__y"},
            {"type": "image", "source": {"type": "base64", "data": "QUJD"}},
        ]
        result = tool_result_text(content)
        assert result == "found\n[tool_reference]\n[image]"
        assert "QUJD" not in result


class TestToolEvents:
    """tool_use_start / tool_result mapping and pairing by id."""

    def test_tool_use_start_carries_tool_use_id(self) -> None:
        events = _translate(
            ClaudeEventTranslator(), _tool_use("toolu_1", "Bash", {"command": "ls"})
        )
        assert events == [
            {
                "type": "tool_use_start",
                "name": "Bash",
                "args": {"command": "ls"},
                "tool_use_id": "toolu_1",
            }
        ]

    def test_string_content_result(self) -> None:
        translator = ClaudeEventTranslator()
        _translate(translator, _tool_use("toolu_1", "Bash", {}))
        events = _translate(translator, _user([_result_block("toolu_1", "file.txt")]))
        assert events == [
            {
                "type": "tool_result",
                "name": "Bash",
                "output": "file.txt",
                "is_error": False,
                "tool_use_id": "toolu_1",
            }
        ]

    def test_list_of_text_blocks_result(self) -> None:
        translator = ClaudeEventTranslator()
        _translate(translator, _tool_use("toolu_1", "Read", {}))
        content = [{"type": "text", "text": "line1"}, {"type": "text", "text": "line2"}]
        events = _translate(translator, _user([_result_block("toolu_1", content)]))
        assert events[0]["output"] == "line1\nline2"

    def test_marker_blocks_result(self) -> None:
        translator = ClaudeEventTranslator()
        _translate(translator, _tool_use("toolu_1", "ToolSearch", {}))
        content = [
            {"type": "tool_reference", "tool_name": "mcp__a__b"},
            {"type": "image", "source": {"data": "xyz"}},
        ]
        events = _translate(translator, _user([_result_block("toolu_1", content)]))
        assert events[0]["output"] == "[tool_reference]\n[image]"

    def test_is_error_missing_is_false(self) -> None:
        events = _translate(ClaudeEventTranslator(), _user([_result_block("t", "ok")]))
        assert events[0]["is_error"] is False

    def test_is_error_true_is_true(self) -> None:
        events = _translate(
            ClaudeEventTranslator(),
            _user([_result_block("t", "boom", is_error=True)]),
        )
        assert events[0]["is_error"] is True

    def test_several_results_in_one_user_message(self) -> None:
        translator = ClaudeEventTranslator()
        _translate(translator, _tool_use("toolu_a", "Read", {}))
        _translate(translator, _tool_use("toolu_b", "Grep", {}))
        events = _translate(
            translator,
            _user(
                [_result_block("toolu_b", "grep out"), _result_block("toolu_a", "x")]
            ),
        )
        assert [(e["tool_use_id"], e["name"], e["output"]) for e in events] == [
            ("toolu_b", "Grep", "grep out"),
            ("toolu_a", "Read", "x"),
        ]

    def test_unknown_id_gives_empty_name(self) -> None:
        events = _translate(
            ClaudeEventTranslator(), _user([_result_block("toolu_unknown", "x")])
        )
        assert events[0]["name"] == ""
        assert events[0]["tool_use_id"] == "toolu_unknown"

    def test_user_message_with_string_content_yields_nothing(self) -> None:
        msg = _msg({"type": "user", "message": {"role": "user", "content": "prompt"}})
        assert _translate(ClaudeEventTranslator(), msg) == []

    def test_user_message_non_tool_result_blocks_ignored(self) -> None:
        msg = _user([{"type": "text", "text": "hi"}])
        assert _translate(ClaudeEventTranslator(), msg) == []


class TestTextEvents:
    """Assistant text mapping."""

    def test_text_block_yields_text_delta(self) -> None:
        msg = _msg(
            {
                "type": "assistant",
                "message": {"content": [{"type": "text", "text": "hi"}]},
            }
        )
        assert _translate(ClaudeEventTranslator(), msg) == [
            {"type": "text_delta", "text": "hi"}
        ]

    def test_api_error_text_skipped(self) -> None:
        msg = _msg(
            {
                "type": "assistant",
                "is_api_error_message": True,
                "message": {"content": [{"type": "text", "text": "API Error: 500"}]},
            }
        )
        assert _translate(ClaudeEventTranslator(), msg) == []


class TestDoneEvent:
    """result message → done event."""

    def test_done_carries_duration_ms(self) -> None:
        msg = _msg(
            {
                "type": "result",
                "session_id": "s1",
                "result": "answer",
                "total_cost_usd": 0.5,
                "duration_ms": 1234,
                "usage": {"input_tokens": 1},
            }
        )
        events = _translate(ClaudeEventTranslator(), msg)
        assert events == [
            {
                "type": "done",
                "session_id": "s1",
                "usage": {"input_tokens": 1},
                "cost_usd": 0.5,
                "result": "answer",
                "duration_ms": 1234,
            }
        ]

    def test_done_carries_permission_denials(self) -> None:
        denial = {"tool_name": "Bash", "tool_use_id": "t1", "tool_input": {}}
        msg = _msg({"type": "result", "permission_denials": [denial]})
        events = _translate(ClaudeEventTranslator(), msg)
        assert events[0]["permission_denials"] == [denial]

    def test_done_carries_empty_permission_denials(self) -> None:
        msg = _msg({"type": "result", "permission_denials": []})
        events = _translate(ClaudeEventTranslator(), msg)
        assert events[0]["permission_denials"] == []

    def test_done_omits_permission_denials_when_absent(self) -> None:
        events = _translate(ClaudeEventTranslator(), _msg({"type": "result"}))
        assert "permission_denials" not in events[0]
