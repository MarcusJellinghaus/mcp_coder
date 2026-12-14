"""Builders for MLflow test data: a minimal SQLite DB, step artifacts, NDJSON.

Tests build everything under ``tmp_path``; no real MLflow is involved.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

EXPERIMENT_ID = "0"
EXPERIMENT_NAME = "Default"


def make_db(tmp_path: Path) -> Path:
    """Create an MLflow-like SQLite DB with one experiment row.

    Args:
        tmp_path: Directory to create ``mlflow.db`` in.

    Returns:
        The DB path.
    """
    db = tmp_path / "mlflow.db"
    conn = sqlite3.connect(db)
    try:
        conn.executescript(
            """
            CREATE TABLE experiments (
                experiment_id TEXT, name TEXT, artifact_location TEXT,
                lifecycle_stage TEXT
            );
            CREATE TABLE runs (
                run_uuid TEXT, experiment_id TEXT, name TEXT, status TEXT,
                start_time INTEGER, end_time INTEGER, artifact_uri TEXT,
                lifecycle_stage TEXT
            );
            CREATE TABLE params (key TEXT, value TEXT, run_uuid TEXT);
            CREATE TABLE metrics (key TEXT, value REAL, run_uuid TEXT);
            CREATE TABLE tags (key TEXT, value TEXT, run_uuid TEXT);
            """
        )
        conn.execute(
            "INSERT INTO experiments VALUES (?, ?, ?, ?)",
            (EXPERIMENT_ID, EXPERIMENT_NAME, str(tmp_path), "active"),
        )
        conn.commit()
    finally:
        conn.close()
    return db


def add_run(
    db: Path,
    run_id: str,
    artifact_uri: str,
    *,
    lifecycle_stage: str = "active",
    start_time: int = 1,
    name: str = "run",
    status: str = "FINISHED",
    params: dict[str, str] | None = None,
    tags: dict[str, str] | None = None,
) -> None:
    """Insert one run, with optional params and tags.

    Args:
        db: The DB from ``make_db``.
        run_id: The run UUID.
        artifact_uri: The run's artifact URI.
        lifecycle_stage: ``"active"`` or ``"deleted"``.
        start_time: Start time in ms; end time is ``start_time + 1000``.
        name: The run name.
        status: The run status.
        params: DB params for the run.
        tags: DB tags for the run.
    """
    conn = sqlite3.connect(db)
    try:
        conn.execute(
            "INSERT INTO runs VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                run_id,
                EXPERIMENT_ID,
                name,
                status,
                start_time,
                start_time + 1000,
                artifact_uri,
                lifecycle_stage,
            ),
        )
        for key, value in (params or {}).items():
            conn.execute("INSERT INTO params VALUES (?, ?, ?)", (key, value, run_id))
        for key, value in (tags or {}).items():
            conn.execute("INSERT INTO tags VALUES (?, ?, ?)", (key, value, run_id))
        conn.commit()
    finally:
        conn.close()


def write_step(
    conv_dir: Path,
    step: int,
    raw_response: dict[str, Any] | None,
    prompt: str | None = "prompt",
    text: str = "answer",
    params: dict[str, Any] | None = None,
) -> None:
    """Write one step's artifacts into ``conversation_data``.

    Args:
        conv_dir: The ``conversation_data`` directory (created if needed).
        step: The step number.
        raw_response: The logged ``raw_response``; None writes no
            conversation file.
        prompt: The prompt text; None writes no prompt file.
        text: The response text.
        params: The step's ``all_params`` content; None writes no params
            file.
    """
    conv_dir.mkdir(parents=True, exist_ok=True)
    if prompt is not None:
        (conv_dir / f"step_{step}_prompt.txt").write_text(prompt, encoding="utf-8")
    if params is not None:
        (conv_dir / f"step_{step}_all_params.json").write_text(
            json.dumps(params), encoding="utf-8"
        )
    if raw_response is not None:
        data = {
            "prompt": prompt,
            "response_data": {"text": text, "raw_response": raw_response},
        }
        (conv_dir / f"step_{step}_conversation.json").write_text(
            json.dumps(data), encoding="utf-8"
        )


def write_ndjson(path: Path, lines: list[Any], tail: bytes = b"") -> Path:
    """Write ``lines`` as NDJSON, then the raw ``tail`` bytes.

    Args:
        path: The file to write (parents are created).
        lines: Values to dump one per line; ``str`` values are written as-is.
        tail: Raw bytes appended after the last line.

    Returns:
        The path.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    body = "".join(
        (line if isinstance(line, str) else json.dumps(line)) + "\n" for line in lines
    )
    path.write_bytes(body.encode("utf-8") + tail)
    return path


def claude_messages() -> list[dict[str, Any]]:
    """Return a Claude-shaped message list with one denied tool call.

    Returns:
        Init, an assistant ``tool_use``, the user ``tool_result`` (with
        ``tool_use_result``) and a result carrying ``permission_denials``.
    """
    tool_input = {"command": "ls"}
    return [
        {
            "type": "system",
            "subtype": "init",
            "session_id": "sess-1",
            "model": "claude-test",
            "tools": ["Read", "Bash"],
        },
        {
            "type": "assistant",
            "message": {
                "content": [
                    {
                        "type": "tool_use",
                        "id": "tu-1",
                        "name": "Bash",
                        "input": tool_input,
                    }
                ]
            },
        },
        {
            "type": "user",
            "message": {
                "content": [
                    {
                        "type": "tool_result",
                        "tool_use_id": "tu-1",
                        "content": "permission denied",
                        "is_error": True,
                    }
                ]
            },
            "tool_use_result": "permission denied",
        },
        {
            "type": "result",
            "subtype": "success",
            "is_error": False,
            "result": "done",
            "permission_denials": [
                {"tool_name": "Bash", "tool_input": tool_input, "tool_use_id": "tu-1"}
            ],
        },
    ]
