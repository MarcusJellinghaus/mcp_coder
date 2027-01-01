"""Unit tests for tools/mlflow/_mlflow_reader.py: source order, statuses, output."""

from __future__ import annotations

import importlib
import json
from pathlib import Path
from typing import Any

from tests.tools.mlflow.mlflow_fixtures import claude_messages, write_ndjson, write_step

reader = importlib.import_module("_mlflow_reader")

_SYSTEM = {"session_id": "sess-2", "model": "claude-x", "tools": ["Read"]}


def _record(tmp_path: Path, raw: dict[str, Any]) -> dict[str, Any]:
    conv = tmp_path / "conversation_data"
    write_step(conv, 1, raw)
    record: dict[str, Any] = reader.read_step(conv, 1, reader.Skipped())
    return record


def _statuses(record: dict[str, Any]) -> dict[str, str]:
    return {s["source"]: s["status"] for s in record["sources"]}


def _source(record: dict[str, Any], name: str) -> dict[str, Any]:
    (status,) = [s for s in record["sources"] if s["source"] == name]
    return dict(status)


def _streamed_trace() -> list[dict[str, Any]]:
    return [
        {"type": "tool_use_start", "name": "Read", "args": {}, "tool_use_id": "t1"},
        {"type": "tool_result", "name": "Read", "output": "ok", "tool_use_id": "t1"},
    ]


def _stream_body() -> list[dict[str, Any]]:
    return [m for m in claude_messages() if m["type"] != "system"]


def test_messages_found_later_sources_also_present(tmp_path: Path) -> None:
    stream = tmp_path / "stream.ndjson"
    stream.write_text("not json at all\n", encoding="utf-8")
    raw = {
        "messages": claude_messages(),
        "stream_file": str(stream),
        "tool_trace": _streamed_trace(),
    }
    record = _record(tmp_path, raw)
    assert record["source"] == "messages"
    assert record["messages"] == claude_messages()
    assert _statuses(record) == {
        "messages": "found",
        "stream_file": "also present",
        "tool_trace": "also present",
    }
    assert _source(record, "stream_file")["detail"] == str(stream)


def test_langchain_messages_fall_through_to_stream_file(tmp_path: Path) -> None:
    stream = write_ndjson(tmp_path / "s.ndjson", claude_messages())
    raw = {
        "messages": [{"type": "human", "data": {"content": "hi"}}],
        "stream_file": str(stream),
    }
    record = _record(tmp_path, raw)
    assert _statuses(record)["messages"] == "unsupported shape (langchain)"
    assert _statuses(record)["stream_file"] == "found"
    assert record["source"] == "stream_file"
    assert record["messages"] == claude_messages()


def test_copilot_messages_unsupported(tmp_path: Path) -> None:
    raw = {"messages": [{"type": "assistant.message", "data": {}}]}
    record = _record(tmp_path, raw)
    assert _statuses(record)["messages"] == "unsupported shape (copilot)"
    assert record["source"] is None


def test_empty_messages_fall_through(tmp_path: Path) -> None:
    raw = {"messages": [], "tool_trace": _streamed_trace()}
    record = _record(tmp_path, raw)
    assert _statuses(record)["messages"] == "empty"
    assert record["source"] == "tool_trace"


def test_stream_file_init_synthesised_from_system(tmp_path: Path) -> None:
    stream = write_ndjson(tmp_path / "s.ndjson", _stream_body())
    record = _record(tmp_path, {"stream_file": str(stream), "system": _SYSTEM})
    assert record["source"] == "stream_file"
    first = record["messages"][0]
    assert first["type"] == "system" and first["subtype"] == "init"
    assert first["session_id"] == "sess-2"
    assert record["messages"][1:] == _stream_body()


def test_stream_file_init_not_duplicated(tmp_path: Path) -> None:
    stream = write_ndjson(tmp_path / "s.ndjson", claude_messages())
    record = _record(tmp_path, {"stream_file": str(stream), "system": _SYSTEM})
    inits = [m for m in record["messages"] if m.get("subtype") == "init"]
    assert len(inits) == 1
    assert inits[0]["session_id"] == "sess-1"


def test_stream_file_missing_falls_through_to_tool_trace(tmp_path: Path) -> None:
    gone = tmp_path / "gone.ndjson"
    raw = {"stream_file": str(gone), "tool_trace": _streamed_trace()}
    record = _record(tmp_path, raw)
    stream_status = _source(record, "stream_file")
    assert stream_status["status"] == "missing"
    assert stream_status["detail"] == str(gone)
    assert record["source"] == "tool_trace"


def test_stream_file_relative_not_resolved(tmp_path: Path) -> None:
    record = _record(tmp_path, {"stream_file": "logs/s.ndjson"})
    stream_status = _source(record, "stream_file")
    assert stream_status["status"] == "missing"
    assert stream_status["detail"] == "relative path, not resolved"


def test_stream_file_copilot_unsupported(tmp_path: Path) -> None:
    stream = write_ndjson(
        tmp_path / "c.jsonl", [{"type": "assistant.message", "data": {}}]
    )
    record = _record(tmp_path, {"stream_file": str(stream)})
    assert _statuses(record)["stream_file"] == "unsupported shape (copilot)"


def test_stream_file_empty(tmp_path: Path) -> None:
    stream = write_ndjson(tmp_path / "e.ndjson", [])
    record = _record(tmp_path, {"stream_file": str(stream)})
    assert _statuses(record)["stream_file"] == "empty"


def test_tool_trace_found_counts_unpaired(tmp_path: Path) -> None:
    trace = [
        *_streamed_trace(),
        {"type": "tool_result", "name": "Other", "output": "x", "tool_run_id": "r9"},
    ]
    record = _record(tmp_path, {"tool_trace": trace})
    status = _source(record, "tool_trace")
    assert status["status"] == "found"
    assert status["unpaired"] == 1
    kinds = [m["type"] for m in record["messages"]]
    assert kinds == ["assistant", "user"]


def test_tool_trace_blocking_entries(tmp_path: Path) -> None:
    trace = [{"name": "search", "args": {"q": "x"}, "result": "hit"}]
    record = _record(tmp_path, {"tool_trace": trace})
    assert _statuses(record)["tool_trace"] == "found"
    assert [m["type"] for m in record["messages"]] == ["assistant", "user"]
    assert record["messages"][1]["tool_use_result"] == "hit"


def test_tool_trace_only_unpaired_results_is_found(tmp_path: Path) -> None:
    trace = [
        {"type": "tool_result", "name": "A", "output": "1", "tool_run_id": "r1"},
        {"type": "tool_result", "name": "B", "output": "2", "tool_run_id": "r2"},
    ]
    record = _record(tmp_path, {"tool_trace": trace})
    status = _source(record, "tool_trace")
    assert status["status"] == "found"
    assert status["unpaired"] == 2
    assert record["messages"] == []
    assert "  tool_trace: found, 2 unpaired results" in reader.format_sources(record)


def test_tool_trace_empty(tmp_path: Path) -> None:
    record = _record(tmp_path, {"tool_trace": []})
    assert _statuses(record)["tool_trace"] == "empty"


def test_tool_trace_unknown_entries_unsupported(tmp_path: Path) -> None:
    record = _record(tmp_path, {"tool_trace": [{"type": "noise"}]})
    assert _statuses(record)["tool_trace"] == "unsupported shape (unknown)"


def test_no_sources_all_missing(tmp_path: Path) -> None:
    record = _record(tmp_path, {})
    assert _statuses(record) == {
        "messages": "missing",
        "stream_file": "missing",
        "tool_trace": "missing",
    }
    assert record["messages"] == []
    assert record["source"] is None


def test_raw_response_is_the_logged_dict(tmp_path: Path) -> None:
    raw = {"tool_trace": _streamed_trace(), "permission_denials": [], "x": 1}
    record = _record(tmp_path, raw)
    assert record["raw_response"] == raw


def test_raw_response_empty_for_missing_conversation(tmp_path: Path) -> None:
    conv = tmp_path / "conversation_data"
    write_step(conv, 1, None)
    record = reader.read_step(conv, 1, reader.Skipped())
    assert record["raw_response"] == {}


def test_failed_step_reads_params_stream_file(tmp_path: Path) -> None:
    stream = write_ndjson(tmp_path / "s.ndjson", claude_messages())
    conv = tmp_path / "conversation_data"
    write_step(conv, 1, None, params={"stream_file": str(stream)})
    record = reader.read_step(conv, 1, reader.Skipped())
    assert record["conversation_error"] == reader.CONVERSATION_MISSING
    assert record["source"] == "stream_file"
    assert record["messages"] == claude_messages()
    assert _statuses(record) == {"stream_file": "found"}
    assert record["raw_response"] == {}


def test_failed_step_params_stream_file_gone(tmp_path: Path) -> None:
    gone = tmp_path / "gone.ndjson"
    conv = tmp_path / "conversation_data"
    write_step(conv, 1, None, params={"stream_file": str(gone)})
    record = reader.read_step(conv, 1, reader.Skipped())
    assert record["source"] is None
    assert record["messages"] == []
    assert reader.format_sources(record) == [
        "  conversation artifact missing (step failed?)",
        f"  stream_file: missing ({gone})",
    ]


def test_failed_step_without_params_stream_file_has_no_sources(
    tmp_path: Path,
) -> None:
    conv = tmp_path / "conversation_data"
    write_step(conv, 1, None, params={"step_name": "implement"})
    record = reader.read_step(conv, 1, reader.Skipped())
    assert record["sources"] == []
    assert record["source"] is None
    assert reader.format_sources(record) == [
        "  conversation artifact missing (step failed?)"
    ]


def test_raw_response_empty_when_not_a_dict(tmp_path: Path) -> None:
    conv = tmp_path / "conversation_data"
    conv.mkdir(parents=True)
    (conv / "step_1_conversation.json").write_text(
        json.dumps({"response_data": {"text": "a", "raw_response": ["x"]}}),
        encoding="utf-8",
    )
    record = reader.read_step(conv, 1, reader.Skipped())
    assert record["raw_response"] == {}


def test_format_sources_lines(tmp_path: Path) -> None:
    stream = write_ndjson(tmp_path / "s.ndjson", claude_messages())
    conv = tmp_path / "conversation_data"
    write_step(conv, 1, {"stream_file": str(stream)}, prompt=None)
    lines = reader.format_sources(reader.read_step(conv, 1, reader.Skipped()))
    assert "  prompt: missing" in lines
    assert "  messages: missing" in lines
    assert f"  stream_file: found ({stream})" in lines
    assert "  tool_trace: missing" in lines


def test_format_sources_conversation_error(tmp_path: Path) -> None:
    conv = tmp_path / "conversation_data"
    write_step(conv, 1, None)
    lines = reader.format_sources(reader.read_step(conv, 1, reader.Skipped()))
    assert lines == ["  conversation artifact missing (step failed?)"]


def test_source_summary_counts(tmp_path: Path) -> None:
    stream = write_ndjson(tmp_path / "s.ndjson", claude_messages())
    conv = tmp_path / "conversation_data"
    write_step(conv, 1, {"messages": claude_messages()})
    write_step(conv, 2, {"stream_file": str(stream)})
    write_step(conv, 3, {"stream_file": str(stream)})
    write_step(
        conv,
        4,
        {"tool_trace": [{"type": "tool_result", "name": "A", "tool_run_id": "r"}]},
    )
    write_step(conv, 5, None)
    records, _ = reader.read_run_steps(tmp_path.as_uri(), reader.Skipped())
    problems = ["artifact directory missing"] * 4 + ["no conversation artifacts"]
    lines = reader.source_summary(records, problems)
    head = lines[0]
    assert head.startswith("Sources over 5 steps: ")
    for part in (
        "messages found 1",
        "messages missing 3",
        "stream_file found 2",
        "stream_file missing 2",
        "tool_trace found 1",
        "tool_trace missing 3",
        "tool_trace unpaired results 1",
    ):
        assert part in head
    assert "  artifact directory missing: 4 runs" in lines
    assert "  no conversation artifacts: 1 run" in lines
    assert "  conversation artifact missing (step failed?): 1 step" in lines


def test_source_summary_no_records() -> None:
    assert reader.source_summary([], []) == ["Sources over 0 steps: none"]
