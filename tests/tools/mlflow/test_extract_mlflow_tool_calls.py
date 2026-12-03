"""Unit tests for tools/mlflow/extract_mlflow_tool_calls.py."""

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

extract = importlib.import_module("extract_mlflow_tool_calls")


def _tool_use(call_id: str, name: str) -> dict[str, Any]:
    return {"type": "tool_use", "id": call_id, "name": name, "input": {}}


def _tool_result(call_id: str, content: Any) -> dict[str, Any]:
    return {"type": "tool_result", "tool_use_id": call_id, "content": content}


def _assistant(*blocks: dict[str, Any]) -> dict[str, Any]:
    return {"type": "assistant", "message": {"content": list(blocks)}}


def _user(*blocks: dict[str, Any], **extra: Any) -> dict[str, Any]:
    return {"type": "user", "message": {"content": list(blocks)}, **extra}


def _run_main(monkeypatch: pytest.MonkeyPatch, db: Path, out: Path, *args: str) -> None:
    argv = ["extract_mlflow_tool_calls.py", "--db-path", str(db), "--output", str(out)]
    monkeypatch.setattr(sys, "argv", [*argv, *args])
    extract.main()


def _read(path: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


# --- extract_pairs ----------------------------------------------------------


def test_extract_pairs_single_block_uses_tool_use_result() -> None:
    msgs = [
        _assistant(_tool_use("a", "Read")),
        _user(_tool_result("a", "block text"), tool_use_result={"file": "x"}),
    ]
    pairs = extract.extract_pairs(msgs)
    assert len(pairs) == 1
    assert pairs[0]["tool_call"]["name"] == "Read"
    assert pairs[0]["tool_result"] == {"file": "x"}


def test_extract_pairs_parallel_calls_matched_by_id() -> None:
    msgs = [
        _assistant(_tool_use("a", "Read"), _tool_use("b", "Grep")),
        _user(
            _tool_result("b", "grep out"),
            _tool_result("a", "read out"),
            tool_use_result="ambiguous",
        ),
    ]
    pairs = extract.extract_pairs(msgs)
    assert [p["tool_call"]["id"] for p in pairs] == ["a", "b"]
    assert [p["tool_result"] for p in pairs] == ["read out", "grep out"]


def test_extract_pairs_call_without_result() -> None:
    pairs = extract.extract_pairs([_assistant(_tool_use("a", "Read"))])
    assert len(pairs) == 1
    assert pairs[0]["tool_result"] is None


# --- --run ------------------------------------------------------------------


def _two_step_run(tmp_path: Path) -> Path:
    db = make_db(tmp_path)
    art = tmp_path / "art1"
    conv = art / "conversation_data"
    stream = write_ndjson(tmp_path / "streams" / "s0.ndjson", claude_messages())
    write_step(conv, 0, {"stream_file": str(stream)})
    trace = [
        {"type": "tool_use_start", "name": "Read", "args": {}, "tool_use_id": "t9"}
    ]
    write_step(conv, 1, {"tool_trace": trace})
    add_run(db, "run-aaa111", art.as_uri())
    return db


def test_run_writes_pairs_from_all_steps(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db = _two_step_run(tmp_path)
    out = tmp_path / "out"
    _run_main(monkeypatch, db, out, "--run", "run-aaa")
    stdout = capsys.readouterr().out

    files = sorted(p.name for p in out.iterdir())
    assert files == ["01_tool_Bash.json", "02_tool_Read.json"]

    first = _read(out / "01_tool_Bash.json")
    assert first["tool_result"] == "permission denied"
    assert first["step"] == 0
    assert first["source"] == "stream_file"

    second = _read(out / "02_tool_Read.json")
    assert second["tool_result"] is None
    assert second["step"] == 1
    assert second["source"] == "tool_trace"

    assert "  stream_file: found (" in stdout
    assert "  tool_trace: found" in stdout
    assert "  messages: missing" in stdout


def test_run_without_sources_lists_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db = make_db(tmp_path)
    art = tmp_path / "art"
    write_step(art / "conversation_data", 0, {})
    add_run(db, "run-bbb", art.as_uri())
    out = tmp_path / "out"
    _run_main(monkeypatch, db, out, "--run", "run-bbb")
    stdout = capsys.readouterr().out
    assert "  messages: missing" in stdout
    assert "  stream_file: missing" in stdout
    assert "  tool_trace: missing" in stdout
    assert "No tool calls found." in stdout
    assert not out.exists()


def test_run_artifact_directory_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db = make_db(tmp_path)
    add_run(db, "run-ccc", (tmp_path / "gone").as_uri())
    out = tmp_path / "out"
    _run_main(monkeypatch, db, out, "--run", "run-ccc")
    stdout = capsys.readouterr().out
    assert "Conversation: artifact directory missing" in stdout
    assert "No tool calls found." not in stdout
    assert not out.exists()


def test_run_ambiguous_prefix(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db = make_db(tmp_path)
    add_run(db, "run-ddd1", tmp_path.as_uri())
    add_run(db, "run-ddd2", tmp_path.as_uri(), start_time=2)
    out = tmp_path / "out"
    _run_main(monkeypatch, db, out, "--run", "run-ddd")
    stdout = capsys.readouterr().out
    assert "Error: ambiguous prefix" in stdout
    assert "run-ddd1" in stdout and "run-ddd2" in stdout
    assert not out.exists()


# --- --unique ---------------------------------------------------------------


def test_unique_prefers_pair_with_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db = make_db(tmp_path)
    old = tmp_path / "old"
    msgs = [
        _assistant(_tool_use("o1", "X")),
        _user(_tool_result("o1", "block"), tool_use_result="old result"),
    ]
    write_step(old / "conversation_data", 0, {"messages": msgs})
    add_run(db, "run-old", old.as_uri(), start_time=1)

    new = tmp_path / "new"
    trace = [{"type": "tool_use_start", "name": "X", "args": {}, "tool_use_id": "n1"}]
    write_step(new / "conversation_data", 0, {"tool_trace": trace})
    add_run(db, "run-new", new.as_uri(), start_time=2)

    add_run(db, "run-gone", (tmp_path / "gone").as_uri(), start_time=3)

    out = tmp_path / "out"
    _run_main(monkeypatch, db, out, "--unique")
    stdout = capsys.readouterr().out

    written = _read(out / "tool_X.json")
    assert written["tool_result"] == "old result"
    assert written["source"] == "messages"
    assert "Sources over 2 steps: " in stdout
    assert "  artifact directory missing: 1 run" in stdout
