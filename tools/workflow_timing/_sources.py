"""Read-only access to the other log sources: Jenkins artifacts and MLflow.

- Jenkins: the public ``JenkinsClient`` artifact API
  (``get_build_artifacts`` lists a build's artifacts, ``download_artifact``
  fetches one). Executor builds archive ``repo/logs/**``: the Claude
  stream NDJSON files (``logs/claude-sessions/``), the MCP server logs and
  the detailed ``logs/mcp_coder_*.jsonl`` logs.
- MLflow: the SQLite DB and the local artifact folders named in mcp-coder's
  MLflow config. Read per step: the step params (workflow, step name, branch,
  archived stream-file URL, start/end time and status) and the Claude session
  id; per run: the tag values and whether a ``duration_ms`` metric exists.
  Not the conversation content.
- Phase lines: the ``log_phase`` start/end lines
  (``phase=<name> event=start|end ...``) paired into phase spans, from the
  Jenkins console (naive local ``asctime``) or from the archived
  ``logs/mcp_coder_*.jsonl`` logs that executor builds write at INFO (JSON
  records of the phase logger with an aware UTC ``timestamp``).
"""

import json
import re
import sqlite3
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

from mcp_coder.jenkins_operations import JenkinsClient
from mcp_coder.utils.mlflow_config_loader import load_mlflow_config

_STEP_FILE = re.compile(r"^step_(\d+)_prompt\.txt$")


def artifact_text(client: JenkinsClient, job: str, number: int, path: str) -> str:
    """Download one archived artifact as text (UTF-8, undecodable bytes replaced)."""
    return client.download_artifact(job, number, path).decode("utf-8", errors="replace")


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
                "timestamp",
            }
            detail = {k: v for k, v in rec.items() if k not in skip}
            spans.append((open_checks.pop(check), ts, check, json.dumps(detail)[:160]))
    for check, start in open_checks.items():
        spans.append((start, start, check, "no completion line (killed or timed out?)"))
    return sorted(spans)


PHASE_LOGGER = "mcp_coder.workflow_utils.phase_log"

# Console: optional Timestamper prefix, the asctime, anything, then the text
# from ``phase=`` to the end of the line.
_PHASE_LINE = re.compile(
    r"^(?:\[[^\]]*\] )?(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2},\d{3}) "
    r".*?\b(phase=.*)$"
)
# The phase fields, for console lines and JSON records alike.
_PHASE_FIELDS = re.compile(r"^phase=(\S+) event=(start|end)(.*)$")


def _phase_event(line: str) -> tuple[float, str] | None:
    """Epoch seconds and the ``phase=...`` text of a console phase line or JSON phase record.

    A JSON record counts only when it comes from the phase logger and has an
    aware ``timestamp``; a console line's ``asctime`` is naive local time.
    """
    if line.startswith("{"):
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            return None
        if not isinstance(rec, dict) or rec.get("name") != PHASE_LOGGER:
            return None
        message = str(rec.get("message", ""))
        ts = rec.get("timestamp")
        if not message.startswith("phase=") or not isinstance(ts, str):
            return None
        try:
            moment = datetime.fromisoformat(ts)
        except ValueError:
            return None
        if moment.tzinfo is None:
            return None
        return moment.timestamp(), message
    m = _PHASE_LINE.match(line)
    if not m:
        return None
    moment = datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S,%f")
    return moment.timestamp(), m.group(2)


@dataclass(frozen=True)
class PhaseSpan:
    """One phase from a log: epoch seconds, status ok|error|exit|unfinished."""

    name: str
    start: float
    end: float
    status: str
    workflow: str
    step: str | None


def phase_spans(text: str) -> list[PhaseSpan]:
    """Pair the log_phase start/end lines of one log into spans.

    ``text`` is a Jenkins console or one archived ``mcp_coder_*.jsonl`` log;
    other lines are ignored.

    An end line pairs with the latest open start of the same name; an end
    without a start starts ``duration_s`` before it; a start without an end
    is ``unfinished`` and ends at the last phase line.

    Returns:
        The spans sorted by start, longer first on ties.
    """
    open_starts: dict[str, list[tuple[float, dict[str, str]]]] = defaultdict(list)
    spans: list[PhaseSpan] = []
    last: float | None = None
    for line in text.splitlines():
        ev = _phase_event(line)
        if ev is None:
            continue
        m = _PHASE_FIELDS.match(ev[1])
        if not m:
            continue
        ts = ev[0]
        last = ts
        name, event = m.group(1), m.group(2)
        fields = dict(kv.split("=", 1) for kv in m.group(3).split() if "=" in kv)
        if event == "start":
            open_starts[name].append((ts, fields))
            continue
        stack = open_starts[name]
        start = stack.pop()[0] if stack else ts - float(fields["duration_s"])
        spans.append(
            PhaseSpan(
                name,
                start,
                ts,
                fields["status"],
                fields["workflow"],
                fields.get("step"),
            )
        )
    for name, stack in open_starts.items():
        for start, fields in stack:
            spans.append(
                PhaseSpan(
                    name,
                    start,
                    last if last is not None else start,
                    "unfinished",
                    fields["workflow"],
                    fields.get("step"),
                )
            )
    return sorted(spans, key=lambda p: (p.start, -p.end))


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


def _load_json(path: Path) -> dict[str, Any]:
    """A JSON object file, or ``{}`` when missing, unreadable or not an object."""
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
        folder = _artifact_dir(uri)
        if folder is None:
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
