"""Read-only raw-SQLite reader of mcp-coder's MLflow store.

Reads the SQLite DB and the local artifact folders named in mcp-coder's MLflow
config with ``sqlite3`` and plain file reads; never imports ``mlflow``.

- ``mlflow_steps`` lists the conversation steps of recent runs: the step params
  (workflow, step name, branch, archived stream-file URL, start/end time and
  status), the Claude session id, the run's tag values and whether a
  ``duration_ms`` metric exists. Not the conversation content.
- ``tool_timings`` gives each streamed tool call of a ``tool_trace`` its start
  time and, where a stamped result pairs with it, a duration. Results pair with
  calls through ``pop_open_call``. ``parse_ts`` accepts aware times only, so an
  aware time is never subtracted from a naive one.
"""

import json
import re
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

from ..utils import load_mlflow_config

_STEP_FILE = re.compile(r"^step_(\d+)_prompt\.txt$")
_DRIVE_PATH = re.compile(r"^/[A-Za-z]:")


def mlflow_db() -> Path | None:
    """Locate the MLflow SQLite DB named in mcp-coder's config.

    Returns:
        The DB path, or None when the tracking URI is not ``sqlite:///``.
    """
    uri = load_mlflow_config().tracking_uri or ""
    if not uri.startswith("sqlite:///"):
        return None
    return Path(uri[len("sqlite:///") :]).expanduser()


def artifact_dir(artifact_uri: str) -> tuple[Path | None, str | None]:
    """Resolve a run's artifact URI to a local directory.

    Args:
        artifact_uri: A ``file:`` URI or a scheme-less local path
            (``C:/...`` counts as scheme-less).

    Returns:
        ``(directory, None)``, or ``(None, problem)`` when the scheme is not
        local or the directory does not exist.
    """
    parsed = urlparse(artifact_uri)
    scheme = parsed.scheme
    if scheme == "file":
        path = unquote(parsed.path)
        if _DRIVE_PATH.match(path):
            path = path[1:]
    elif scheme == "" or (len(scheme) == 1 and scheme.isalpha()):
        path = artifact_uri
    else:
        return None, f"unsupported artifact URI ({scheme})"
    directory = Path(path)
    if directory.is_dir():
        return directory, None
    return None, "artifact directory missing"


def _load_json(path: Path) -> dict[str, Any]:
    """Read a JSON object file.

    Returns:
        The object, or ``{}`` when missing, unreadable or not an object.
    """
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def mlflow_steps(since: float) -> list[dict[str, Any]]:
    """One row per MLflow conversation step in runs started after ``since``.

    Steps are listed from ``step_N_prompt.txt``, written before the LLM call,
    so steps that failed or timed out are included (``session_id`` None).

    Returns:
        Rows with ``run_id``, ``step``, ``session_id``, ``workflow``,
        ``step_name``, ``branch_name``, ``stream_file_url``, ``started_at``,
        ``ended_at``, ``status`` (from ``step_N_all_params.json``; the times
        are aware UTC ISO 8601 strings, None on steps logged before these
        fields existed), ``tags`` (the run's tag values by key) and whether a
        ``duration_ms`` metric was logged.
    """
    db = mlflow_db()
    if db is None or not db.is_file():
        return []
    conn = sqlite3.connect(db)
    try:
        runs = conn.execute(
            "SELECT run_uuid, artifact_uri FROM runs "
            "WHERE lifecycle_stage='active' AND start_time >= ?",
            (int(since * 1000),),
        ).fetchall()
        tags: dict[str, dict[str, str]] = {}
        for run_id, key, value in conn.execute("SELECT run_uuid, key, value FROM tags"):
            tags.setdefault(run_id, {})[key] = value
        duration_runs = {
            r
            for (r,) in conn.execute(
                "SELECT DISTINCT run_uuid FROM metrics WHERE key='duration_ms'"
            )
        }
    finally:
        conn.close()

    rows: list[dict[str, Any]] = []
    for run_id, uri in runs:
        base, _ = artifact_dir(uri)
        folder = base / "conversation_data" if base is not None else None
        if folder is None or not folder.is_dir():
            continue
        for path in folder.iterdir():
            match = _STEP_FILE.match(path.name)
            if not match:
                continue
            n = int(match.group(1))
            params = _load_json(folder / f"step_{n}_all_params.json")
            conv = _load_json(folder / f"step_{n}_conversation.json")
            response = conv.get("response_data") or {}
            rows.append(
                {
                    "run_id": run_id,
                    "step": n,
                    "session_id": response.get("session_id"),
                    "workflow": params.get("workflow"),
                    "step_name": params.get("step_name"),
                    "branch_name": params.get("branch_name"),
                    "stream_file_url": params.get("stream_file_url"),
                    "started_at": params.get("started_at"),
                    "ended_at": params.get("ended_at"),
                    "status": params.get("status"),
                    "tags": tags.get(run_id, {}),
                    "has_duration_metric": run_id in duration_runs,
                }
            )
    return rows


def pop_open_call(
    open_calls: list[dict[str, Any]], event: dict[str, Any]
) -> dict[str, Any] | None:
    """Remove and return the open call that ``event`` (a result) belongs to.

    Order: matching ``tool_use_id`` if one matches; then, when the result has
    a ``tool_run_id``, the call with that id or None; otherwise the oldest
    open call with the same name. Empty ids count as absent. ``tool_call_id``
    is never used: langchain reuses it across unrelated events.

    Args:
        open_calls: Open calls, oldest first, each with ``use_id``,
            ``run_id`` and ``name``; the match is removed from the list.
        event: The ``tool_result`` event.

    Returns:
        The matching call, or None when no open call matches.
    """
    use_id = event.get("tool_use_id") or None
    if use_id is not None:
        for i, call in enumerate(open_calls):
            if call["use_id"] == use_id:
                return open_calls.pop(i)
    run_id = event.get("tool_run_id") or None
    if run_id is not None:
        for i, call in enumerate(open_calls):
            if call["run_id"] == run_id:
                return open_calls.pop(i)
        return None
    name = event.get("name")
    for i, call in enumerate(open_calls):
        if call["name"] == name:
            return open_calls.pop(i)
    return None


def parse_ts(value: Any) -> datetime | None:
    """Parse an aware ISO 8601 time.

    Args:
        value: The logged value.

    Returns:
        The datetime, or None when ``value`` is not a string, is not ISO
        8601 or has no time zone (naive).
    """
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return None if parsed.tzinfo is None else parsed


def tool_timings(trace: list[Any]) -> list[dict[str, Any]]:
    """List each streamed tool call with its start time and duration.

    Results pair with calls through ``pop_open_call``. A duration needs an
    aware ``ts`` on both the call and its paired result.

    Args:
        trace: The logged ``tool_trace`` entries; non-dicts are skipped.

    Returns:
        One ``{"name", "ts", "duration_s"}`` row per ``tool_use_start``, in
        trace order; ``duration_s`` is None when it cannot be computed.
    """
    open_calls: list[dict[str, Any]] = []
    rows: list[dict[str, Any]] = []
    for event in trace:
        if not isinstance(event, dict):
            continue
        kind = event.get("type")
        if kind == "tool_use_start":
            ts = event.get("ts")
            row: dict[str, Any] = {
                "name": event.get("name"),
                "ts": ts if isinstance(ts, str) else None,
                "duration_s": None,
            }
            rows.append(row)
            open_calls.append(
                {
                    "use_id": event.get("tool_use_id") or None,
                    "run_id": event.get("tool_run_id") or None,
                    "name": event.get("name"),
                    "row": row,
                }
            )
        elif kind == "tool_result":
            call = pop_open_call(open_calls, event)
            if call is None:
                continue
            start = parse_ts(call["row"]["ts"])
            end = parse_ts(event.get("ts"))
            if start is not None and end is not None:
                call["row"]["duration_s"] = (end - start).total_seconds()
    return rows
