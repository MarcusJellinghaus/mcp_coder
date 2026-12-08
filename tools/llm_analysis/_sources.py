"""Read-only access to the other log sources: Jenkins artifacts and MLflow.

- Jenkins: ``JenkinsClient`` has no artifact API, so this goes through its
  python-jenkins handle (``client._client``) for the build's artifact list and
  the artifact text. Executor builds archive ``repo/logs/**``: the Claude
  stream NDJSON files (``logs/claude-sessions/``) and the MCP server logs.
- MLflow: the SQLite DB and the local artifact folders named in mcp-coder's
  MLflow config. Only Claude session ids, step names and metric/tag keys are
  read, not conversation content.
"""

import json
import re
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

from mcp_coder.jenkins_operations import JenkinsClient
from mcp_coder.utils.mlflow_config_loader import load_mlflow_config

_STEP_FILE = re.compile(r"^step_(\d+)_conversation\.json$")


def jenkins_handle(client: JenkinsClient) -> Any:
    """The python-jenkins handle (``JenkinsClient`` exposes no artifact API)."""
    return client._client  # pylint: disable=protected-access


def build_artifacts(
    client: JenkinsClient, job: str, number: int
) -> tuple[str, list[str]]:
    """Return a build's URL and the relative paths of its archived artifacts."""
    info = jenkins_handle(client).get_build_info(job, number)
    return str(info["url"]), [str(a["relativePath"]) for a in info.get("artifacts", [])]


def artifact_text(client: JenkinsClient, build_url: str, path: str) -> str:
    """Download one archived artifact as text."""
    session = jenkins_handle(client)._session  # pylint: disable=protected-access
    response = session.get(f"{build_url}artifact/{path}", timeout=60)
    response.raise_for_status()
    return str(response.text)


# MCP server log lines are JSON; checks log "Starting <x> check" and
# "<X> check completed" / "Pytest execution completed".
_START = re.compile(r"^Starting (\w+) check", re.IGNORECASE)
_END = re.compile(r"^(\w+) (?:check|execution) completed", re.IGNORECASE)


def server_check_spans(log_text: str) -> list[tuple[float, float, str, str]]:
    """Pair start/completed lines of an MCP server log into check spans.

    Returns:
        ``(start, end, check, detail)`` in epoch seconds; ``detail`` holds the
        completion fields (e.g. passed/failed counts) as compact JSON.
    """
    open_checks: dict[str, float] = {}
    spans: list[tuple[float, float, str, str]] = []
    for line in log_text.splitlines():
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(rec, dict):
            continue
        message = str(rec.get("message", ""))
        try:
            ts = datetime.strptime(
                str(rec.get("asctime")), "%Y-%m-%d %H:%M:%S,%f"
            ).timestamp()
        except ValueError:
            continue
        if m := _START.match(message):
            open_checks[m.group(1).lower()] = ts
        elif (m := _END.match(message)) and m.group(1).lower() in open_checks:
            check = m.group(1).lower()
            skip = {
                "asctime",
                "levelname",
                "name",
                "message",
                "module",
                "funcName",
                "lineno",
            }
            detail = {k: v for k, v in rec.items() if k not in skip}
            spans.append((open_checks.pop(check), ts, check, json.dumps(detail)[:160]))
    for check, start in open_checks.items():
        spans.append((start, start, check, "no completion line (killed or timed out?)"))
    return sorted(spans)


def mlflow_db() -> Path | None:
    """Path of the MLflow SQLite DB from mcp-coder's config, or None."""
    uri = load_mlflow_config().tracking_uri or ""
    if not uri.startswith("sqlite:///"):
        return None
    return Path(uri[len("sqlite:///") :]).expanduser()


def _artifact_dir(uri: str) -> Path | None:
    parsed = urlparse(uri)
    if parsed.scheme != "file":
        return None
    path = unquote(parsed.path)
    if re.match(r"^/[A-Za-z]:", path):
        path = path[1:]
    folder = Path(path) / "conversation_data"
    return folder if folder.is_dir() else None


def mlflow_steps(since: float) -> list[dict[str, Any]]:
    """One row per MLflow conversation step started after ``since``.

    Returns:
        Rows with ``run_id``, ``step``, ``session_id``, ``step_name``,
        ``branch_name``, the run's tag keys and whether a ``duration_ms``
        metric was logged.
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
        tags: dict[str, set[str]] = {}
        for run_id, key in conn.execute("SELECT run_uuid, key FROM tags"):
            tags.setdefault(run_id, set()).add(key)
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
        folder = _artifact_dir(uri)
        if folder is None:
            continue
        for path in folder.iterdir():
            match = _STEP_FILE.match(path.name)
            if not match:
                continue
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            meta = data.get("metadata") or {}
            response = data.get("response_data") or {}
            rows.append(
                {
                    "run_id": run_id,
                    "step": int(match.group(1)),
                    "session_id": response.get("session_id"),
                    "step_name": meta.get("step_name"),
                    "branch_name": meta.get("branch_name"),
                    "tags": sorted(tags.get(run_id, set())),
                    "has_duration_metric": run_id in duration_runs,
                }
            )
    return rows
