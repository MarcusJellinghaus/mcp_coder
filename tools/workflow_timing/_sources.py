"""Read-only access to the other log sources: Jenkins artifacts and MLflow.

- Jenkins: the public ``JenkinsClient`` artifact API
  (``get_build_artifacts`` lists a build's artifacts, ``download_artifact``
  fetches one). Executor builds archive ``repo/logs/**``: the Claude
  stream NDJSON files (``logs/claude-sessions/``), the MCP server logs and
  the detailed ``logs/mcp_coder_*.jsonl`` logs.
- MLflow: read through ``mcp_coder.llm.mlflow_reader`` (``mlflow_steps``).
"""

import json
import re
import sys
from datetime import datetime
from pathlib import Path

from mcp_coder.jenkins_operations import JenkinsClient

sys.path.append(str(Path(__file__).resolve().parents[1]))
from _log_input import (  # type: ignore[import-not-found]  # noqa: E402
    Skipped,
    json_objects,
)


def artifact_text(client: JenkinsClient, job: str, number: int, path: str) -> str:
    """Download one archived artifact as text (UTF-8, undecodable bytes replaced)."""
    return client.download_artifact(job, number, path).decode("utf-8", errors="replace")


# MCP server log lines are JSON; checks log "Starting <x> check" and
# "<X> check completed" / "Pytest execution completed".
_START = re.compile(r"^Starting (\w+) check", re.IGNORECASE)
_END = re.compile(r"^(\w+) (?:check|execution) completed", re.IGNORECASE)


def server_check_spans(
    log_text: str, path: Path, skipped: Skipped
) -> list[tuple[float, float, str, str]]:
    """Pair start/completed lines of an MCP server log into check spans.

    Only lines starting with ``{`` are records; the rest of the log is plain
    text. A record that is broken or has no usable ``asctime`` is recorded in
    ``skipped`` under ``path``.

    Returns:
        ``(start, end, check, detail)`` in epoch seconds; ``detail`` holds the
        completion fields (e.g. passed/failed counts) as compact JSON.
    """
    open_checks: dict[str, float] = {}
    spans: list[tuple[float, float, str, str]] = []
    braced = "\n".join(line for line in log_text.split("\n") if line.startswith("{"))
    for rec in json_objects(braced, path, skipped):
        message = str(rec.get("message", ""))
        try:
            ts = datetime.strptime(
                str(rec.get("asctime")), "%Y-%m-%d %H:%M:%S,%f"
            ).timestamp()
        except ValueError:
            skipped.add("no usable asctime", path)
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
