"""Unit tests for tools/mlflow/_mlflow_reader.py: run lookup, NDJSON, steps."""

from __future__ import annotations

import argparse
import importlib
import json
import sqlite3
import sys
from pathlib import Path

import pytest

from tests.tools.mlflow.mlflow_fixtures import (
    add_run,
    claude_messages,
    make_db,
    write_ndjson,
    write_step,
)

reader = importlib.import_module("_mlflow_reader")


# --- find_run ---------------------------------------------------------------


def _conn(db: Path) -> sqlite3.Connection:
    return sqlite3.connect(db)


def test_find_run_unique_prefix(tmp_path: Path) -> None:
    db = make_db(tmp_path)
    add_run(db, "abc123", tmp_path.as_uri(), name="mine")
    add_run(db, "def456", tmp_path.as_uri())
    conn = _conn(db)
    try:
        run, problem = reader.find_run(conn, "abc")
    finally:
        conn.close()
    assert problem is None
    assert run is not None
    assert run["run_id"] == "abc123"
    assert run["name"] == "mine"
    assert run["experiment_name"] == "Default"
    assert run["lifecycle_stage"] == "active"
    assert run["artifact_uri"] == tmp_path.as_uri()
    assert {"start_time", "end_time", "status"} <= run.keys()


def test_find_run_ambiguous_prefix_lists_ids(tmp_path: Path) -> None:
    db = make_db(tmp_path)
    add_run(db, "abc111", tmp_path.as_uri())
    add_run(db, "abc222", tmp_path.as_uri())
    conn = _conn(db)
    try:
        run, problem = reader.find_run(conn, "abc")
    finally:
        conn.close()
    assert run is None
    assert problem is not None
    assert "ambiguous" in problem
    assert "abc111" in problem and "abc222" in problem


def test_find_run_only_deleted_runs(tmp_path: Path) -> None:
    db = make_db(tmp_path)
    add_run(db, "abc111", tmp_path.as_uri(), lifecycle_stage="deleted")
    conn = _conn(db)
    try:
        run, problem = reader.find_run(conn, "abc")
    finally:
        conn.close()
    assert run is None
    assert problem is not None
    assert "deleted" in problem
    assert "abc111" in problem


def test_find_run_active_wins_over_deleted(tmp_path: Path) -> None:
    db = make_db(tmp_path)
    add_run(db, "abc111", tmp_path.as_uri(), lifecycle_stage="deleted")
    add_run(db, "abc222", tmp_path.as_uri())
    conn = _conn(db)
    try:
        run, problem = reader.find_run(conn, "abc")
    finally:
        conn.close()
    assert problem is None
    assert run is not None and run["run_id"] == "abc222"


def test_find_run_no_match(tmp_path: Path) -> None:
    db = make_db(tmp_path)
    add_run(db, "abc111", tmp_path.as_uri())
    conn = _conn(db)
    try:
        run, problem = reader.find_run(conn, "zzz")
    finally:
        conn.close()
    assert run is None
    assert problem == "No run found matching 'zzz'"


# --- read_ndjson ------------------------------------------------------------


def test_read_ndjson_missing_file(tmp_path: Path) -> None:
    skipped = reader.Skipped()
    assert reader.read_ndjson(tmp_path / "none.ndjson", skipped) is None
    assert skipped.count(expected=False) == 0


def test_read_ndjson_empty_file(tmp_path: Path) -> None:
    path = write_ndjson(tmp_path / "e.ndjson", [])
    assert reader.read_ndjson(path, reader.Skipped()) == []


def test_read_ndjson_counts_bad_lines(tmp_path: Path) -> None:
    path = write_ndjson(
        tmp_path / "s.ndjson",
        [{"a": 1}, "not json", [1], "", {"b": 2}],
        tail=b'{"c": 3',
    )
    skipped = reader.Skipped()
    assert reader.read_ndjson(path, skipped) == [{"a": 1}, {"b": 2}]
    assert skipped.reasons(expected=False) == "invalid JSON: 2, not a JSON object: 1"


def test_read_ndjson_truncated_utf8_tail(tmp_path: Path) -> None:
    path = write_ndjson(tmp_path / "u.ndjson", [{"a": "€"}], tail=b"\xe2\x82")
    assert reader.read_ndjson(path, reader.Skipped()) == [{"a": "€"}]


def test_read_ndjson_line_separator_stays_one_line(tmp_path: Path) -> None:
    line = json.dumps({"a": "x\u2028y"}, ensure_ascii=False)
    path = write_ndjson(tmp_path / "l.ndjson", [line])
    skipped = reader.Skipped()
    assert reader.read_ndjson(path, skipped) == [{"a": "x\u2028y"}]
    assert skipped.count(expected=False) == 0


# --- left-out input ---------------------------------------------------------


def _make_unreadable(monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    """Make reading any file called ``name`` raise ``PermissionError``."""
    real_read_bytes = Path.read_bytes

    def read_bytes(self: Path) -> bytes:
        if self.name == name:
            raise PermissionError("denied")
        return real_read_bytes(self)

    monkeypatch.setattr(Path, "read_bytes", read_bytes)


def test_unreadable_stream_file_is_not_missing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    stream = write_ndjson(tmp_path / "locked.ndjson", claude_messages())
    conv = tmp_path / "conversation_data"
    write_step(conv, 1, {"stream_file": str(stream)})
    _make_unreadable(monkeypatch, "locked.ndjson")

    with reader.Skipped() as skipped:
        record = reader.read_step(conv, 1, skipped)

    statuses = {s["source"]: s["status"] for s in record["sources"]}
    assert statuses["stream_file"] == "unreadable"
    assert capsys.readouterr().err == (
        "Warning: 1 file(s) left out (PermissionError: 1) in locked.ndjson\n"
    )
    assert "stream_file unreadable 1" in reader.source_summary([record], [])[0]


def test_unreadable_prompt_file_is_reported(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    conv = tmp_path / "conversation_data"
    write_step(conv, 1, _claude_raw())
    _make_unreadable(monkeypatch, "step_1_prompt.txt")

    with reader.Skipped() as skipped:
        record = reader.read_step(conv, 1, skipped)

    assert record["prompt"] is None
    assert capsys.readouterr().err == (
        "Warning: 1 file(s) left out (PermissionError: 1) in step_1_prompt.txt\n"
    )


@pytest.mark.parametrize(
    ("content", "reason"),
    [("{broken", "invalid JSON"), ("[1]", "not a JSON object")],
)
def test_bad_params_file_is_reported(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    content: str,
    reason: str,
) -> None:
    conv = tmp_path / "conversation_data"
    write_step(conv, 1, _claude_raw())
    (conv / "step_1_all_params.json").write_text(content, encoding="utf-8")

    with reader.Skipped() as skipped:
        record = reader.read_step(conv, 1, skipped)

    assert record["params"] == {}
    assert capsys.readouterr().err == (
        f"Warning: 1 file(s) left out ({reason}: 1) in step_1_all_params.json\n"
    )


def test_legacy_conversation_read_twice_counts_once(tmp_path: Path) -> None:
    conv = tmp_path / "conversation_data"
    conv.mkdir()
    (conv / "conversation.json").write_text("{broken", encoding="utf-8")
    skipped = reader.Skipped()
    records, _ = reader.read_run_steps(tmp_path.as_uri(), skipped)
    assert records[0]["conversation_error"] == reader.CONVERSATION_UNREADABLE
    assert skipped.count(expected=False) == 1


def test_missing_files_give_no_warning(tmp_path: Path) -> None:
    conv = tmp_path / "conversation_data"
    write_step(conv, 1, None, prompt=None)
    write_step(conv, 2, None, params={"stream_file": str(tmp_path / "gone")})
    write_step(conv, 3, {"stream_file": str(tmp_path / "gone")})
    skipped = reader.Skipped()
    reader.read_step(conv, 1, skipped)
    reader.read_step(conv, 2, skipped)
    reader.read_step(conv, 3, skipped)
    assert skipped.count(expected=False) == 0


# --- one warning per run ----------------------------------------------------


def _db_with_broken_runs(tmp_path: Path) -> Path:
    """Two runs, each with two broken conversation files."""
    db = make_db(tmp_path)
    for run_id in ("run-a", "run-b"):
        conv = tmp_path / run_id / "conversation_data"
        conv.mkdir(parents=True)
        (conv / "step_1_conversation.json").write_text("{broken", encoding="utf-8")
        (conv / "step_2_conversation.json").write_text("{broken", encoding="utf-8")
        add_run(db, run_id, (tmp_path / run_id).as_uri())
    return db


def _warnings(err: str) -> list[str]:
    return [line for line in err.splitlines() if line.startswith("Warning: ")]


def test_collect_headless_prints_one_warning(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source = importlib.import_module("_source_mlflow")
    db = _db_with_broken_runs(tmp_path)

    source.collect_headless(argparse.Namespace(db_path=str(db), limit=None))

    (warning,) = _warnings(capsys.readouterr().err)
    assert warning.startswith("Warning: 4 file(s) left out (invalid JSON: 4)")


@pytest.mark.parametrize(
    ("script", "args", "broken"),
    [
        ("get_latest_mlflow_db_entries", [], 4),
        ("search_mlflow_artifacts", ["needle"], 4),
        ("inspect_mlflow_run", ["run-a"], 2),
        ("extract_mlflow_tool_calls", ["--unique"], 4),
        ("extract_mlflow_tool_calls", ["--run", "run-a"], 2),
    ],
)
def test_script_main_prints_one_warning(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    script: str,
    args: list[str],
    broken: int,
) -> None:
    module = importlib.import_module(script)
    db = _db_with_broken_runs(tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", [script, *args, "--db-path", str(db)])

    module.main()

    (warning,) = _warnings(capsys.readouterr().err)
    assert warning.startswith(f"Warning: {broken} file(s) left out")


# --- steps ------------------------------------------------------------------


def _claude_raw() -> dict[str, object]:
    return {"messages": claude_messages()}


def test_steps_numerically_ordered(tmp_path: Path) -> None:
    conv = tmp_path / "conversation_data"
    write_step(conv, 10, _claude_raw())
    write_step(conv, 9, _claude_raw())
    records, problem = reader.read_run_steps(tmp_path.as_uri(), reader.Skipped())
    assert problem is None
    assert [r["step"] for r in records] == [9, 10]


def test_step_prompt_only(tmp_path: Path) -> None:
    conv = tmp_path / "conversation_data"
    write_step(conv, 1, None, prompt="do it")
    records, problem = reader.read_run_steps(tmp_path.as_uri(), reader.Skipped())
    assert problem is None
    (record,) = records
    assert record["prompt"] == "do it"
    assert record["response"] is None
    assert record["conversation_error"] == (
        "conversation artifact missing (step failed?)"
    )
    assert record["messages"] == []


def test_step_conversation_only(tmp_path: Path) -> None:
    conv = tmp_path / "conversation_data"
    write_step(conv, 1, _claude_raw(), prompt=None, text="hello")
    records, _ = reader.read_run_steps(tmp_path.as_uri(), reader.Skipped())
    (record,) = records
    assert record["prompt"] is None
    assert record["response"] == "hello"
    assert record["conversation_error"] is None
    assert record["source"] == "messages"
    assert record["messages"] == claude_messages()


def test_step_conversation_unreadable(tmp_path: Path) -> None:
    conv = tmp_path / "conversation_data"
    conv.mkdir()
    (conv / "step_1_conversation.json").write_text("{broken", encoding="utf-8")
    record = reader.read_step(conv, 1, reader.Skipped())
    assert record["conversation_error"] == "conversation artifact unreadable"
    assert record["response"] is None


def test_legacy_conversation_json(tmp_path: Path) -> None:
    conv = tmp_path / "conversation_data"
    conv.mkdir()
    data = {
        "prompt": "legacy prompt",
        "response_data": {"text": "old", "raw_response": _claude_raw()},
    }
    (conv / "conversation.json").write_text(json.dumps(data), encoding="utf-8")
    records, problem = reader.read_run_steps(tmp_path.as_uri(), reader.Skipped())
    assert problem is None
    (record,) = records
    assert record["step"] == 0
    assert record["prompt"] == "legacy prompt"
    assert record["response"] == "old"
    assert record["source"] == "messages"


def test_step_params_loaded(tmp_path: Path) -> None:
    conv = tmp_path / "conversation_data"
    write_step(conv, 2, _claude_raw())
    (conv / "step_2_all_params.json").write_text(
        json.dumps({"step_name": "implement"}), encoding="utf-8"
    )
    record = reader.read_step(conv, 2, reader.Skipped())
    assert record["params"] == {"step_name": "implement"}


def test_step_params_default_empty(tmp_path: Path) -> None:
    conv = tmp_path / "conversation_data"
    write_step(conv, 2, _claude_raw())
    assert reader.read_step(conv, 2, reader.Skipped())["params"] == {}


def test_step_tool_trace_from_raw_response(tmp_path: Path) -> None:
    conv = tmp_path / "conversation_data"
    trace = [
        {"type": "tool_use_start", "name": "a", "ts": "2026-12-13T09:00:00+00:00"},
        "not a dict",
    ]
    write_step(conv, 1, {"tool_trace": trace})
    record = reader.read_step(conv, 1, reader.Skipped())
    assert record["tool_trace"] == [trace[0]]


def test_step_tool_trace_default_empty(tmp_path: Path) -> None:
    conv = tmp_path / "conversation_data"
    write_step(conv, 1, _claude_raw())
    assert reader.read_step(conv, 1, reader.Skipped())["tool_trace"] == []
    write_step(conv, 2, None)
    assert reader.read_step(conv, 2, reader.Skipped())["tool_trace"] == []


def test_run_without_conversation_artifacts(tmp_path: Path) -> None:
    records, problem = reader.read_run_steps(tmp_path.as_uri(), reader.Skipped())
    assert records == []
    assert problem == "no conversation artifacts"


def test_run_artifact_problem_passed_through() -> None:
    records, problem = reader.read_run_steps("s3://bucket/x", reader.Skipped())
    assert records == []
    assert problem == "unsupported artifact URI (s3)"
