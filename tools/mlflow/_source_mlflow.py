"""Headless source: permission-denial events from MLflow artifacts.

mcp-coder runs Claude Code headless with a restricted MCP tool set and no human,
so every call to a non-allow-listed tool is auto-denied and recorded as a
``permission_denials`` entry in the run's result message. This reader harvests
one event per denial. Native ``Bash`` is never exposed to these runs.

Steps are read through ``_mlflow_reader``. Denials come from
``raw_response["permission_denials"]`` whenever that key is present (also when
it is empty), else from the ``result`` message, which only the ``messages``
source (runs logged before #1014) and the ``stream_file`` NDJSON carry. They
are never taken from ``tool_trace``: a step found only there yields events only
when ``raw_response`` has the key. The init message (available tools, MCP
servers) falls back to ``raw_response["system"]`` when the step's messages have
none, so such steps still classify as allow-list gaps, not missing servers.
The source summary printed after the scan shows which source each step used.
"""

import argparse
import json
import sqlite3
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

from _mlflow_reader import (  # type: ignore[import-not-found]
    Skipped,
    get_mlflow_db_path,
    read_run_steps,
    source_summary,
)
from _mlflow_trace import init_message  # type: ignore[import-not-found]
from _permission_common import (  # type: ignore[import-not-found]
    analyze_followup,
    bash_verb,
    mcp_server,
    result_text,
    tool_category,
)


def get_runs(conn: sqlite3.Connection, limit: int | None) -> list[dict[str, Any]]:
    """Get active runs (newest first), with DB params attached."""
    cursor = conn.cursor()
    query = """
        SELECT r.run_uuid, r.name, r.start_time, r.status, r.artifact_uri, e.name
        FROM runs r
        JOIN experiments e ON r.experiment_id = e.experiment_id
        WHERE r.lifecycle_stage = 'active'
        ORDER BY r.start_time DESC
    """
    if limit:
        query += f" LIMIT {int(limit)}"
    cursor.execute(query)
    runs = []
    for row in cursor.fetchall():
        run_id = row[0]
        pcur = conn.cursor()
        pcur.execute("SELECT key, value FROM params WHERE run_uuid = ?", (run_id,))
        params = {r[0]: r[1] for r in pcur.fetchall()}
        runs.append(
            {
                "run_id": run_id,
                "name": row[1],
                "start_time": row[2],
                "status": row[3],
                "artifact_uri": row[4],
                "experiment": row[5],
                "db_params": params,
            }
        )
    return runs


def index_step(msgs: list[dict[str, Any]]) -> dict[str, Any]:
    """Pull init/result metadata and build ordered tool-call + result maps."""
    init: dict[str, Any] = {}
    result: dict[str, Any] = {}
    calls: list[tuple[str, str, dict[str, Any]]] = []  # (id, name, input) in order
    results: dict[str, dict[str, Any]] = {}  # id -> {is_error, text}

    for m in msgs:
        mtype = m.get("type")
        if mtype == "system" and m.get("subtype") == "init":
            init = m
        elif mtype == "result":
            result = m
        elif mtype == "assistant":
            content = m.get("message", {}).get("content", [])
            if isinstance(content, list):
                for b in content:
                    if isinstance(b, dict) and b.get("type") == "tool_use":
                        calls.append(
                            (b.get("id", ""), b.get("name", ""), b.get("input", {}))
                        )
        elif mtype == "user":
            content = m.get("message", {}).get("content", [])
            if isinstance(content, list):
                for b in content:
                    if isinstance(b, dict) and b.get("type") == "tool_result":
                        results[b.get("tool_use_id", "")] = {
                            "is_error": bool(b.get("is_error")),
                            "text": result_text(b.get("content")),
                        }
    return {"init": init, "result": result, "calls": calls, "results": results}


def _first_line(text: str | None) -> str:
    """Return the first non-blank line of ``text``, stripped, at most 120 chars."""
    for line in (text or "").splitlines():
        if line.strip():
            return line.strip()[:120]
    return ""


def extract_run_events(
    run: dict[str, Any], records: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Extract all permission-denial events from one headless run's steps.

    Args:
        run: The run row from ``get_runs``.
        records: The run's step records from ``read_run_steps``.

    Returns:
        One event per ``permission_denials`` entry, in step order.
    """
    start_ms = run["start_time"]
    start_dt = datetime.fromtimestamp(start_ms / 1000) if start_ms else None
    date_str = start_dt.strftime("%Y-%m-%d") if start_dt else ""
    time_str = start_dt.strftime("%H:%M:%S") if start_dt else ""
    hour = start_dt.hour if start_dt else None
    start_iso = start_dt.isoformat() if start_dt else ""

    events: list[dict[str, Any]] = []
    for rec in records:
        step = rec["step"]
        raw = rec["raw_response"]

        idx = index_step(rec["messages"])
        init = idx["init"] or init_message(raw.get("system")) or {}
        result = idx["result"]
        if "permission_denials" in raw:
            denials = raw["permission_denials"]
        else:
            denials = result.get("permission_denials")
        if not denials or not isinstance(denials, list):
            continue

        params = rec["params"]
        db_params = run["db_params"]
        tools_available = set(init.get("tools", []))
        # A step without a result message (tool_trace only) takes its stats
        # from raw_response, where the assembler copied them from ``done``
        stats = result or {
            "duration_ms": raw.get("duration_ms"),
            "total_cost_usd": raw.get("cost_usd"),
            "usage": raw.get("usage"),
        }
        usage = stats.get("usage")
        if not isinstance(usage, dict):
            usage = {}
        workflow_prompt = _first_line(rec["prompt"])

        denial_counts: dict[str, int] = {}
        for d in denials:
            key = (
                d.get("tool_name", "")
                + "|"
                + json.dumps(d.get("tool_input", {}), sort_keys=True)
            )
            denial_counts[key] = denial_counts.get(key, 0) + 1

        common = {
            "source": "headless",
            "run_id": run["run_id"],
            "session_id": init.get("session_id"),
            "date": date_str,
            "time": time_str,
            "hour": hour,
            "start_time": start_iso,
            "run_status": run["status"],
            "run_name": run["name"],
            "workflow_prompt": workflow_prompt,
            "step": step,
            "step_name": params.get("step_name"),
            "branch_name": params.get("branch_name"),
            "model": init.get("model") or params.get("model") or db_params.get("model"),
            "provider": params.get("provider") or db_params.get("provider"),
            "claude_code_version": init.get("claude_code_version"),
            "permission_mode": init.get("permissionMode"),
            "working_directory": params.get("working_directory")
            or db_params.get("working_directory")
            or init.get("cwd"),
            "num_tools_available": len(tools_available),
            "mcp_servers": ",".join(
                s.get("name", "") for s in (init.get("mcp_servers") or [])
            ),
            "step_num_turns": result.get("num_turns"),
            "step_total_cost_usd": stats.get("total_cost_usd"),
            "step_duration_ms": stats.get("duration_ms"),
            "step_stop_reason": result.get("stop_reason"),
            "step_is_error": result.get("is_error"),
            "api_error_status": result.get("api_error_status"),
            "step_input_tokens": usage.get("input_tokens"),
            "step_output_tokens": usage.get("output_tokens"),
        }

        for d in denials:
            tool_name = d.get("tool_name", "")
            tool_input = d.get("tool_input", {})
            tool_use_id = d.get("tool_use_id", "")
            res = idx["results"].get(tool_use_id, {})
            followup = analyze_followup(
                tool_use_id, tool_name, tool_input, idx["calls"], idx["results"]
            )
            event = dict(common)
            event.update(
                {
                    "tool_name": tool_name,
                    "mcp_server": mcp_server(tool_name),
                    "tool_category": tool_category(tool_name),
                    "bash_verb": bash_verb(tool_name, tool_input),
                    "tool_input": tool_input,
                    "tool_use_id": tool_use_id,
                    "outcome": "denied",
                    "was_available": tool_name in tools_available,
                    "was_allowlisted": None,
                    "retry_count": denial_counts.get(
                        tool_name + "|" + json.dumps(tool_input, sort_keys=True), 1
                    ),
                    "result_is_error": res.get("is_error"),
                    "user_reply": res.get("text", ""),
                    "followup_action": followup["followup_action"],
                    "next_tool": followup["next_tool"],
                    "eventually_succeeded": followup["eventually_succeeded"],
                }
            )
            events.append(event)
    return events


def collect_headless(args: argparse.Namespace) -> list[dict[str, Any]]:
    """Scan the MLflow DB + artifacts and return denial events.

    Prints a source summary over all scanned steps and runs afterwards.

    Args:
        args: Parsed CLI args (``db_path``, ``limit``).

    Returns:
        All denial events.
    """
    db_path: Path = Path(args.db_path) if args.db_path else get_mlflow_db_path()
    if not db_path.exists():
        print(f"Error: MLflow database not found at {db_path}")
        return []
    print(f"Database: {db_path}")
    conn = sqlite3.connect(db_path)
    events: list[dict[str, Any]] = []
    all_records: list[dict[str, Any]] = []
    run_problems: list[str] = []
    try:
        runs = get_runs(conn, args.limit)
        print(f"Scanning {len(runs)} runs...")
        with Skipped() as skipped:
            for i, run in enumerate(runs, 1):
                records, problem = read_run_steps(run["artifact_uri"], skipped)
                if problem:
                    run_problems.append(problem)
                else:
                    all_records.extend(records)
                    events.extend(extract_run_events(run, records))
                if i % 200 == 0:
                    print(f"  ...{i}/{len(runs)} runs, {len(events)} events so far")
    finally:
        conn.close()
    print("\n".join(source_summary(all_records, run_problems)))
    return events


def print_summary_headless(events: list[dict[str, Any]]) -> None:
    """Aggregate stats over headless denial events."""
    if not events:
        print("\nNo permission events found.")
        return
    by_tool = Counter(e["tool_name"] for e in events)
    by_branch = Counter(e.get("branch_name") or "(unknown)" for e in events)
    by_date = Counter(e["date"] for e in events)
    by_followup = Counter(e["followup_action"] for e in events)
    runs = {e["run_id"] for e in events}
    recovered = sum(1 for e in events if e["eventually_succeeded"])
    wasted_loops = sum(1 for e in events if (e.get("retry_count") or 1) >= 3)
    max_retry = max((e.get("retry_count") or 1) for e in events)

    print("\n" + "=" * 60)
    print(f"HEADLESS: {len(events)} denial events across {len(runs)} runs")
    print("=" * 60)
    print(f"eventually_succeeded (same call later worked): {recovered}")
    print(f"events in a wasted denial loop (retry_count>=3): {wasted_loops}")
    print(f"max retry_count for a single (tool+input): {max_retry}")
    print("\nTop tools denied:")
    for t, c in by_tool.most_common(12):
        print(f"  {c:6d}  {t}")
    print("\nFollow-up action after denial:")
    for a, c in by_followup.most_common():
        print(f"  {c:6d}  {a}")
    print("\nEvents per branch (top 10):")
    for b, c in by_branch.most_common(10):
        print(f"  {c:6d}  {b}")
    print(f"\nDistinct days with events: {len(by_date)}")
