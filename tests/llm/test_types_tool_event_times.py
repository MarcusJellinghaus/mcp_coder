"""Tests for the ``ts`` stamp ``ResponseAssembler`` puts on stored tool events."""

from datetime import datetime, timedelta

from mcp_coder.llm.types import ResponseAssembler, StreamEvent


def _assemble(events: list[StreamEvent]) -> dict[str, object]:
    assembler = ResponseAssembler(provider="langchain")
    for event in events:
        assembler.add(event)
    return assembler.result()["raw_response"]


def _as_list(value: object) -> list[StreamEvent]:
    assert isinstance(value, list)
    return value


def test_tool_events_in_trace_have_utc_ts() -> None:
    """Both tool event types carry an aware UTC ISO timestamp."""
    raw = _assemble(
        [
            {"type": "tool_use_start", "name": "read_file", "args": {}},
            {"type": "tool_result", "name": "read_file", "output": "x"},
        ]
    )
    trace = _as_list(raw["tool_trace"])
    assert [e["type"] for e in trace] == ["tool_use_start", "tool_result"]
    for event in trace:
        ts = event["ts"]
        assert isinstance(ts, str)
        parsed = datetime.fromisoformat(ts)
        assert parsed.utcoffset() == timedelta(0)


def test_same_object_in_events_and_tool_trace() -> None:
    """The stamped copy is shared by ``events`` and ``tool_trace``."""
    raw = _assemble(
        [
            {"type": "text_delta", "text": "hi"},
            {"type": "tool_use_start", "name": "run", "args": {}},
            {"type": "tool_result", "name": "run", "output": "ok"},
        ]
    )
    events = _as_list(raw["events"])
    trace = _as_list(raw["tool_trace"])
    assert events[1] is trace[0]
    assert events[2] is trace[1]


def test_caller_dict_is_not_stamped() -> None:
    """Live consumers keep the unstamped event the provider yielded."""
    start: StreamEvent = {"type": "tool_use_start", "name": "run", "args": {}}
    result: StreamEvent = {"type": "tool_result", "name": "run", "output": "ok"}
    raw = _assemble([start, result])
    assert "ts" not in start
    assert "ts" not in result
    trace = _as_list(raw["tool_trace"])
    assert trace[0] is not start
    assert trace[1] is not result


def test_existing_ts_is_kept() -> None:
    """An event that already carries ``ts`` is never overwritten."""
    given = "2026-01-02T03:04:05+00:00"
    raw = _assemble(
        [{"type": "tool_use_start", "name": "run", "args": {}, "ts": given}]
    )
    trace = _as_list(raw["tool_trace"])
    assert trace[0]["ts"] == given


def test_non_tool_events_are_not_stamped() -> None:
    """``text_delta`` and ``done`` events stay without ``ts``."""
    raw = _assemble(
        [
            {"type": "text_delta", "text": "hi"},
            {"type": "done", "usage": {}},
        ]
    )
    events = _as_list(raw["events"])
    assert [e["type"] for e in events] == ["text_delta", "done"]
    for event in events:
        assert "ts" not in event
