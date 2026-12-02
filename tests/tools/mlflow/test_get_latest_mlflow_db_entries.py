"""Unit tests for tools/mlflow/get_latest_mlflow_db_entries.py."""

from __future__ import annotations

import importlib
import json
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

latest = importlib.import_module("get_latest_mlflow_db_entries")


def _run_main(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], db: Path
) -> str:
    argv = ["get_latest_mlflow_db_entries.py", "--db-path", str(db), "--limit", "5"]
    monkeypatch.setattr(sys, "argv", argv)
    latest.main()
    return capsys.readouterr().out


def _trace(*names: str) -> list[dict[str, object]]:
    return [
        {"type": "tool_use_start", "name": name, "args": {}, "tool_use_id": f"t{i}"}
        for i, name in enumerate(names)
    ]


def test_stream_file_and_tool_trace_steps(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db = make_db(tmp_path)
    conv = tmp_path / "art" / "conversation_data"
    stream = write_ndjson(tmp_path / "streams" / "s0.ndjson", claude_messages())
    write_step(conv, 0, {"stream_file": str(stream)}, prompt="first prompt")
    write_step(
        conv,
        1,
        {"tool_trace": _trace("Read", "Grep")},
        prompt="second prompt",
        text="final answer",
    )
    add_run(db, "run-1", (tmp_path / "art").as_uri())

    out = _run_main(monkeypatch, capsys, db)

    assert "Steps: 2" in out
    assert "Prompt (step 0): first prompt" in out
    assert "Response (last step): final answer" in out
    assert "step 0: stream_file: assistant 1, result 1, system 1, user 1" in out
    assert "step 1: tool_trace: 2 tool calls" in out


def test_last_step_without_conversation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db = make_db(tmp_path)
    conv = tmp_path / "art" / "conversation_data"
    write_step(conv, 0, {"tool_trace": _trace("Read")})
    write_step(conv, 1, None, prompt="failed step")
    add_run(db, "run-fail", (tmp_path / "art").as_uri())

    out = _run_main(monkeypatch, capsys, db)

    assert "Steps: 2" in out
    assert "Response (last step): no response recorded" in out
    assert "step 1: conversation artifact missing (step failed?)" in out


def test_legacy_conversation_json(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db = make_db(tmp_path)
    conv = tmp_path / "art" / "conversation_data"
    conv.mkdir(parents=True)
    data = {
        "prompt": "legacy prompt",
        "response_data": {"text": "legacy answer", "raw_response": {}},
    }
    (conv / "conversation.json").write_text(json.dumps(data), encoding="utf-8")
    add_run(db, "run-legacy", (tmp_path / "art").as_uri())

    out = _run_main(monkeypatch, capsys, db)

    assert "Steps: 1" in out
    assert "Prompt (step 0): legacy prompt" in out
    assert "Response (last step): legacy answer" in out


def test_steps_without_source_list_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db = make_db(tmp_path)
    write_step(tmp_path / "art" / "conversation_data", 0, {})
    add_run(db, "run-none", (tmp_path / "art").as_uri())

    out = _run_main(monkeypatch, capsys, db)

    assert "step 0: no source found" in out
    assert "  messages: missing" in out
    assert "  stream_file: missing" in out
    assert "  tool_trace: missing" in out


def test_prompt_label_names_first_step_present(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db = make_db(tmp_path)
    conv = tmp_path / "art" / "conversation_data"
    write_step(conv, 2, {"tool_trace": _trace("Read")}, prompt="later prompt")
    add_run(db, "run-no-step0", (tmp_path / "art").as_uri())

    out = _run_main(monkeypatch, capsys, db)

    assert "Prompt (step 2): later prompt" in out
    assert "Prompt (step 0)" not in out


def test_empty_step_lists_sources_when_other_step_found(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db = make_db(tmp_path)
    conv = tmp_path / "art" / "conversation_data"
    write_step(conv, 0, {"tool_trace": _trace("Read")})
    write_step(conv, 1, {})
    add_run(db, "run-mixed", (tmp_path / "art").as_uri())

    out = _run_main(monkeypatch, capsys, db)

    assert "step 0: tool_trace: 1 tool call" in out
    assert "step 1: no source found" in out
    assert "step 0 sources:" not in out
    empty_step = out[out.index("step 1 sources:") :]
    assert "  messages: missing" in empty_step
    assert "  stream_file: missing" in empty_step
    assert "  tool_trace: missing" in empty_step


@pytest.mark.parametrize(
    ("uri_kind", "expected"),
    [
        ("missing_dir", "Conversation: artifact directory missing"),
        ("s3", "Conversation: unsupported artifact URI (s3)"),
    ],
)
def test_problem_run_does_not_stop_listing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    uri_kind: str,
    expected: str,
) -> None:
    db = make_db(tmp_path)
    bad_uri = (tmp_path / "gone").as_uri() if uri_kind == "missing_dir" else "s3://b/k"
    add_run(db, "run-bad", bad_uri, start_time=2)
    stream = write_ndjson(tmp_path / "streams" / "s0.ndjson", claude_messages())
    write_step(tmp_path / "art" / "conversation_data", 0, {"stream_file": str(stream)})
    add_run(db, "run-good", (tmp_path / "art").as_uri(), start_time=1)

    out = _run_main(monkeypatch, capsys, db)

    assert expected in out
    good = out[out.index("ID: run-good") :]
    assert "Steps: 1" in good
    assert "step 0: stream_file:" in good
