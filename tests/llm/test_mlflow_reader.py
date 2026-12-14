"""Tests for the read-only MLflow reader: steps, artifact URIs and tool timings."""

import json
import sqlite3
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.llm import mlflow_reader

# --- mlflow_steps -----------------------------------------------------------


def _make_db(db: Path, artifact_uri: str, tags: dict[str, str]) -> None:
    conn = sqlite3.connect(db)
    try:
        conn.execute(
            "CREATE TABLE runs (run_uuid TEXT, artifact_uri TEXT, "
            "lifecycle_stage TEXT, start_time INTEGER)"
        )
        conn.execute("CREATE TABLE tags (run_uuid TEXT, key TEXT, value TEXT)")
        conn.execute("CREATE TABLE metrics (run_uuid TEXT, key TEXT)")
        conn.execute(
            "INSERT INTO runs VALUES (?, ?, 'active', ?)",
            ("run1", artifact_uri, int(time.time() * 1000)),
        )
        conn.executemany("INSERT INTO tags VALUES ('run1', ?, ?)", list(tags.items()))
        conn.execute("INSERT INTO metrics VALUES ('run1', 'duration_ms')")
        conn.commit()
    finally:
        conn.close()


@pytest.fixture
def mlflow_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A one-run MLflow DB; returns the run's conversation_data folder."""
    artifacts = tmp_path / "artifacts"
    folder = artifacts / "conversation_data"
    folder.mkdir(parents=True)
    db = tmp_path / "mlflow.db"
    _make_db(
        db,
        artifacts.as_uri(),
        {"workflow": "implement", "ci.build_url": "https://jenkins/job/1/"},
    )
    monkeypatch.setattr(mlflow_reader, "mlflow_db", lambda: db)
    return folder


def _write_step(folder: Path, n: int, params: dict[str, Any]) -> None:
    (folder / f"step_{n}_prompt.txt").write_text("prompt", encoding="utf-8")
    (folder / f"step_{n}_all_params.json").write_text(
        json.dumps(params), encoding="utf-8"
    )


def test_mlflow_steps_lists_failed_step(mlflow_run: Path) -> None:
    _write_step(mlflow_run, 1, {"workflow": "implement", "step_name": "implement_task"})

    rows = mlflow_reader.mlflow_steps(time.time() - 3600)

    assert len(rows) == 1
    row = rows[0]
    assert row["run_id"] == "run1"
    assert row["step"] == 1
    assert row["workflow"] == "implement"
    assert row["step_name"] == "implement_task"
    assert row["session_id"] is None
    assert row["stream_file_url"] is None
    assert row["started_at"] is None
    assert row["ended_at"] is None
    assert row["status"] is None
    assert row["has_duration_metric"] is True


def test_mlflow_steps_reads_step_times(mlflow_run: Path) -> None:
    _write_step(
        mlflow_run,
        1,
        {
            "workflow": "implement",
            "started_at": "2026-12-13T10:00:00+00:00",
            "ended_at": "2026-12-13T10:05:00+00:00",
            "status": "finished",
        },
    )

    (row,) = mlflow_reader.mlflow_steps(time.time() - 3600)

    assert row["started_at"] == "2026-12-13T10:00:00+00:00"
    assert row["ended_at"] == "2026-12-13T10:05:00+00:00"
    assert row["status"] == "finished"


def test_mlflow_steps_reads_session_and_stream_url(mlflow_run: Path) -> None:
    url = "https://jenkins/job/1/artifact/logs/claude-sessions/s.ndjson"
    _write_step(
        mlflow_run,
        2,
        {
            "workflow": "implement",
            "step_name": "commit_message",
            "branch_name": "1-x",
            "stream_file_url": url,
        },
    )
    (mlflow_run / "step_2_conversation.json").write_text(
        json.dumps({"response_data": {"session_id": "sess-1"}}), encoding="utf-8"
    )

    (row,) = mlflow_reader.mlflow_steps(time.time() - 3600)

    assert row["session_id"] == "sess-1"
    assert row["stream_file_url"] == url
    assert row["branch_name"] == "1-x"


def test_mlflow_steps_reads_tag_values(mlflow_run: Path) -> None:
    _write_step(mlflow_run, 1, {})

    (row,) = mlflow_reader.mlflow_steps(time.time() - 3600)

    assert row["tags"]["workflow"] == "implement"
    assert row["tags"]["ci.build_url"] == "https://jenkins/job/1/"
    assert row["workflow"] is None


def test_mlflow_steps_unreadable_params_give_empty_fields(mlflow_run: Path) -> None:
    (mlflow_run / "step_3_prompt.txt").write_text("prompt", encoding="utf-8")
    (mlflow_run / "step_3_all_params.json").write_text("{broken", encoding="utf-8")

    (row,) = mlflow_reader.mlflow_steps(time.time() - 3600)

    assert row["step"] == 3
    assert row["workflow"] is None
    assert row["step_name"] is None


# --- artifact_dir -----------------------------------------------------------


def test_artifact_dir_file_uri_with_encoded_space(tmp_path: Path) -> None:
    target = tmp_path / "a b"
    target.mkdir()
    uri = target.as_uri()
    assert "%20" in uri
    path, problem = mlflow_reader.artifact_dir(uri)
    assert problem is None
    assert path == target


def test_artifact_dir_scheme_less_absolute_path(tmp_path: Path) -> None:
    path, problem = mlflow_reader.artifact_dir(str(tmp_path))
    assert problem is None
    assert path == tmp_path


def test_artifact_dir_unsupported_scheme() -> None:
    path, problem = mlflow_reader.artifact_dir("s3://bucket/x")
    assert path is None
    assert problem == "unsupported artifact URI (s3)"


def test_artifact_dir_missing_directory(tmp_path: Path) -> None:
    path, problem = mlflow_reader.artifact_dir((tmp_path / "gone").as_uri())
    assert path is None
    assert problem == "artifact directory missing"


def test_artifact_dir_drive_path_is_local_not_unsupported() -> None:
    path, problem = mlflow_reader.artifact_dir("C:/does/not/exist")
    assert path is None
    assert problem == "artifact directory missing"


# --- parse_ts ---------------------------------------------------------------


def test_parse_ts_aware_utc() -> None:
    parsed = mlflow_reader.parse_ts("2026-12-13T09:00:00+00:00")
    assert isinstance(parsed, datetime)
    assert parsed.utcoffset() == timedelta(0)


@pytest.mark.parametrize(
    "value", ["2026-12-13T09:00:00", "not a time", None, 1765616400]
)
def test_parse_ts_rejects(value: Any) -> None:
    assert mlflow_reader.parse_ts(value) is None


# --- tool_timings -----------------------------------------------------------

_T0 = "2026-12-13T09:00:00.000000+00:00"
_T1 = "2026-12-13T09:00:02.500000+00:00"


def test_tool_timings_paired_stamped_call_has_duration() -> None:
    trace = [
        {"type": "tool_use_start", "name": "Bash", "tool_use_id": "u1", "ts": _T0},
        {"type": "tool_result", "name": "Bash", "tool_use_id": "u1", "ts": _T1},
    ]
    assert mlflow_reader.tool_timings(trace) == [
        {"name": "Bash", "ts": _T0, "duration_s": 2.5}
    ]


def test_tool_timings_unstamped_result_has_no_duration() -> None:
    trace = [
        {"type": "tool_use_start", "name": "a", "ts": _T0},
        {"type": "tool_result", "name": "a"},
    ]
    assert mlflow_reader.tool_timings(trace) == [
        {"name": "a", "ts": _T0, "duration_s": None}
    ]


def test_tool_timings_aware_call_naive_result_no_duration() -> None:
    trace = [
        {"type": "tool_use_start", "name": "a", "ts": _T0},
        {"type": "tool_result", "name": "a", "ts": "2026-12-13T09:00:02"},
    ]
    rows = mlflow_reader.tool_timings(trace)
    assert rows[0]["duration_s"] is None


def test_tool_timings_unpaired_call_has_no_duration() -> None:
    trace = [
        {"type": "tool_use_start", "name": "a", "ts": _T0},
        {"type": "tool_result", "name": "b", "ts": _T1},
    ]
    assert mlflow_reader.tool_timings(trace) == [
        {"name": "a", "ts": _T0, "duration_s": None}
    ]


def test_tool_timings_pairs_by_tool_run_id() -> None:
    trace = [
        {"type": "tool_use_start", "name": "a", "tool_run_id": "r1", "ts": _T0},
        {"type": "tool_use_start", "name": "a", "tool_run_id": "r2", "ts": _T0},
        {"type": "tool_result", "name": "a", "tool_run_id": "r2", "ts": _T1},
    ]
    rows = mlflow_reader.tool_timings(trace)
    assert [r["duration_s"] for r in rows] == [None, 2.5]


def test_tool_timings_skips_non_dicts() -> None:
    trace = ["x", None, {"type": "tool_use_start", "name": "a"}]
    assert mlflow_reader.tool_timings(trace) == [
        {"name": "a", "ts": None, "duration_s": None}
    ]
