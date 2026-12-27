"""Tests for LLM type definitions."""

from unittest.mock import ANY

from mcp_coder.llm.types import (
    LLM_RESPONSE_VERSION,
    TRANSIENT_EVENT_TYPES,
    LLMResponseDict,
    ResponseAssembler,
    StreamEvent,
    UsageInfo,
)


def test_llm_response_version_format() -> None:
    """Test that LLM_RESPONSE_VERSION follows semantic versioning."""
    assert isinstance(LLM_RESPONSE_VERSION, str)
    assert "." in LLM_RESPONSE_VERSION
    parts = LLM_RESPONSE_VERSION.split(".")
    assert len(parts) == 2
    assert parts[0].isdigit()
    assert parts[1].isdigit()


def test_llm_response_dict_structure() -> None:
    """Test that LLMResponseDict can be instantiated with correct fields."""
    response: LLMResponseDict = {
        "version": "1.0",
        "timestamp": "2025-10-01T10:30:00.123456",
        "text": "Test response",
        "session_id": "550e8400-e29b-41d4-a716-446655440000",
        "provider": "claude",
        "raw_response": {"test": "data"},
    }

    assert response["version"] == "1.0"
    assert response["text"] == "Test response"
    assert response["provider"] == "claude"
    assert isinstance(response["raw_response"], dict)


def test_llm_response_dict_required_fields() -> None:
    """Test that all required fields are present in type definition."""
    from typing import get_type_hints

    hints = get_type_hints(LLMResponseDict)
    required_fields = {
        "version",
        "timestamp",
        "text",
        "session_id",
        "provider",
        "raw_response",
    }

    assert set(hints.keys()) == required_fields


def test_llm_response_dict_field_types() -> None:
    """Test that field types are correct."""
    import typing
    from typing import get_type_hints

    hints = get_type_hints(LLMResponseDict)

    assert hints["version"] is str
    assert hints["timestamp"] is str
    assert hints["text"] is str
    # session_id is str | None (either union spelling)
    assert set(typing.get_args(hints["session_id"])) == {str, type(None)}
    assert hints["provider"] is str
    assert hints["raw_response"] == dict[str, object]


def test_llm_response_dict_none_session_id() -> None:
    """Test that LLMResponseDict accepts None for session_id."""
    response: LLMResponseDict = {
        "version": "1.0",
        "timestamp": "2025-10-01T10:30:00.123456",
        "text": "Test response without session",
        "session_id": None,
        "provider": "claude",
        "raw_response": {"usage": {"tokens": 100}},
    }

    assert response["session_id"] is None
    assert response["text"] == "Test response without session"


# --- StreamEvent tests ---


def test_stream_event_type_alias() -> None:
    """Verify StreamEvent is dict[str, object]."""
    assert StreamEvent == dict[str, object]
    # A StreamEvent should be usable as a plain dict
    event: StreamEvent = {"type": "text_delta", "text": "hello"}
    assert event["type"] == "text_delta"


# --- ResponseAssembler tests ---


def test_response_assembler_text_delta() -> None:
    """Feed text_delta events, verify assembled text."""
    assembler = ResponseAssembler(provider="claude")
    assembler.add({"type": "text_delta", "text": "Hello"})
    assembler.add({"type": "text_delta", "text": " world"})
    result = assembler.result()
    assert result["text"] == "Hello world"


def test_response_assembler_done_event() -> None:
    """Feed done event with usage/session_id, verify result."""
    assembler = ResponseAssembler(provider="claude")
    assembler.add({"type": "text_delta", "text": "Hi"})
    assembler.add(
        {
            "type": "done",
            "usage": {"input_tokens": 100, "output_tokens": 50},
            "session_id": "abc123",
        }
    )
    result = assembler.result()
    assert result["text"] == "Hi"
    assert result["session_id"] == "abc123"
    assert result["raw_response"]["usage"] == {
        "input_tokens": 100,
        "output_tokens": 50,
    }


def test_response_assembler_cost_usd_number() -> None:
    """A numeric cost_usd on the done event lands in raw_response."""
    assembler = ResponseAssembler(provider="claude")
    assembler.add({"type": "done", "cost_usd": 0.25})
    result = assembler.result()
    assert result["raw_response"]["cost_usd"] == 0.25


def test_response_assembler_cost_usd_none() -> None:
    """A None cost_usd leaves the key out of raw_response."""
    assembler = ResponseAssembler(provider="claude")
    assembler.add({"type": "done", "cost_usd": None})
    result = assembler.result()
    assert "cost_usd" not in result["raw_response"]


def test_response_assembler_cost_usd_bool_ignored() -> None:
    """A bool cost_usd is not treated as a number."""
    assembler = ResponseAssembler(provider="claude")
    assembler.add({"type": "done", "cost_usd": True})
    result = assembler.result()
    assert "cost_usd" not in result["raw_response"]


def test_response_assembler_cost_usd_int() -> None:
    """An int cost_usd is stored as a float."""
    assembler = ResponseAssembler(provider="claude")
    assembler.add({"type": "done", "cost_usd": 1})
    result = assembler.result()
    cost = result["raw_response"]["cost_usd"]
    assert cost == 1.0
    assert isinstance(cost, float)


def test_response_assembler_duration_ms() -> None:
    """A numeric duration_ms on the done event lands in raw_response."""
    assembler = ResponseAssembler(provider="claude")
    assembler.add({"type": "done", "duration_ms": 4321})
    assert assembler.result()["raw_response"]["duration_ms"] == 4321


def test_response_assembler_duration_ms_absent_or_invalid() -> None:
    """A missing, None or bool duration_ms leaves the key out."""
    events: list[StreamEvent] = [
        {"type": "done"},
        {"type": "done", "duration_ms": None},
        {"type": "done", "duration_ms": True},
    ]
    for event in events:
        assembler = ResponseAssembler(provider="claude")
        assembler.add(event)
        assert "duration_ms" not in assembler.result()["raw_response"]


def test_response_assembler_permission_denials() -> None:
    """permission_denials from the done event land in raw_response."""
    denial = {"tool_name": "Bash", "tool_use_id": "t1", "tool_input": {}}
    assembler = ResponseAssembler(provider="claude")
    assembler.add({"type": "done", "permission_denials": [denial]})
    assert assembler.result()["raw_response"]["permission_denials"] == [denial]


def test_response_assembler_permission_denials_empty() -> None:
    """An empty permission_denials list is stored as [] (none denied)."""
    assembler = ResponseAssembler(provider="claude")
    assembler.add({"type": "done", "permission_denials": []})
    assert assembler.result()["raw_response"]["permission_denials"] == []


def test_response_assembler_permission_denials_absent() -> None:
    """Without permission_denials on done, the key stays out (not recorded)."""
    assembler = ResponseAssembler(provider="claude")
    assembler.add({"type": "done"})
    assert "permission_denials" not in assembler.result()["raw_response"]


def test_response_assembler_error_event() -> None:
    """Feed error event, verify error in raw_response."""
    assembler = ResponseAssembler(provider="claude")
    assembler.add({"type": "error", "message": "Connection reset"})
    result = assembler.result()
    assert result["raw_response"]["error"] == "Connection reset"


def test_response_assembler_tool_events() -> None:
    """Feed tool_use_start + tool_result, verify in raw_response events."""
    assembler = ResponseAssembler(provider="langchain")
    assembler.add({"type": "tool_use_start", "name": "sleep", "args": {"seconds": 2}})
    assembler.add({"type": "tool_result", "name": "sleep", "output": "done"})
    result = assembler.result()
    events = result["raw_response"]["events"]
    assert isinstance(events, list)
    assert len(events) == 2
    assert events[0]["type"] == "tool_use_start"
    assert events[1]["type"] == "tool_result"


def test_response_assembler_empty() -> None:
    """No events, result has empty text and None session_id."""
    assembler = ResponseAssembler(provider="claude")
    result = assembler.result()
    assert result["text"] == ""
    assert result["session_id"] is None
    assert result["version"] == LLM_RESPONSE_VERSION


def test_response_assembler_provider() -> None:
    """Verify provider field matches constructor arg."""
    assembler = ResponseAssembler(provider="langchain")
    result = assembler.result()
    assert result["provider"] == "langchain"


# --- ResponseAssembler tool_trace tests ---


class TestResponseAssemblerToolTrace:
    """ResponseAssembler accumulates tool events into tool_trace."""

    def test_tool_use_start_accumulated(self) -> None:
        """tool_use_start events appear in tool_trace."""
        assembler = ResponseAssembler(provider="langchain")
        assembler.add(
            {
                "type": "tool_use_start",
                "name": "read_file",
                "args": {"path": "x.py"},
                "tool_call_id": "tc_1",
            }
        )
        result = assembler.result()
        assert result["raw_response"]["tool_trace"] == [
            {
                "type": "tool_use_start",
                "name": "read_file",
                "args": {"path": "x.py"},
                "tool_call_id": "tc_1",
                "ts": ANY,
            }
        ]

    def test_tool_result_accumulated(self) -> None:
        """tool_result events appear in tool_trace."""
        assembler = ResponseAssembler(provider="langchain")
        assembler.add(
            {
                "type": "tool_result",
                "name": "read_file",
                "output": "content",
                "tool_call_id": "tc_1",
            }
        )
        result = assembler.result()
        assert result["raw_response"]["tool_trace"] == [
            {
                "type": "tool_result",
                "name": "read_file",
                "output": "content",
                "tool_call_id": "tc_1",
                "ts": ANY,
            }
        ]

    def test_claude_tool_events_keep_tool_use_id(self) -> None:
        """Both Claude tool events are stored in tool_trace with their shared id."""
        assembler = ResponseAssembler(provider="claude")
        assembler.add(
            {
                "type": "tool_use_start",
                "name": "Bash",
                "args": {"command": "ls"},
                "tool_use_id": "toolu_1",
            }
        )
        assembler.add(
            {
                "type": "tool_result",
                "name": "Bash",
                "output": "file.txt",
                "is_error": False,
                "tool_use_id": "toolu_1",
            }
        )
        trace = assembler.result()["raw_response"]["tool_trace"]
        assert isinstance(trace, list)
        assert [(e["type"], e["tool_use_id"]) for e in trace] == [
            ("tool_use_start", "toolu_1"),
            ("tool_result", "toolu_1"),
        ]

    def test_full_tool_cycle_in_order(self) -> None:
        """tool_use_start + tool_result accumulate in order."""
        assembler = ResponseAssembler(provider="langchain")
        assembler.add(
            {
                "type": "tool_use_start",
                "name": "sleep",
                "args": {"s": 1},
                "tool_call_id": "tc_1",
            }
        )
        assembler.add(
            {
                "type": "tool_result",
                "name": "sleep",
                "output": "ok",
                "tool_call_id": "tc_1",
            }
        )
        result = assembler.result()
        trace = result["raw_response"]["tool_trace"]
        assert isinstance(trace, list)
        assert len(trace) == 2
        assert trace[0]["type"] == "tool_use_start"
        assert trace[1]["type"] == "tool_result"

    def test_empty_tool_trace_not_in_result(self) -> None:
        """When no tool events, tool_trace key is absent from raw_response."""
        assembler = ResponseAssembler(provider="langchain")
        assembler.add({"type": "text_delta", "text": "hi"})
        assembler.add({"type": "done", "session_id": "s1", "usage": {}})
        result = assembler.result()
        assert "tool_trace" not in result["raw_response"]

    def test_tool_trace_with_text_deltas(self) -> None:
        """Tool events interleaved with text still accumulate correctly."""
        assembler = ResponseAssembler(provider="langchain")
        assembler.add({"type": "text_delta", "text": "thinking..."})
        assembler.add(
            {
                "type": "tool_use_start",
                "name": "run",
                "args": {},
                "tool_call_id": "tc_1",
            }
        )
        assembler.add(
            {
                "type": "tool_result",
                "name": "run",
                "output": "done",
                "tool_call_id": "tc_1",
            }
        )
        assembler.add({"type": "text_delta", "text": "Result is done."})
        result = assembler.result()
        assert result["text"] == "thinking...Result is done."
        tool_trace = result["raw_response"]["tool_trace"]
        assert isinstance(tool_trace, list)
        assert len(tool_trace) == 2


# --- ResponseAssembler stream_file tests ---


def test_response_assembler_stream_file_captured() -> None:
    """A stream_file event puts its path into raw_response[stream_file]."""
    assembler = ResponseAssembler(provider="claude")
    assembler.add({"type": "stream_file", "path": "/logs/session_1.ndjson"})
    assembler.add({"type": "text_delta", "text": "Hi"})
    result = assembler.result()
    assert result["raw_response"]["stream_file"] == "/logs/session_1.ndjson"


def test_response_assembler_stream_file_absent() -> None:
    """Without a stream_file event, the stream_file key is absent."""
    assembler = ResponseAssembler(provider="claude")
    assembler.add({"type": "text_delta", "text": "Hi"})
    result = assembler.result()
    assert "stream_file" not in result["raw_response"]


# --- ResponseAssembler system-event tests (raw_response["system"] parity) ---


def test_response_assembler_system_event_captured() -> None:
    """A system event's ``data`` payload lands in raw_response["system"].

    The MCP-guard consumers (env_setup._probe_exposed_mcp_tools, verify) read
    ``raw_response["system"]`` and pass it to find_*_mcp_servers /
    find_exposed_mcp_tools, so the raw init message dict must survive verbatim.
    """
    init_msg = {
        "type": "system",
        "subtype": "init",
        "tools": ["mcp__srv__tool_a", "Bash"],
        "mcp_servers": [{"name": "srv", "status": "connected"}],
    }
    assembler = ResponseAssembler(provider="claude")
    assembler.add({"type": "system", "data": init_msg})
    assembler.add({"type": "text_delta", "text": "OK"})
    result = assembler.result()
    assert result["raw_response"]["system"] == init_msg


def test_response_assembler_system_absent() -> None:
    """Without a system event, the system key is absent from raw_response."""
    assembler = ResponseAssembler(provider="claude")
    assembler.add({"type": "text_delta", "text": "Hi"})
    result = assembler.result()
    assert "system" not in result["raw_response"]


def test_response_assembler_system_feeds_mcp_guard() -> None:
    """The captured system payload works with the real MCP-guard helpers."""
    from mcp_coder.llm.providers.claude.claude_mcp_guard import (
        find_exposed_mcp_tools,
        find_fatal_mcp_servers,
    )

    init_msg = {
        "type": "system",
        "subtype": "init",
        "tools": ["mcp__srv__a", "mcp__srv__b", "ToolSearch"],
        "mcp_servers": [{"name": "srv", "status": "connected"}],
    }
    assembler = ResponseAssembler(provider="claude")
    assembler.add({"type": "system", "data": init_msg})
    system = assembler.result()["raw_response"]["system"]
    assert find_fatal_mcp_servers(system) == {}  # type: ignore[arg-type]
    assert find_exposed_mcp_tools(system) == [  # type: ignore[arg-type]
        "mcp__srv__a",
        "mcp__srv__b",
    ]


# --- ResponseAssembler raw_line de-duplication (Fix 2) ---


def test_response_assembler_raw_line_excluded_from_events() -> None:
    """raw_line events are not persisted into raw_response["events"].

    The raw NDJSON already lives in stream_file; keeping it out of events avoids
    ~2x payload. Live consumers still receive raw_line from the generator.
    """
    assembler = ResponseAssembler(provider="claude")
    assembler.add({"type": "raw_line", "line": '{"type":"system"}'})
    assembler.add({"type": "text_delta", "text": "Hi"})
    assembler.add({"type": "raw_line", "line": '{"type":"result"}'})
    result = assembler.result()
    events = result["raw_response"]["events"]
    assert isinstance(events, list)
    assert all(e.get("type") != "raw_line" for e in events)
    assert any(e.get("type") == "text_delta" for e in events)


def test_transient_event_types_membership() -> None:
    """TRANSIENT_EVENT_TYPES names exactly the two never-persisted event types."""
    assert frozenset({"raw_line", "approval_request"}) == TRANSIENT_EVENT_TYPES


def test_response_assembler_approval_request_excluded_from_events() -> None:
    """approval_request is transient: it never reaches raw_response["events"].

    Persisting it would put it into the session .jsonl too, and ui/replay.py
    re-feeds that log to the live stream handler — i.e. replay would pop a modal
    nobody can answer (R5).
    """
    assembler = ResponseAssembler(provider="langchain")
    assembler.add({"type": "approval_request", "approval_id": "a1", "tool": "ping"})
    assembler.add({"type": "raw_line", "line": '{"type":"chunk"}'})
    assembler.add({"type": "text_delta", "text": "Hi"})
    assembler.add({"type": "tool_use_start", "name": "ping", "args": {}})
    assembler.add({"type": "tool_result", "name": "ping", "output": "pong"})
    assembler.add({"type": "permission_warning", "message": "note"})

    events = assembler.result()["raw_response"]["events"]
    assert isinstance(events, list)
    types = [e.get("type") for e in events]
    assert "approval_request" not in types
    assert "raw_line" not in types
    assert types == [
        "text_delta",
        "tool_use_start",
        "tool_result",
        "permission_warning",
    ]


# --- ResponseAssembler text parity (AC3) tests ---


def test_response_assembler_text_stripped() -> None:
    """Assembled text is .strip()-ed to match _parse_stream_lines output."""
    assembler = ResponseAssembler(provider="claude")
    assembler.add({"type": "text_delta", "text": "  Hello world\n"})
    result = assembler.result()
    assert result["text"] == "Hello world"


def test_response_assembler_result_fallback_when_no_assistant_text() -> None:
    """When no text_delta is seen, text falls back to the stripped result value."""
    assembler = ResponseAssembler(provider="claude")
    assembler.add({"type": "done", "session_id": "s1", "result": "  final answer  "})
    result = assembler.result()
    assert result["text"] == "final answer"


def test_response_assembler_result_ignored_when_assistant_text_present() -> None:
    """When assistant text was seen, the result value is not used for text."""
    assembler = ResponseAssembler(provider="claude")
    assembler.add({"type": "text_delta", "text": "streamed text"})
    assembler.add({"type": "done", "session_id": "s1", "result": "result field"})
    result = assembler.result()
    assert result["text"] == "streamed text"


def test_done_result_used_when_no_text_delta() -> None:
    """A langchain agent done event without text_delta yields its result as text.

    The langchain agent stream now puts the graph's final answer on
    ``done["result"]``. Backends/proxies that never emit
    ``on_chat_model_stream`` produce no ``text_delta``, so this key is the
    only source of the response text for those runs.
    """
    assembler = ResponseAssembler(provider="langchain")
    assembler.add(
        {
            "type": "done",
            "session_id": "sess-1",
            "usage": {"input_tokens": 10},
            "result": "the agent's final answer",
        }
    )
    result = assembler.result()
    assert result["text"] == "the agent's final answer"
    assert result["session_id"] == "sess-1"


def test_response_assembler_empty_assistant_text_suppresses_fallback() -> None:
    """An empty text_delta still counts as assistant text; no result fallback."""
    assembler = ResponseAssembler(provider="claude")
    assembler.add({"type": "text_delta", "text": ""})
    assembler.add({"type": "done", "session_id": "s1", "result": "result field"})
    result = assembler.result()
    assert result["text"] == ""


# --- ResponseAssembler.has_error tests ---


def test_response_assembler_has_error_false_initially() -> None:
    """New assembler has_error is False."""
    assembler = ResponseAssembler(provider="claude")
    assert assembler.has_error is False


def test_response_assembler_has_error_true_after_error_event() -> None:
    """After adding an error event, has_error is True."""
    assembler = ResponseAssembler(provider="claude")
    assembler.add({"type": "error", "message": "Connection reset"})
    assert assembler.has_error is True


def test_response_assembler_has_error_false_without_error() -> None:
    """After text_delta + done events (no error), has_error is False."""
    assembler = ResponseAssembler(provider="claude")
    assembler.add({"type": "text_delta", "text": "Hello"})
    assembler.add({"type": "done", "usage": {}, "session_id": "s1"})
    assert assembler.has_error is False


# --- UsageInfo tests ---


def test_usage_info_is_typed_dict() -> None:
    """Verify UsageInfo is a TypedDict subclass."""
    from typing import is_typeddict

    assert is_typeddict(UsageInfo)


def test_usage_info_fields() -> None:
    """Verify all 4 field names exist with int type via get_type_hints()."""
    from typing import get_type_hints

    hints = get_type_hints(UsageInfo)
    expected_fields = {
        "input_tokens",
        "output_tokens",
        "cache_read_input_tokens",
        "cache_creation_input_tokens",
    }
    assert set(hints.keys()) == expected_fields
    for field_name in expected_fields:
        assert hints[field_name] is int


def test_usage_info_total_false() -> None:
    """Verify all fields are optional (total=False): create UsageInfo with only
    input_tokens set, confirm it's valid.
    """
    usage: UsageInfo = {"input_tokens": 100}
    assert usage["input_tokens"] == 100
    # Verify TypedDict has total=False
    assert UsageInfo.__total__ is False  # pylint: disable=no-member


def test_usage_info_importable_from_llm_package() -> None:
    """Verify `from mcp_coder.llm import UsageInfo` works."""
    from mcp_coder.llm import UsageInfo as ImportedUsageInfo

    assert ImportedUsageInfo is UsageInfo


# --- LLMAuthError tests ---


def test_llm_auth_error_is_one_shared_class() -> None:
    """types, interface and the langchain _exceptions module share one class."""
    from mcp_coder.llm.interface import LLMAuthError as InterfaceAuthError
    from mcp_coder.llm.providers.langchain._exceptions import (
        LLMAuthError as LangchainAuthError,
    )
    from mcp_coder.llm.types import LLMAuthError

    assert InterfaceAuthError is LLMAuthError
    assert LangchainAuthError is LLMAuthError


def test_llm_auth_error_is_plain_exception() -> None:
    """LLMAuthError is an Exception but not an OSError/timeout/subprocess error.

    verify routes OSError/TimeoutError through classify_connection_error, and
    prompt_llm converts TimeoutError; an auth failure must take neither path.
    """
    from mcp_coder.llm.types import LLMAuthError
    from mcp_coder.utils.subprocess_runner import CalledProcessError

    assert issubclass(LLMAuthError, Exception)
    assert not issubclass(LLMAuthError, OSError)
    assert not issubclass(LLMAuthError, TimeoutError)
    assert not issubclass(LLMAuthError, CalledProcessError)


def test_llm_auth_error_in_all() -> None:
    """LLMAuthError is exported from both types.__all__ and interface.__all__."""
    from mcp_coder.llm import interface, types

    assert "LLMAuthError" in types.__all__
    assert "LLMAuthError" in interface.__all__
