"""Tests for the MLflow step reader and the logging-coverage field counts."""

import importlib
import json
import sqlite3
import time
from pathlib import Path
from typing import Any

import pytest

# The tool modules live in tools/workflow_timing (put on sys.path by conftest.py);
# import them by name at runtime, as the scripts do.
_sources = importlib.import_module("_sources")
_coverage = importlib.import_module("logging_coverage")

mlflow_steps = _sources.mlflow_steps
step_field_counts = _coverage.step_field_counts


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
    monkeypatch.setattr(_sources, "mlflow_db", lambda: db)
    return folder


def _write_step(folder: Path, n: int, params: dict[str, Any]) -> None:
    (folder / f"step_{n}_prompt.txt").write_text("prompt", encoding="utf-8")
    (folder / f"step_{n}_all_params.json").write_text(
        json.dumps(params), encoding="utf-8"
    )


def test_mlflow_steps_lists_failed_step(mlflow_run: Path) -> None:
    _write_step(mlflow_run, 1, {"workflow": "implement", "step_name": "implement_task"})

    rows = mlflow_steps(time.time() - 3600)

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

    (row,) = mlflow_steps(time.time() - 3600)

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

    (row,) = mlflow_steps(time.time() - 3600)

    assert row["session_id"] == "sess-1"
    assert row["stream_file_url"] == url
    assert row["branch_name"] == "1-x"


def test_mlflow_steps_reads_tag_values(mlflow_run: Path) -> None:
    _write_step(mlflow_run, 1, {})

    (row,) = mlflow_steps(time.time() - 3600)

    assert row["tags"]["workflow"] == "implement"
    assert row["tags"]["ci.build_url"] == "https://jenkins/job/1/"
    assert row["workflow"] is None


def test_mlflow_steps_unreadable_params_give_empty_fields(mlflow_run: Path) -> None:
    (mlflow_run / "step_3_prompt.txt").write_text("prompt", encoding="utf-8")
    (mlflow_run / "step_3_all_params.json").write_text("{broken", encoding="utf-8")

    (row,) = mlflow_steps(time.time() - 3600)

    assert row["step"] == 3
    assert row["workflow"] is None
    assert row["step_name"] is None


def _step(workflow: str | None, **fields: Any) -> dict[str, Any]:
    row: dict[str, Any] = {
        "run_id": "r",
        "step": 1,
        "session_id": None,
        "workflow": workflow,
        "step_name": None,
        "branch_name": None,
        "stream_file_url": None,
        "started_at": None,
        "ended_at": None,
        "status": None,
        "tags": {},
        "has_duration_metric": False,
    }
    row.update(fields)
    return row


def test_step_field_counts_only_jenkins_workflows() -> None:
    steps = [
        _step(
            "implement",
            step_name="implement_task",
            session_id="s",
            stream_file_url="u",
            started_at="2026-12-13T10:00:00+00:00",
            has_duration_metric=True,
            tags={"workflow": "implement", "ci.build_url": "https://j/1/"},
        ),
        _step("prompt", step_name="x", tags={"ci.build_url": "https://j/2/"}),
        _step(None, step_name="y"),
    ]

    per_wf, fields, n = step_field_counts(steps)

    assert per_wf == {"implement": 1, "prompt": 1, "unknown": 1}
    assert n == 1
    assert fields["step_name set"] == 1
    assert fields["session_id set"] == 1
    assert fields["stream_file_url set"] == 1
    assert fields["duration_ms metric"] == 1
    assert fields["step times set"] == 1
    assert fields["branch_name set"] == 0
    assert fields["tag workflow"] == 1
    assert fields["tag ci.build_url"] == 1
    assert fields["tag repo"] == 0


def test_step_field_counts_empty_tag_not_counted() -> None:
    steps = [_step("fix-ci", tags={"ci.build_url": ""})]

    _per_wf, fields, n = step_field_counts(steps)

    assert n == 1
    assert fields["tag ci.build_url"] == 0
