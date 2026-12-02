"""Unit tests for tools/mlflow/search_mlflow_artifacts.py."""

from __future__ import annotations

import importlib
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

search_artifacts = importlib.import_module("search_mlflow_artifacts")


def _run_main(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    db: Path,
    query: str,
    field: str,
) -> str:
    argv = ["search_mlflow_artifacts.py", query, "--field", field, "--db-path", str(db)]
    monkeypatch.setattr(sys, "argv", argv)
    search_artifacts.main()
    return capsys.readouterr().out


def test_prompt_of_step_without_conversation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db = make_db(tmp_path)
    art = tmp_path / "art"
    write_step(art / "conversation_data", 0, None, prompt="fix the zebra bug")
    add_run(db, "run-prompt", art.as_uri())

    out = _run_main(monkeypatch, capsys, db, "zebra", "prompt")

    assert "Found 1 runs with matches." in out
    assert "Run: run-prompt" in out
    assert "[step 0] prompt:" in out
    assert "conversation artifact missing (step failed?): 1 step" in out


def test_tool_name_only_in_tool_trace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db = make_db(tmp_path)
    art = tmp_path / "art"
    trace = [
        {
            "type": "tool_use_start",
            "name": "unique_tool_xyz",
            "args": {"file_path": "a.py"},
            "tool_use_id": "t1",
        }
    ]
    write_step(art / "conversation_data", 0, {"tool_trace": trace})
    add_run(db, "run-trace", art.as_uri())

    out = _run_main(monkeypatch, capsys, db, "unique_tool_xyz", "tools")

    assert "Found 1 runs with matches." in out
    assert "tool_call:unique_tool_xyz" in out
    assert "tool_trace found 1" in out


def test_result_only_in_stream_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db = make_db(tmp_path)
    art = tmp_path / "art"
    stream = write_ndjson(tmp_path / "streams" / "s0.ndjson", claude_messages())
    write_step(art / "conversation_data", 0, {"stream_file": str(stream)})
    add_run(db, "run-stream", art.as_uri())

    out = _run_main(monkeypatch, capsys, db, "permission denied", "results")

    assert "Found 1 runs with matches." in out
    assert "[step 0] tool_result:" in out
    assert "stream_file found 1" in out


def test_response_text(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db = make_db(tmp_path)
    art = tmp_path / "art"
    write_step(art / "conversation_data", 0, {}, text="the final walrus answer")
    add_run(db, "run-resp", art.as_uri())

    out = _run_main(monkeypatch, capsys, db, "walrus", "response")

    assert "Found 1 runs with matches." in out
    assert "[step 0] response:" in out


def test_no_match_prints_summary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db = make_db(tmp_path)
    art = tmp_path / "art"
    write_step(art / "conversation_data", 0, {})
    add_run(db, "run-none", art.as_uri())
    add_run(db, "run-gone", (tmp_path / "gone").as_uri(), start_time=2)

    out = _run_main(monkeypatch, capsys, db, "nothing-matches-this", "all")

    assert "Found 0 runs with matches." in out
    assert "Sources over 1 step: messages missing 1" in out
    assert "  artifact directory missing: 1 run" in out
