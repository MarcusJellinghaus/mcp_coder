"""Unit tests for tools/mlflow/_mlflow_trace.py.

Covers shape detection of logged message lists and the conversion of a
``tool_trace`` into Claude-style ``tool_use`` / ``tool_result`` messages,
including the pairing rules (``tool_use_id``, then ``tool_run_id``, then
name FIFO), plus ``parse_ts`` and the per-call ``tool_timings``.
"""

from __future__ import annotations

import importlib
from datetime import datetime, timedelta
from typing import Any

import pytest

_mlflow_trace = importlib.import_module("_mlflow_trace")


def _tool_uses(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        block
        for m in messages
        if m["type"] == "assistant"
        for block in m["message"]["content"]
        if block["type"] == "tool_use"
    ]


def _tool_results(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        block
        for m in messages
        if m["type"] == "user"
        for block in m["message"]["content"]
        if block["type"] == "tool_result"
    ]


def _result_by_id(messages: list[dict[str, Any]]) -> dict[str, Any]:
    return {r["tool_use_id"]: r["content"] for r in _tool_results(messages)}


# --- detect_shape -----------------------------------------------------------


@pytest.mark.parametrize(
    "items, expected",
    [
        (
            [
                {"type": "system", "subtype": "init"},
                {"type": "assistant", "message": {"content": []}},
            ],
            "claude",
        ),
        (
            [
                {"type": "human", "data": {"content": "hi"}},
                {"type": "ai", "data": {"content": "hello"}},
                {"type": "tool", "data": {"content": "x"}},
            ],
            "langchain",
        ),
        (
            [
                {"type": "session.start", "data": {}},
                {"type": "tool.execution_complete", "toolCallId": "t1"},
            ],
            "copilot",
        ),
        ([{"type": "tool.execution_complete"}], "copilot"),
        ([{"foo": 1}], "unknown"),
        ([], "empty"),
    ],
)
def test_detect_shape(items: list[Any], expected: str) -> None:
    assert _mlflow_trace.detect_shape(items) == expected


# --- init helpers -----------------------------------------------------------


def test_init_message_from_dict() -> None:
    msg = _mlflow_trace.init_message({"model": "m", "tools": ["Bash"]})
    assert msg == {
        "model": "m",
        "tools": ["Bash"],
        "type": "system",
        "subtype": "init",
    }


def test_init_message_none() -> None:
    assert _mlflow_trace.init_message(None) is None


def test_has_init() -> None:
    assert _mlflow_trace.has_init([{"type": "system", "subtype": "init"}])
    assert not _mlflow_trace.has_init(
        [{"type": "system", "subtype": "other"}, {"type": "assistant"}]
    )


# --- trace_to_messages ------------------------------------------------------


def test_claude_stream_events_without_ids_or_results() -> None:
    trace = [
        {"type": "tool_use_start", "name": "Bash", "args": {"command": "ls"}},
        {"type": "tool_use_start", "name": "Read", "args": {"path": "a"}},
    ]
    messages, unpaired = _mlflow_trace.trace_to_messages(trace, 3)
    uses = _tool_uses(messages)
    assert [u["id"] for u in uses] == ["trace-3-1", "trace-3-2"]
    assert [u["name"] for u in uses] == ["Bash", "Read"]
    assert uses[0]["input"] == {"command": "ls"}
    assert not _tool_results(messages)
    assert unpaired == 0


def test_pairing_by_tool_use_id_out_of_order() -> None:
    trace = [
        {"type": "tool_use_start", "name": "a", "args": {}, "tool_use_id": "u1"},
        {"type": "tool_use_start", "name": "a", "args": {}, "tool_use_id": "u2"},
        {"type": "tool_result", "name": "a", "output": "r2", "tool_use_id": "u2"},
        {"type": "tool_result", "name": "a", "output": "r1", "tool_use_id": "u1"},
    ]
    messages, unpaired = _mlflow_trace.trace_to_messages(trace, 1)
    assert unpaired == 0
    assert [u["id"] for u in _tool_uses(messages)] == ["u1", "u2"]
    assert _result_by_id(messages) == {"u1": "r1", "u2": "r2"}


def test_pairing_by_tool_run_id_never_by_tool_call_id() -> None:
    trace = [
        {
            "type": "tool_use_start",
            "name": "a",
            "args": {},
            "tool_run_id": "run-1",
            "tool_call_id": "call-X",
        },
        {
            "type": "tool_use_start",
            "name": "a",
            "args": {},
            "tool_run_id": "run-2",
            "tool_call_id": "call-Y",
        },
        {
            "type": "tool_result",
            "name": "a",
            "output": "second",
            "tool_run_id": "run-2",
            "tool_call_id": "call-X",
        },
        {
            "type": "tool_result",
            "name": "a",
            "output": "first",
            "tool_run_id": "run-1",
            "tool_call_id": "call-Y",
        },
    ]
    messages, unpaired = _mlflow_trace.trace_to_messages(trace, 1)
    assert unpaired == 0
    assert _result_by_id(messages) == {"run-1": "first", "run-2": "second"}


def test_unmatched_tool_run_id_is_unpaired() -> None:
    trace = [
        {"type": "tool_use_start", "name": "a", "args": {}, "tool_run_id": "run-1"},
        {"type": "tool_result", "name": "a", "output": "x", "tool_run_id": "run-9"},
    ]
    messages, unpaired = _mlflow_trace.trace_to_messages(trace, 1)
    assert unpaired == 1
    assert [u["id"] for u in _tool_uses(messages)] == ["run-1"]
    assert not _tool_results(messages)


def test_empty_tool_run_id_falls_back_to_name() -> None:
    trace = [
        {"type": "tool_use_start", "name": "a", "args": {}, "tool_run_id": ""},
        {"type": "tool_result", "name": "a", "output": "x", "tool_run_id": ""},
    ]
    messages, unpaired = _mlflow_trace.trace_to_messages(trace, 2)
    assert unpaired == 0
    assert _result_by_id(messages) == {"trace-2-1": "x"}


def test_name_fifo_pairs_oldest_first() -> None:
    trace = [
        {"type": "tool_use_start", "name": "a", "args": {"n": 1}},
        {"type": "tool_use_start", "name": "a", "args": {"n": 2}},
        {"type": "tool_result", "name": "a", "output": "first"},
        {"type": "tool_result", "name": "a", "output": "second"},
    ]
    messages, unpaired = _mlflow_trace.trace_to_messages(trace, 1)
    assert unpaired == 0
    assert _result_by_id(messages) == {"trace-1-1": "first", "trace-1-2": "second"}


def test_unpaired_call_has_assistant_message_only() -> None:
    trace = [
        {"type": "tool_use_start", "name": "a", "args": {}},
        {"type": "tool_use_start", "name": "b", "args": {}},
        {"type": "tool_result", "name": "b", "output": "ok"},
    ]
    messages, unpaired = _mlflow_trace.trace_to_messages(trace, 1)
    assert unpaired == 0
    assert [m["type"] for m in messages] == ["assistant", "assistant", "user"]
    assert _result_by_id(messages) == {"trace-1-2": "ok"}


def test_copilot_result_named_by_tool_id_is_unpaired() -> None:
    trace = [
        {"type": "tool_use_start", "name": "view", "args": {"path": "a"}},
        {"type": "tool_result", "name": "toolu_abc123", "output": "content"},
    ]
    messages, unpaired = _mlflow_trace.trace_to_messages(trace, 1)
    assert unpaired == 1
    assert len(_tool_uses(messages)) == 1
    assert not _tool_results(messages)


@pytest.mark.parametrize("output", [["x", 1], {"k": "v"}])
def test_non_string_result_stored_as_is(output: Any) -> None:
    trace = [
        {"type": "tool_use_start", "name": "a", "args": {}},
        {"type": "tool_result", "name": "a", "output": output, "is_error": True},
    ]
    messages, unpaired = _mlflow_trace.trace_to_messages(trace, 1)
    assert unpaired == 0
    user = messages[1]
    block = user["message"]["content"][0]
    assert block["content"] == output
    assert block["is_error"] is True
    assert user["tool_use_result"] == output


def test_langchain_blocking_entries() -> None:
    trace = [
        {"name": "read", "args": {"p": "a"}, "result": "text"},
        {"name": "write", "args": {"p": "b"}, "result": ""},
    ]
    messages, unpaired = _mlflow_trace.trace_to_messages(trace, 4)
    assert unpaired == 0
    assert [m["type"] for m in messages] == ["assistant", "user", "assistant", "user"]
    assert [u["id"] for u in _tool_uses(messages)] == ["trace-4-1", "trace-4-2"]
    assert _result_by_id(messages) == {"trace-4-1": "text", "trace-4-2": ""}
    assert all(r["is_error"] is False for r in _tool_results(messages))
    assert messages[3]["tool_use_result"] == ""


def test_non_dict_entries_ignored() -> None:
    messages, unpaired = _mlflow_trace.trace_to_messages(["x", 1, None], 1)
    assert messages == []
    assert unpaired == 0


# --- parse_ts ---------------------------------------------------------------


def test_parse_ts_aware_utc() -> None:
    parsed = _mlflow_trace.parse_ts("2026-12-13T09:00:00+00:00")
    assert isinstance(parsed, datetime)
    assert parsed.utcoffset() == timedelta(0)


@pytest.mark.parametrize(
    "value", ["2026-12-13T09:00:00", "not a time", None, 1765616400]
)
def test_parse_ts_rejects(value: Any) -> None:
    assert _mlflow_trace.parse_ts(value) is None


# --- tool_timings -----------------------------------------------------------

_T0 = "2026-12-13T09:00:00.000000+00:00"
_T1 = "2026-12-13T09:00:02.500000+00:00"


def test_tool_timings_paired_stamped_call_has_duration() -> None:
    trace = [
        {"type": "tool_use_start", "name": "Bash", "tool_use_id": "u1", "ts": _T0},
        {"type": "tool_result", "name": "Bash", "tool_use_id": "u1", "ts": _T1},
    ]
    assert _mlflow_trace.tool_timings(trace) == [
        {"name": "Bash", "ts": _T0, "duration_s": 2.5}
    ]


def test_tool_timings_unstamped_result_has_no_duration() -> None:
    trace = [
        {"type": "tool_use_start", "name": "a", "ts": _T0},
        {"type": "tool_result", "name": "a"},
    ]
    assert _mlflow_trace.tool_timings(trace) == [
        {"name": "a", "ts": _T0, "duration_s": None}
    ]


def test_tool_timings_aware_call_naive_result_no_duration() -> None:
    trace = [
        {"type": "tool_use_start", "name": "a", "ts": _T0},
        {"type": "tool_result", "name": "a", "ts": "2026-12-13T09:00:02"},
    ]
    rows = _mlflow_trace.tool_timings(trace)
    assert rows[0]["duration_s"] is None


def test_tool_timings_unpaired_call_has_no_duration() -> None:
    trace = [
        {"type": "tool_use_start", "name": "a", "ts": _T0},
        {"type": "tool_result", "name": "b", "ts": _T1},
    ]
    assert _mlflow_trace.tool_timings(trace) == [
        {"name": "a", "ts": _T0, "duration_s": None}
    ]


def test_tool_timings_pairs_by_tool_run_id() -> None:
    trace = [
        {"type": "tool_use_start", "name": "a", "tool_run_id": "r1", "ts": _T0},
        {"type": "tool_use_start", "name": "a", "tool_run_id": "r2", "ts": _T0},
        {"type": "tool_result", "name": "a", "tool_run_id": "r2", "ts": _T1},
    ]
    rows = _mlflow_trace.tool_timings(trace)
    assert [r["duration_s"] for r in rows] == [None, 2.5]


def test_tool_timings_skips_non_dicts() -> None:
    trace = ["x", None, {"type": "tool_use_start", "name": "a"}]
    assert _mlflow_trace.tool_timings(trace) == [
        {"name": "a", "ts": None, "duration_s": None}
    ]
