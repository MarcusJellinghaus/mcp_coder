"""Unit tests for tools/mlflow/_mlflow_reader.py: URIs, run lookup, NDJSON, steps."""

from __future__ import annotations

import importlib
import json
import sqlite3
from pathlib import Path

from tests.tools.mlflow.mlflow_fixtures import (
    add_run,
    claude_messages,
    make_db,
    write_ndjson,
    write_step,
)

reader = importlib.import_module("_mlflow_reader")


# --- artifact_dir -----------------------------------------------------------


def test_artifact_dir_file_uri_with_encoded_space(tmp_path: Path) -> None:
    target = tmp_path / "a b"
    target.mkdir()
    uri = target.as_uri()
    assert "%20" in uri
    path, problem = reader.artifact_dir(uri)
    assert problem is None
    assert path == target


def test_artifact_dir_scheme_less_absolute_path(tmp_path: Path) -> None:
    path, problem = reader.artifact_dir(str(tmp_path))
    assert problem is None
    assert path == tmp_path


def test_artifact_dir_unsupported_scheme() -> None:
    path, problem = reader.artifact_dir("s3://bucket/x")
    assert path is None
    assert problem == "unsupported artifact URI (s3)"


def test_artifact_dir_missing_directory(tmp_path: Path) -> None:
    path, problem = reader.artifact_dir((tmp_path / "gone").as_uri())
    assert path is None
    assert problem == "artifact directory missing"


def test_artifact_dir_drive_path_is_local_not_unsupported() -> None:
    path, problem = reader.artifact_dir("C:/does/not/exist")
    assert path is None
    assert problem == "artifact directory missing"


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
    assert reader.read_ndjson(tmp_path / "none.ndjson") is None


def test_read_ndjson_empty_file(tmp_path: Path) -> None:
    path = write_ndjson(tmp_path / "e.ndjson", [])
    assert reader.read_ndjson(path) == []


def test_read_ndjson_skips_bad_lines(tmp_path: Path) -> None:
    path = write_ndjson(
        tmp_path / "s.ndjson",
        [{"a": 1}, "not json", [1], "", {"b": 2}],
        tail=b'{"c": 3',
    )
    assert reader.read_ndjson(path) == [{"a": 1}, {"b": 2}]


def test_read_ndjson_truncated_utf8_tail(tmp_path: Path) -> None:
    path = write_ndjson(tmp_path / "u.ndjson", [{"a": "€"}], tail=b"\xe2\x82")
    assert reader.read_ndjson(path) == [{"a": "€"}]


# --- steps ------------------------------------------------------------------


def _claude_raw() -> dict[str, object]:
    return {"messages": claude_messages()}


def test_steps_numerically_ordered(tmp_path: Path) -> None:
    conv = tmp_path / "conversation_data"
    write_step(conv, 10, _claude_raw())
    write_step(conv, 9, _claude_raw())
    records, problem = reader.read_run_steps(tmp_path.as_uri())
    assert problem is None
    assert [r["step"] for r in records] == [9, 10]


def test_step_prompt_only(tmp_path: Path) -> None:
    conv = tmp_path / "conversation_data"
    write_step(conv, 1, None, prompt="do it")
    records, problem = reader.read_run_steps(tmp_path.as_uri())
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
    records, _ = reader.read_run_steps(tmp_path.as_uri())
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
    record = reader.read_step(conv, 1)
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
    records, problem = reader.read_run_steps(tmp_path.as_uri())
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
    record = reader.read_step(conv, 2)
    assert record["params"] == {"step_name": "implement"}


def test_step_params_default_empty(tmp_path: Path) -> None:
    conv = tmp_path / "conversation_data"
    write_step(conv, 2, _claude_raw())
    assert reader.read_step(conv, 2)["params"] == {}


def test_step_tool_trace_from_raw_response(tmp_path: Path) -> None:
    conv = tmp_path / "conversation_data"
    trace = [
        {"type": "tool_use_start", "name": "a", "ts": "2026-12-13T09:00:00+00:00"},
        "not a dict",
    ]
    write_step(conv, 1, {"tool_trace": trace})
    record = reader.read_step(conv, 1)
    assert record["tool_trace"] == [trace[0]]


def test_step_tool_trace_default_empty(tmp_path: Path) -> None:
    conv = tmp_path / "conversation_data"
    write_step(conv, 1, _claude_raw())
    assert reader.read_step(conv, 1)["tool_trace"] == []
    write_step(conv, 2, None)
    assert reader.read_step(conv, 2)["tool_trace"] == []


def test_run_without_conversation_artifacts(tmp_path: Path) -> None:
    records, problem = reader.read_run_steps(tmp_path.as_uri())
    assert records == []
    assert problem == "no conversation artifacts"


def test_run_artifact_problem_passed_through() -> None:
    records, problem = reader.read_run_steps("s3://bucket/x")
    assert records == []
    assert problem == "unsupported artifact URI (s3)"
