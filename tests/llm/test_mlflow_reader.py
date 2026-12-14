"""Tests for the read-only MLflow reader: steps, artifact URIs and tool timings."""

import json
import sqlite3
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.config.mlflow_config import MLflowConfig
from mcp_coder.llm import mlflow_reader

# --- mlflow_steps -----------------------------------------------------------


def _create_tables(conn: sqlite3.Connection) -> None:
    conn.execute(
        "CREATE TABLE runs (run_uuid TEXT, artifact_uri TEXT, "
        "lifecycle_stage TEXT, start_time INTEGER, end_time INTEGER)"
    )
    conn.execute("CREATE TABLE tags (run_uuid TEXT, key TEXT, value TEXT)")
    conn.execute("CREATE TABLE metrics (run_uuid TEXT, key TEXT)")


def _make_db(db: Path, artifact_uri: str, tags: dict[str, str]) -> None:
    conn = sqlite3.connect(db)
    try:
        _create_tables(conn)
        conn.execute(
            "INSERT INTO runs VALUES (?, ?, 'active', ?, NULL)",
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


def test_mlflow_steps_lists_steps_in_order(mlflow_run: Path) -> None:
    for n in (10, 2, 1):
        _write_step(mlflow_run, n, {})

    rows = mlflow_reader.mlflow_steps(time.time() - 3600)

    assert [row["step"] for row in rows] == [1, 2, 10]


# --- step files -------------------------------------------------------------


def test_step_numbers_sorted_numerically(tmp_path: Path) -> None:
    for name in ("step_10_prompt.txt", "step_2_prompt.txt", "step_3_x.json"):
        (tmp_path / name).write_text("", encoding="utf-8")
    assert mlflow_reader.step_numbers(tmp_path) == [2, 10]


def test_step_numbers_missing_folder(tmp_path: Path) -> None:
    assert mlflow_reader.step_numbers(tmp_path / "gone") == []


def test_read_step_params_non_object_is_empty(tmp_path: Path) -> None:
    (tmp_path / "step_1_all_params.json").write_text("[1]", encoding="utf-8")
    assert mlflow_reader.read_step_params(tmp_path, 1) == {}
    assert mlflow_reader.read_step_params(tmp_path, 2) == {}


def test_read_tool_trace_returns_list(tmp_path: Path) -> None:
    trace = [{"type": "tool_use_start", "name": "Bash"}]
    (tmp_path / "step_1_tool_trace.json").write_text(
        json.dumps(trace), encoding="utf-8"
    )
    assert mlflow_reader.read_tool_trace(tmp_path, 1) == trace


@pytest.mark.parametrize("content", [None, '{"a": 1}', "{broken"])
def test_read_tool_trace_missing_or_not_a_list(
    tmp_path: Path, content: str | None
) -> None:
    if content is not None:
        (tmp_path / "step_1_tool_trace.json").write_text(content, encoding="utf-8")
    assert mlflow_reader.read_tool_trace(tmp_path, 1) == []


# --- connect_ro -------------------------------------------------------------


def test_connect_ro_path_with_hash_opens_that_file(tmp_path: Path) -> None:
    folder = tmp_path / "a#b"
    folder.mkdir()
    db = folder / "mlflow.db"
    conn = sqlite3.connect(db)
    conn.execute("CREATE TABLE marker (v TEXT)")
    conn.execute("INSERT INTO marker VALUES ('here')")
    conn.commit()
    conn.close()

    ro = mlflow_reader.connect_ro(db)
    try:
        assert ro.execute("SELECT v FROM marker").fetchall() == [("here",)]
        with pytest.raises(sqlite3.OperationalError):
            ro.execute("INSERT INTO marker VALUES ('x')")
    finally:
        ro.close()


# --- find_build_runs --------------------------------------------------------

_JOB = "Windows-Agents/Executor"


def _use_uri(monkeypatch: pytest.MonkeyPatch, uri: str | None) -> None:
    monkeypatch.setattr(
        mlflow_reader,
        "load_mlflow_config",
        lambda: MLflowConfig(enabled=True, tracking_uri=uri),
    )


def _artifacts(tmp_path: Path, run_id: str) -> str:
    base = tmp_path / "artifacts" / run_id
    (base / "conversation_data").mkdir(parents=True)
    return base.as_uri()


def _build_db(
    db: Path, runs: list[tuple[str, str, str, int, int | None, str, str]]
) -> None:
    """Runs as (run_id, artifact_uri, stage, start, end, job, build_number)."""
    conn = sqlite3.connect(db)
    try:
        _create_tables(conn)
        for run_id, uri, stage, start, end, job, number in runs:
            conn.execute(
                "INSERT INTO runs VALUES (?, ?, ?, ?, ?)",
                (run_id, uri, stage, start, end),
            )
            conn.executemany(
                "INSERT INTO tags VALUES (?, ?, ?)",
                [
                    (run_id, "ci.job_name", job),
                    (run_id, "ci.build_number", number),
                    (run_id, "workflow", "implement"),
                ],
            )
        conn.commit()
    finally:
        conn.close()


def test_find_build_runs_returns_build_runs_sorted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = tmp_path / "mlflow.db"
    uris = {r: _artifacts(tmp_path, r) for r in ("a", "b", "c", "d", "e")}
    _build_db(
        db,
        [
            ("b", uris["b"], "active", 2000, 3000, _JOB, "42"),
            ("a", uris["a"], "active", 1000, 1500, _JOB, "42"),
            ("c", uris["c"], "active", 1200, 1300, _JOB, "43"),
            ("d", uris["d"], "active", 1100, 1400, "Other/Job", "42"),
            ("e", uris["e"], "deleted", 1050, 1060, _JOB, "42"),
        ],
    )
    _use_uri(monkeypatch, f"sqlite:///{db}")

    result = mlflow_reader.find_build_runs(_JOB, 42)

    assert result.problem is None
    assert result.store == str(db)
    assert [r.run_id for r in result.runs] == ["a", "b"]
    first = result.runs[0]
    assert (first.start_ms, first.end_ms) == (1000, 1500)
    assert first.folder == tmp_path / "artifacts" / "a" / "conversation_data"


def test_find_build_runs_open_run_has_no_end(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = tmp_path / "mlflow.db"
    _build_db(db, [("a", _artifacts(tmp_path, "a"), "active", 1000, None, _JOB, "7")])
    _use_uri(monkeypatch, f"sqlite:///{db}")

    (run,) = mlflow_reader.find_build_runs(_JOB, 7).runs

    assert run.end_ms is None


def test_find_build_runs_db_path_with_hash(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "x#y"
    folder.mkdir()
    db = folder / "mlflow.db"
    _build_db(db, [("a", _artifacts(tmp_path, "a"), "active", 1000, 2000, _JOB, "7")])
    _use_uri(monkeypatch, f"sqlite:///{db}")

    result = mlflow_reader.find_build_runs(_JOB, 7)

    assert result.problem is None
    assert [r.run_id for r in result.runs] == ["a"]


def test_find_build_runs_not_configured(monkeypatch: pytest.MonkeyPatch) -> None:
    _use_uri(monkeypatch, None)

    result = mlflow_reader.find_build_runs(_JOB, 1)

    assert result.problem is not None
    assert result.problem.kind == "not_configured"
    assert result.store is None
    assert result.runs == ()


def test_find_build_runs_invalid_config(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken() -> MLflowConfig:
        raise ValueError("Invalid SQLite URI format: sqlite://x")

    monkeypatch.setattr(mlflow_reader, "load_mlflow_config", broken)

    result = mlflow_reader.find_build_runs(_JOB, 1)

    assert result.problem is not None
    assert result.problem.kind == "not_configured"
    assert "Invalid SQLite URI format: sqlite://x" in result.problem.message


def test_find_build_runs_not_sqlite(monkeypatch: pytest.MonkeyPatch) -> None:
    _use_uri(monkeypatch, "http://localhost:5000")

    result = mlflow_reader.find_build_runs(_JOB, 1)

    assert result.problem is not None
    assert result.problem.kind == "not_sqlite"
    assert result.store == "http://localhost:5000"
    assert "http://localhost:5000" in result.problem.message


def test_find_build_runs_db_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = tmp_path / "gone.db"
    _use_uri(monkeypatch, f"sqlite:///{db}")

    result = mlflow_reader.find_build_runs(_JOB, 1)

    assert result.problem is not None
    assert result.problem.kind == "db_missing"
    assert str(db) in result.problem.message


def test_find_build_runs_db_locked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = tmp_path / "mlflow.db"
    _build_db(db, [])
    _use_uri(monkeypatch, f"sqlite:///{db}")

    def locked(_db: Path, timeout: float = 0.0) -> sqlite3.Connection:
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(mlflow_reader, "connect_ro", locked)

    result = mlflow_reader.find_build_runs(_JOB, 1)

    assert result.problem is not None
    assert result.problem.kind == "db_locked"
    assert str(db) in result.problem.message


def test_find_build_runs_not_an_mlflow_db(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = tmp_path / "other.db"
    conn = sqlite3.connect(db)
    conn.execute("CREATE TABLE unrelated (v TEXT)")
    conn.commit()
    conn.close()
    _use_uri(monkeypatch, f"sqlite:///{db}")

    result = mlflow_reader.find_build_runs(_JOB, 1)

    assert result.problem is not None
    assert result.problem.kind == "db_error"
    assert str(db) in result.problem.message


def test_find_build_runs_no_runs_names_db(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = tmp_path / "mlflow.db"
    _build_db(db, [("a", _artifacts(tmp_path, "a"), "active", 1000, 2000, _JOB, "8")])
    _use_uri(monkeypatch, f"sqlite:///{db}")

    result = mlflow_reader.find_build_runs(_JOB, 9)

    assert result.problem is not None
    assert result.problem.kind == "no_runs"
    assert result.problem.message == f"no MLflow runs for this build in {db}"
    assert result.store == str(db)


def test_find_build_runs_artifacts_unreadable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = tmp_path / "mlflow.db"
    gone = (tmp_path / "artifacts" / "gone").as_uri()
    _build_db(
        db,
        [
            ("a", _artifacts(tmp_path, "a"), "active", 1000, 2000, _JOB, "5"),
            ("b", gone, "active", 3000, 4000, _JOB, "5"),
        ],
    )
    _use_uri(monkeypatch, f"sqlite:///{db}")

    result = mlflow_reader.find_build_runs(_JOB, 5)

    assert result.problem is not None
    assert result.problem.kind == "artifacts_unreadable"
    assert gone in result.problem.message
    assert result.runs == ()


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
