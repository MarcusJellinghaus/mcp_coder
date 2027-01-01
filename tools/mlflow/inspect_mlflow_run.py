#!/usr/bin/env python3
"""Inspect a single MLflow run's conversation in detail: the single-run lookup.

Shows the run header (params, metrics, tags), then per step the prompt, the
message sources that were checked and the full tool call trace. Useful for
debugging why a step failed or understanding what Claude did during
implementation.

Usage:
    python tools/mlflow/inspect_mlflow_run.py <run_id>
    python tools/mlflow/inspect_mlflow_run.py <run_id> --step 2
    python tools/mlflow/inspect_mlflow_run.py <run_id> --show-content
    python tools/mlflow/inspect_mlflow_run.py <run_id> --filter save_file
"""

import argparse
import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, cast

from _mlflow_reader import (  # type: ignore[import-not-found]
    Skipped,
    find_run,
    format_sources,
    get_mlflow_db_path,
    read_run_steps,
)

from mcp_coder.llm.mlflow_reader import parse_ts, tool_timings


def format_timestamp(timestamp_ms: int) -> str:
    """Format timestamp from milliseconds.

    Args:
        timestamp_ms: Epoch time in milliseconds.

    Returns:
        Local time as ``YYYY-mm-dd HH:MM:SS``.
    """
    return datetime.fromtimestamp(timestamp_ms / 1000).strftime("%Y-%m-%d %H:%M:%S")


def get_run_tags(conn: sqlite3.Connection, run_id: str) -> dict[str, str]:
    """Get all tags of a run.

    Args:
        conn: An open MLflow DB connection.
        run_id: The full run id.

    Returns:
        Tag key to value.
    """
    cursor = conn.execute("SELECT key, value FROM tags WHERE run_uuid = ?", (run_id,))
    return {str(r[0]): str(r[1]) for r in cursor.fetchall()}


def get_run_info(
    conn: sqlite3.Connection, run_id: str
) -> tuple[dict[str, Any] | None, str | None]:
    """Get run metadata, params, metrics and tags.

    Args:
        conn: An open MLflow DB connection.
        run_id: A full run id or a prefix of one.

    Returns:
        ``(run, None)``, or ``(None, problem)`` when the prefix is ambiguous,
        matches only deleted runs or matches nothing.
    """
    found, problem = find_run(conn, run_id)
    if found is None:
        return None, cast(str | None, problem)
    run = dict(cast(dict[str, Any], found))
    uuid = str(run["run_id"])
    params = conn.execute("SELECT key, value FROM params WHERE run_uuid = ?", (uuid,))
    run["params"] = {str(r[0]): str(r[1]) for r in params.fetchall()}
    metrics = conn.execute("SELECT key, value FROM metrics WHERE run_uuid = ?", (uuid,))
    run["metrics"] = {str(r[0]): float(r[1]) for r in metrics.fetchall()}
    run["tags"] = get_run_tags(conn, uuid)
    return run, None


def safe_print(text: str) -> None:
    """Print with Unicode fallback."""
    try:
        print(text)
    except UnicodeEncodeError:
        print(text.encode("ascii", "replace").decode("ascii"))


def print_tool_trace(  # pylint: disable=too-many-positional-arguments  # noqa: C901  # complexity baseline, #1894
    messages: list[dict[str, Any]],
    response: str | None,
    filter_text: str | None = None,
    show_content: bool = False,
    content_limit: int = 500,
) -> None:
    """Print the tool call trace for a step.

    Args:
        messages: The step's Claude-style messages, whichever source they
            came from.
        response: The step's response text, printed when there are no
            messages.
        filter_text: Only show entries containing this text.
        show_content: Show full tool inputs and results.
        content_limit: Max chars for content display.
    """
    if not messages:
        if response:
            safe_print(f"  Response: {response[:content_limit]}")
        else:
            print("  (no message data available)")
        return

    msg_count = 0
    tool_count = 0
    error_count = 0

    for i, msg in enumerate(messages):
        mtype = msg.get("type", "")

        if mtype == "system":
            subtype = msg.get("subtype", "")
            if subtype == "init":
                tools = msg.get("tools", [])
                print(f"  [{i}] SYSTEM init | {len(tools)} tools available")
            continue

        if mtype == "user":
            # Check for tool results
            if "tool_use_result" in msg:
                tr = msg["tool_use_result"]
                if isinstance(tr, dict):
                    content_str = str(tr.get("content", ""))
                    structured = tr.get("structuredContent")
                else:
                    content_str = str(tr)
                    structured = None

                is_error = "error" in content_str.lower() or (
                    isinstance(structured, dict) and structured.get("is_error")
                )

                if is_error:
                    error_count += 1

                if filter_text and filter_text.lower() not in content_str.lower():
                    continue

                label = "ERROR" if is_error else "RESULT"
                preview = (
                    content_str[:content_limit] if show_content else content_str[:150]
                )
                safe_print(f"  [{i}] {label}: {preview}")
            else:
                # User message
                um = msg.get("message", {})
                if isinstance(um, dict):
                    c = um.get("content", "")
                    if isinstance(c, str) and c.strip():
                        preview = c[:200]
                        safe_print(f"  [{i}] USER: {preview}")
            continue

        if mtype == "assistant":
            content = msg.get("message", {}).get("content", [])
            if not isinstance(content, list):
                continue

            for block in content:
                if not isinstance(block, dict):
                    continue
                bt = block.get("type", "")

                if bt == "tool_use":
                    tool_count += 1
                    name = block.get("name", "?")
                    inp = block.get("input", {})

                    if filter_text and filter_text.lower() not in name.lower():
                        inp_str = json.dumps(inp)
                        if filter_text.lower() not in inp_str.lower():
                            continue

                    # Format input concisely
                    if "file_path" in inp:
                        summary = f"file={inp['file_path']}"
                    elif "command" in inp:
                        cmd = inp["command"]
                        summary = f"cmd={cmd[:120]}"
                    elif "pattern" in inp:
                        summary = f"pattern={inp['pattern']}"
                    elif "prompt" in inp:
                        summary = f"prompt={str(inp['prompt'])[:80]}"
                    else:
                        summary = json.dumps(inp)[:150]

                    safe_print(f"  [{i}] CALL: {name} | {summary}")

                    if show_content and inp:
                        for k, v in inp.items():
                            if k in ("file_path", "command", "pattern"):
                                continue
                            vstr = str(v)[:content_limit]
                            safe_print(f"         {k}: {vstr}")

                elif bt == "text":
                    t = block.get("text", "")
                    if t.strip():
                        if filter_text and filter_text.lower() not in t.lower():
                            continue
                        msg_count += 1
                        safe_print(f"  [{i}] TEXT: {t[:300]}")

                # Skip thinking blocks unless showing content
                elif bt == "thinking" and show_content:
                    t = block.get("thinking", "")[:200]
                    if filter_text and filter_text.lower() not in t.lower():
                        continue
                    safe_print(f"  [{i}] THINKING: {t}")

            continue

        if mtype == "result":
            is_err = msg.get("is_error", False)
            result_text = str(msg.get("result", ""))
            label = "FINAL_ERROR" if is_err else "FINAL"
            safe_print(f"  [{i}] {label}: {result_text[:content_limit]}")

    print(
        f"\n  Summary: {len(messages)} messages, {tool_count} tool calls, {error_count} errors"
    )


def _fmt_time(value: int | None) -> str:
    return format_timestamp(value) if value else "N/A"


def _print_header(run: dict[str, Any]) -> None:
    """Print run id, name, status, times, params, metrics and tags.

    Args:
        run: The run from ``get_run_info``.
    """
    print("=" * 80)
    print(f"Run: {run['run_id']}")
    print(f"Name: {run['name']}")
    print(f"Experiment: {run['experiment_name']}")
    print(f"Status: {run['status']}")
    print(f"Time: {_fmt_time(run['start_time'])} -> {_fmt_time(run['end_time'])}")
    if run["params"]:
        print("Params:")
        for k, v in sorted(run["params"].items()):
            print(f"  {k}: {v}")
    if run["metrics"]:
        print("Metrics:")
        for k, v in sorted(run["metrics"].items()):
            print(f"  {k}: {v:.2f}")
    if run["tags"]:
        print("Tags:")
        for k, v in sorted(run["tags"].items()):
            safe_print(f"  {k}: {v}")
    print("=" * 80)


def _local(value: Any) -> str:
    """Format an aware ISO 8601 time in local time, or ``"unknown"``."""
    parsed = parse_ts(value)
    if parsed is None:
        return "unknown"
    return str(parsed.astimezone().strftime("%Y-%m-%d %H:%M:%S"))


def _print_step_time(params: dict[str, Any]) -> None:
    """Print the step's start, end, duration and status from its params.

    Args:
        params: The step's ``step_N_all_params.json`` content.
    """
    start = parse_ts(params.get("started_at"))
    end = parse_ts(params.get("ended_at"))
    duration = (
        f"{(end - start).total_seconds():.1f}s"
        if start is not None and end is not None
        else "unknown"
    )
    status = params.get("status") or "unknown"
    print(
        f"Time: {_local(params.get('started_at'))} -> "
        f"{_local(params.get('ended_at'))} | duration {duration} | status {status}"
    )


def _print_tool_times(trace: list[dict[str, Any]]) -> None:
    """Print each streamed tool call's local start time and duration.

    Prints nothing for an empty trace, and ``Tool times: unknown`` when no
    call carries a ``ts``.

    Args:
        trace: The step's raw ``tool_trace`` dicts.
    """
    if not trace:
        return
    rows = tool_timings(trace)
    if not any(row["ts"] for row in rows):
        print("\nTool times: unknown")
        return
    print("\nTool times:")
    for row in rows:
        line = f"  {_local(row['ts'])}  {row['name']}"
        if row["duration_s"] is not None:
            line += f"  ({row['duration_s']:.1f}s)"
        safe_print(line)


def _print_step(rec: dict[str, Any], args: argparse.Namespace) -> None:
    """Print one step: times, prompt, checked sources and tool trace.

    A step without a readable conversation stops after the sources, which
    already name the conversation problem, only when no messages were found
    (a failed step read from its params' ``stream_file`` still prints its
    tool trace); its time line always shows.

    Args:
        rec: The step record from ``read_run_steps``.
        args: The parsed command line.
    """
    print(f"\n{'─' * 40} Step {rec['step']} {'─' * 40}")
    _print_step_time(rec["params"])

    prompt = rec["prompt"]
    if prompt is None:
        print("Prompt: missing")
    else:
        preview = prompt[:2000] if args.show_content else prompt[:500]
        safe_print(f"Prompt: {preview}")
        if len(prompt) > len(preview):
            print(f"  ... ({len(prompt)} chars total)")

    print("Sources:")
    for line in format_sources(rec):
        safe_print(line)

    if (rec["conversation_error"] and not rec["messages"]) or args.prompt_only:
        return

    print("\nTool Trace:")
    print_tool_trace(
        rec["messages"],
        rec["response"],
        filter_text=args.filter,
        show_content=args.show_content,
        content_limit=args.content_limit,
    )
    _print_tool_times(rec["tool_trace"])


def main() -> None:
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Inspect a single MLflow run's conversation trace",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("run_id", help="Run ID (full or prefix)")
    parser.add_argument(
        "--step",
        type=int,
        help="Show only this step number (default: all steps)",
    )
    parser.add_argument(
        "--filter",
        type=str,
        help="Filter trace to entries matching this text",
    )
    parser.add_argument(
        "--show-content",
        action="store_true",
        help="Show full tool input/output content",
    )
    parser.add_argument(
        "--content-limit",
        type=int,
        default=500,
        help="Max chars for content display (default: 500)",
    )
    parser.add_argument(
        "--prompt-only",
        action="store_true",
        help="Only show the prompt text for each step",
    )
    parser.add_argument("--db-path", type=str, help="Path to MLflow SQLite database")

    args = parser.parse_args()

    db_path = Path(args.db_path) if args.db_path else get_mlflow_db_path()
    if not db_path.exists():
        print(f"Error: MLflow database not found at {db_path}")
        return

    conn = sqlite3.connect(db_path)
    try:
        run, err = get_run_info(conn, args.run_id)
        if run is None:
            print(f"Error: {err}")
            return
        _print_header(run)
    finally:
        conn.close()

    with Skipped() as skipped:
        found, problem = read_run_steps(str(run["artifact_uri"]), skipped)
    if problem:
        print(f"\n{problem} ({run['artifact_uri']})")
        return
    records = cast(list[dict[str, Any]], found)

    if args.step is not None:
        available = [rec["step"] for rec in records]
        records = [rec for rec in records if rec["step"] == args.step]
        if not records:
            print(f"\nStep {args.step} not found. Available: {available}")
            return

    for rec in records:
        _print_step(rec, args)


if __name__ == "__main__":
    main()
