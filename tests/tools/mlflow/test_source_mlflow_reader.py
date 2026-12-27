"""Tests for the headless permission harvest in tools/mlflow/_source_mlflow.py.

Drives ``extract_permission_events.main()`` against a DB and artifacts built
under ``tmp_path``.
"""

from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path
from typing import Any

import pytest

from tests.tools.mlflow.mlflow_fixtures import (
    add_run,
    claude_messages,
    make_db,
    write_ndjson,
    write_step,
)

extract = importlib.import_module("extract_permission_events")


def _run_main(
    monkeypatch: pytest.MonkeyPatch, db: Path, out: Path
) -> list[dict[str, Any]]:
    argv = [
        "extract_permission_events.py",
        "--source",
        "headless",
        "--db-path",
        str(db),
        "--output",
        str(out),
    ]
    monkeypatch.setattr(sys, "argv", argv)
    extract.main()
    lines = (out / "permission_events.jsonl").read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def _write_params(conv_dir: Path, step: int, params: dict[str, Any]) -> None:
    (conv_dir / f"step_{step}_all_params.json").write_text(
        json.dumps(params), encoding="utf-8"
    )


def test_stream_file_denial_is_harvested(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db = make_db(tmp_path)
    art = tmp_path / "art"
    conv = art / "conversation_data"
    stream = write_ndjson(tmp_path / "streams" / "s0.ndjson", claude_messages())
    write_step(
        conv, 0, {"stream_file": str(stream)}, prompt="\n  Implement step 6\nmore"
    )
    _write_params(conv, 0, {"branch_name": "feature-x", "step_name": "implement"})
    add_run(db, "run-stream", art.as_uri())

    events = _run_main(monkeypatch, db, tmp_path / "out")
    stdout = capsys.readouterr().out

    assert len(events) == 1
    event = events[0]
    assert event["tool_name"] == "Bash"
    assert event["user_reply"] == "permission denied"
    assert event["step"] == 0
    assert event["workflow_prompt"] == "Implement step 6"
    assert event["branch_name"] == "feature-x"
    assert event["session_id"] == "sess-1"
    assert "stream_file found 1" in stdout


def test_failed_step_params_stream_file_denial_is_harvested(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db = make_db(tmp_path)
    art = tmp_path / "art"
    conv = art / "conversation_data"
    stream = write_ndjson(tmp_path / "streams" / "s0.ndjson", claude_messages())
    write_step(conv, 1, None, params={"status": "failed", "stream_file": str(stream)})
    add_run(db, "run-failed", art.as_uri())

    events = _run_main(monkeypatch, db, tmp_path / "out")
    stdout = capsys.readouterr().out

    assert len(events) == 1
    event = events[0]
    assert event["step"] == 1
    assert event["tool_name"] == "Bash"
    assert event["tool_use_id"] == "tu-1"
    assert event["user_reply"] == "permission denied"
    assert event["session_id"] == "sess-1"
    assert "stream_file found 1" in stdout


def test_legacy_messages_denial_is_harvested(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db = make_db(tmp_path)
    art = tmp_path / "art"
    write_step(art / "conversation_data", 2, {"messages": claude_messages()})
    add_run(db, "run-legacy", art.as_uri())

    events = _run_main(monkeypatch, db, tmp_path / "out")
    stdout = capsys.readouterr().out

    assert len(events) == 1
    assert events[0]["step"] == 2
    assert events[0]["user_reply"] == "permission denied"
    assert events[0]["workflow_prompt"] == "prompt"
    assert "messages found 1" in stdout


def test_tool_trace_only_with_raw_denials_yields_events(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db = make_db(tmp_path)
    art = tmp_path / "art"
    tool_name = "mcp__workspace__save_file"
    tool_input = {"file_path": "x.txt"}
    trace = [
        {
            "type": "tool_use_start",
            "name": tool_name,
            "args": tool_input,
            "tool_use_id": "t1",
        },
        {
            "type": "tool_result",
            "name": tool_name,
            "output": "denied by policy",
            "is_error": True,
            "tool_use_id": "t1",
        },
    ]
    raw = {
        "tool_trace": trace,
        "system": {
            "session_id": "sess-9",
            "tools": [tool_name],
            "mcp_servers": [{"name": "workspace", "status": "connected"}],
        },
        "permission_denials": [
            {"tool_name": tool_name, "tool_input": tool_input, "tool_use_id": "t1"}
        ],
    }
    write_step(art / "conversation_data", 0, raw)
    add_run(db, "run-trace", art.as_uri())

    events = _run_main(monkeypatch, db, tmp_path / "out")
    stdout = capsys.readouterr().out

    assert len(events) == 1
    event = events[0]
    assert event["tool_name"] == tool_name
    assert event["was_available"] is True
    assert event["mcp_servers"] == "workspace"
    assert event["session_id"] == "sess-9"
    assert event["user_reply"] == "denied by policy"
    assert "tool_trace found 1" in stdout


def test_tool_trace_only_step_stats_come_from_raw_response(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = make_db(tmp_path)
    art = tmp_path / "art"
    tool_name = "mcp__workspace__save_file"
    tool_input = {"file_path": "x.txt"}
    raw = {
        "tool_trace": [
            {
                "type": "tool_use_start",
                "name": tool_name,
                "args": tool_input,
                "tool_use_id": "t1",
            }
        ],
        "permission_denials": [
            {"tool_name": tool_name, "tool_input": tool_input, "tool_use_id": "t1"}
        ],
        "duration_ms": 4200,
        "cost_usd": 0.25,
        "usage": {"input_tokens": 11, "output_tokens": 22},
    }
    write_step(art / "conversation_data", 0, raw)
    add_run(db, "run-trace-stats", art.as_uri())

    events = _run_main(monkeypatch, db, tmp_path / "out")

    assert len(events) == 1
    event = events[0]
    assert event["step_duration_ms"] == 4200
    assert event["step_total_cost_usd"] == 0.25
    assert event["step_input_tokens"] == 11
    assert event["step_output_tokens"] == 22


def test_tool_trace_only_without_raw_denials_yields_no_events(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db = make_db(tmp_path)
    art = tmp_path / "art"
    trace = [
        {"type": "tool_use_start", "name": "Read", "args": {}, "tool_use_id": "t1"}
    ]
    write_step(art / "conversation_data", 0, {"tool_trace": trace})
    add_run(db, "run-trace", art.as_uri())

    events = _run_main(monkeypatch, db, tmp_path / "out")
    stdout = capsys.readouterr().out

    assert not events
    assert "tool_trace found 1" in stdout


def test_empty_raw_denials_override_stream_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = make_db(tmp_path)
    art = tmp_path / "art"
    stream = write_ndjson(tmp_path / "streams" / "s0.ndjson", claude_messages())
    raw = {"stream_file": str(stream), "permission_denials": []}
    write_step(art / "conversation_data", 0, raw)
    add_run(db, "run-empty", art.as_uri())

    events = _run_main(monkeypatch, db, tmp_path / "out")

    assert not events


def test_s3_artifact_uri_is_counted_in_summary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db = make_db(tmp_path)
    add_run(db, "run-s3", "s3://bucket/run-s3/artifacts")

    events = _run_main(monkeypatch, db, tmp_path / "out")
    stdout = capsys.readouterr().out

    assert not events
    assert "Sources over 0 steps: none" in stdout
    assert "  unsupported artifact URI (s3): 1 run" in stdout
