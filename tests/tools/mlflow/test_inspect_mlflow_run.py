"""Unit tests for tools/mlflow/inspect_mlflow_run.py."""

from __future__ import annotations

import importlib
import sys
from datetime import datetime
from pathlib import Path

import pytest

from tests.tools.mlflow.mlflow_fixtures import (
    add_run,
    claude_messages,
    make_db,
    write_ndjson,
    write_step,
)

inspect_run = importlib.import_module("inspect_mlflow_run")


def _run_main(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    db: Path,
    prefix: str,
    *args: str,
) -> str:
    argv = ["inspect_mlflow_run.py", prefix, "--db-path", str(db), *args]
    monkeypatch.setattr(sys, "argv", argv)
    inspect_run.main()
    return capsys.readouterr().out


def test_header_lists_tags_sorted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db = make_db(tmp_path)
    art = tmp_path / "art"
    write_step(art / "conversation_data", 0, {})
    tags = {"provider": "claude", "a.tag": "x", "mlflow.runName": "my-run"}
    add_run(db, "run-tags", art.as_uri(), tags=tags)

    out = _run_main(monkeypatch, capsys, db, "run-tags")

    assert "Tags:" in out
    a_pos = out.index("  a.tag: x")
    name_pos = out.index("  mlflow.runName: my-run")
    provider_pos = out.index("  provider: claude")
    assert a_pos < name_pos < provider_pos


def test_stream_file_step_shows_calls_and_results(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db = make_db(tmp_path)
    art = tmp_path / "art"
    stream = write_ndjson(tmp_path / "streams" / "s0.ndjson", claude_messages())
    write_step(art / "conversation_data", 0, {"stream_file": str(stream)})
    add_run(db, "run-stream", art.as_uri())

    out = _run_main(monkeypatch, capsys, db, "run-stream")

    assert "CALL: Bash" in out
    assert "RESULT: permission denied" in out
    assert "  stream_file: found (" in out
    assert "Sources:" in out


def test_tool_trace_step_shows_calls(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db = make_db(tmp_path)
    art = tmp_path / "art"
    trace = [
        {
            "type": "tool_use_start",
            "name": "Read",
            "args": {"file_path": "a.py"},
            "tool_use_id": "t1",
        }
    ]
    write_step(art / "conversation_data", 0, {"tool_trace": trace})
    add_run(db, "run-trace", art.as_uri())

    out = _run_main(monkeypatch, capsys, db, "run-trace")

    assert "CALL: Read | file=a.py" in out
    assert "  tool_trace: found" in out


def test_tool_trace_empty_string_result_shown(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db = make_db(tmp_path)
    art = tmp_path / "art"
    trace = [{"name": "write", "args": {"file_path": "b.py"}, "result": ""}]
    write_step(art / "conversation_data", 0, {"tool_trace": trace})
    add_run(db, "run-empty-result", art.as_uri())

    out = _run_main(monkeypatch, capsys, db, "run-empty-result")

    assert "CALL: write | file=b.py" in out
    assert "RESULT: " in out


def test_prompt_without_conversation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db = make_db(tmp_path)
    art = tmp_path / "art"
    write_step(art / "conversation_data", 0, None, prompt="do the thing")
    add_run(db, "run-noconv", art.as_uri())

    out = _run_main(monkeypatch, capsys, db, "run-noconv")

    assert "Prompt: do the thing" in out
    assert "conversation artifact missing (step failed?)" in out
    assert "Tool Trace:" not in out


def test_failed_step_with_params_stream_file_shows_trace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db = make_db(tmp_path)
    art = tmp_path / "art"
    stream = write_ndjson(tmp_path / "streams" / "s0.ndjson", claude_messages())
    params = {"status": "failed", "stream_file": str(stream)}
    write_step(art / "conversation_data", 0, None, prompt="do the thing", params=params)
    add_run(db, "run-failed-stream", art.as_uri())

    out = _run_main(monkeypatch, capsys, db, "run-failed-stream")

    assert "conversation artifact missing (step failed?)" in out
    assert "  stream_file: found (" in out
    assert "Tool Trace:" in out
    assert "CALL: Bash" in out
    assert "RESULT: permission denied" in out


def test_step_without_sources_lists_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db = make_db(tmp_path)
    art = tmp_path / "art"
    write_step(art / "conversation_data", 0, {}, text="")
    add_run(db, "run-empty", art.as_uri())

    out = _run_main(monkeypatch, capsys, db, "run-empty")

    assert "  messages: missing" in out
    assert "  stream_file: missing" in out
    assert "  tool_trace: missing" in out
    assert "(no message data available)" in out


_START = "2026-12-13T09:00:00+00:00"
_END = "2026-12-13T09:01:30+00:00"


def _local(iso: str) -> str:
    return datetime.fromisoformat(iso).astimezone().strftime("%Y-%m-%d %H:%M:%S")


def test_step_time_line_from_params(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db = make_db(tmp_path)
    art = tmp_path / "art"
    params = {"started_at": _START, "ended_at": _END, "status": "finished"}
    write_step(art / "conversation_data", 0, {}, params=params)
    add_run(db, "run-time", art.as_uri())

    out = _run_main(monkeypatch, capsys, db, "run-time")

    expected = (
        f"Time: {_local(_START)} -> {_local(_END)} | duration 90.0s | status finished"
    )
    assert expected in out


def test_step_time_line_unknown_without_params(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db = make_db(tmp_path)
    art = tmp_path / "art"
    write_step(art / "conversation_data", 0, {})
    add_run(db, "run-old", art.as_uri())

    out = _run_main(monkeypatch, capsys, db, "run-old")

    assert "Time: unknown -> unknown | duration unknown | status unknown" in out


def test_failed_step_still_shows_time_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db = make_db(tmp_path)
    art = tmp_path / "art"
    params = {"started_at": _START, "ended_at": _END, "status": "failed"}
    write_step(art / "conversation_data", 0, None, params=params)
    add_run(db, "run-failed", art.as_uri())

    out = _run_main(monkeypatch, capsys, db, "run-failed")

    time_pos = out.index("Time: " + _local(_START))
    assert "status failed" in out
    assert time_pos < out.index("conversation artifact missing (step failed?)")


def test_tool_times_block_with_paired_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db = make_db(tmp_path)
    art = tmp_path / "art"
    trace = [
        {
            "type": "tool_use_start",
            "name": "Bash",
            "args": {"command": "ls"},
            "tool_use_id": "u1",
            "ts": "2026-12-13T09:00:00.000000+00:00",
        },
        {
            "type": "tool_result",
            "name": "Bash",
            "output": "ok",
            "tool_use_id": "u1",
            "ts": "2026-12-13T09:00:02.500000+00:00",
        },
    ]
    write_step(art / "conversation_data", 0, {"tool_trace": trace})
    add_run(db, "run-tooltimes", art.as_uri())

    out = _run_main(monkeypatch, capsys, db, "run-tooltimes")

    assert "Tool times:\n" in out
    assert f"  {_local(_START)}  Bash  (2.5s)" in out


def test_tool_times_unknown_without_ts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db = make_db(tmp_path)
    art = tmp_path / "art"
    trace = [{"type": "tool_use_start", "name": "Read", "args": {}}]
    write_step(art / "conversation_data", 0, {"tool_trace": trace})
    add_run(db, "run-nots", art.as_uri())

    out = _run_main(monkeypatch, capsys, db, "run-nots")

    assert "Tool times: unknown" in out


def test_step_filter_not_found_lists_available(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db = make_db(tmp_path)
    art = tmp_path / "art"
    write_step(art / "conversation_data", 0, {})
    write_step(art / "conversation_data", 2, {})
    add_run(db, "run-steps", art.as_uri())

    out = _run_main(monkeypatch, capsys, db, "run-steps", "--step", "5")

    assert "Step 5 not found. Available: [0, 2]" in out


def test_ambiguous_prefix(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db = make_db(tmp_path)
    add_run(db, "run-ddd1", tmp_path.as_uri())
    add_run(db, "run-ddd2", tmp_path.as_uri(), start_time=2)

    out = _run_main(monkeypatch, capsys, db, "run-ddd")

    assert "Error: ambiguous prefix" in out
    assert "run-ddd1" in out and "run-ddd2" in out


def test_deleted_only_prefix(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db = make_db(tmp_path)
    add_run(db, "run-del1", tmp_path.as_uri(), lifecycle_stage="deleted")

    out = _run_main(monkeypatch, capsys, db, "run-del")

    assert "Error: prefix 'run-del' matches only deleted runs: run-del1" in out


def test_artifact_directory_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db = make_db(tmp_path)
    add_run(db, "run-gone", (tmp_path / "gone").as_uri())

    out = _run_main(monkeypatch, capsys, db, "run-gone")

    assert "artifact directory missing" in out
    assert "Run: run-gone" in out
