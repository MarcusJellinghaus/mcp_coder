#!/usr/bin/env python3
"""Extract raw tool call + result pairs from MLflow conversation artifacts.

Every step of a run is read, from whichever source holds its messages
(``raw_response["messages"]``, the NDJSON ``stream_file`` or the
``tool_trace``). Calls are paired with results by ``tool_use_id``; a call
without a result is written with ``"tool_result": null``. Each written pair
also carries its ``step`` and ``source``.

Two modes:
  1. One example per unique tool name (for building test data):
     python tools/mlflow/extract_mlflow_tool_calls.py --unique --output tool_samples/

     A pair with a result replaces an earlier one without a result.

  2. All tool calls from a specific run (for debugging a session):
     python tools/mlflow/extract_mlflow_tool_calls.py --run <run_id> --output tool_samples/

Options:
    --limit N       Max runs to scan when using --unique (default: 50)
    --output DIR    Output directory (default: current dir)
    --run ID        Extract all tool calls from a specific run (prefix match)
    --unique        Extract one example per unique tool name across recent runs
    --db-path PATH  Path to MLflow SQLite database (auto-detected if not specified)

Examples:
    # One file per unique tool type from last 50 runs
    python tools/mlflow/extract_mlflow_tool_calls.py --unique --output tool_samples/

    # All tool calls from a specific run
    python tools/mlflow/extract_mlflow_tool_calls.py --run 962a21de --output tool_samples/

    # Scan more runs for unique tools
    python tools/mlflow/extract_mlflow_tool_calls.py --unique --limit 100 --output tool_samples/
"""

import argparse
import json
import sqlite3
from pathlib import Path
from typing import Any

from _mlflow_reader import (  # type: ignore[import-not-found]
    Skipped,
    find_run,
    format_sources,
    get_mlflow_db_path,
    read_run_steps,
    source_summary,
)


def _blocks(message: dict[str, Any], kind: str) -> list[dict[str, Any]]:
    """Return the content blocks of ``kind`` in a Claude-style message."""
    inner = message.get("message")
    content = inner.get("content") if isinstance(inner, dict) else None
    if not isinstance(content, list):
        return []
    return [b for b in content if isinstance(b, dict) and b.get("type") == kind]


def extract_pairs(msgs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Extract tool call + result pairs from conversation messages.

    Results are matched to calls by ``tool_use_id``. A user message with a
    single ``tool_result`` block contributes its ``tool_use_result`` when
    present (the richer structured result); otherwise each block's
    ``content`` is used.

    Args:
        msgs: Claude-style messages.

    Returns:
        One ``{"tool_call", "tool_result"}`` dict per ``tool_use`` block, in
        order; ``tool_result`` is None when no result was found.
    """
    results: dict[Any, Any] = {}
    for m in msgs:
        if not isinstance(m, dict) or m.get("type") != "user":
            continue
        blocks = _blocks(m, "tool_result")
        for block in blocks:
            if len(blocks) == 1 and "tool_use_result" in m:
                results[block.get("tool_use_id")] = m["tool_use_result"]
            else:
                results[block.get("tool_use_id")] = block.get("content")

    pairs: list[dict[str, Any]] = []
    for m in msgs:
        if not isinstance(m, dict) or m.get("type") != "assistant":
            continue
        for block in _blocks(m, "tool_use"):
            pairs.append(
                {"tool_call": block, "tool_result": results.get(block.get("id"))}
            )
    return pairs


def get_recent_runs(conn: sqlite3.Connection, limit: int = 50) -> list[dict[str, Any]]:
    """Get recent active runs from the database, newest first.

    Args:
        conn: An open MLflow DB connection.
        limit: Maximum number of runs.

    Returns:
        Dicts with ``run_id``, ``artifact_uri`` and ``start_time``.
    """
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT run_uuid, artifact_uri, start_time
        FROM runs
        WHERE lifecycle_stage = 'active'
        ORDER BY start_time DESC
        LIMIT ?
        """,
        (limit,),
    )
    return [
        {"run_id": row[0], "artifact_uri": row[1], "start_time": row[2]}
        for row in cursor.fetchall()
    ]


def safe_filename(name: str) -> str:
    """Convert a tool name to a safe filename.

    Args:
        name: The tool name, e.g. ``mcp__mcp-workspace__edit_file``.

    Returns:
        E.g. ``tool_edit_file``.
    """
    if name.startswith("mcp__"):
        rest = name[5:]
        _, _, tool = rest.partition("__")
        if tool:
            return f"tool_{tool}"
    return f"tool_{name}"


def write_pair(output_dir: Path, filename: str, pair: dict[str, Any]) -> None:
    """Write a tool call/result pair as JSON.

    Args:
        output_dir: The output directory.
        filename: The file name without extension.
        pair: The pair to write.
    """
    out_file = output_dir / f"{filename}.json"
    out_file.write_text(
        json.dumps(pair, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"  {out_file.name}")


def _step_pairs(record: dict[str, Any]) -> list[dict[str, Any]]:
    """Return a step's pairs, each tagged with its step and source."""
    pairs = extract_pairs(record["messages"])
    for pair in pairs:
        pair["step"] = record["step"]
        pair["source"] = record["source"]
    return pairs


def extract_unique(
    conn: sqlite3.Connection, limit: int, output_dir: Path, skipped: Skipped
) -> None:
    """Extract one example per unique tool name from all steps of recent runs.

    Runs are scanned newest first; a pair with a result replaces a kept pair
    without one.

    Args:
        conn: An open MLflow DB connection.
        limit: Maximum number of runs to scan.
        output_dir: Where to write one file per tool name.
        skipped: Records conversation input that cannot be used.
    """
    runs = get_recent_runs(conn, limit)
    print(f"Scanning {len(runs)} runs for unique tool types...\n")

    seen: dict[str, dict[str, Any]] = {}
    all_records: list[dict[str, Any]] = []
    run_problems: list[str] = []
    for run in runs:
        records: list[dict[str, Any]]
        problem: str | None
        records, problem = read_run_steps(run["artifact_uri"], skipped)
        if problem:
            run_problems.append(problem)
            continue
        all_records.extend(records)
        for record in records:
            for pair in _step_pairs(record):
                name = str(pair["tool_call"].get("name", ""))
                kept = seen.get(name)
                if kept is None:
                    seen[name] = pair
                    print(f"  Found: {name} (from {run['run_id'][:12]})")
                elif kept["tool_result"] is None and pair["tool_result"] is not None:
                    seen[name] = pair
                    print(f"  Result for: {name} (from {run['run_id'][:12]})")

    print()
    for line in source_summary(all_records, run_problems):
        print(line)

    print(f"\n{len(seen)} unique tool types found. Writing files:\n")
    output_dir.mkdir(parents=True, exist_ok=True)
    for name, pair in sorted(seen.items()):
        write_pair(output_dir, safe_filename(name), pair)

    print(f"\nDone. {len(seen)} files written to {output_dir}")


def extract_run(
    conn: sqlite3.Connection, run_id_prefix: str, output_dir: Path, skipped: Skipped
) -> None:
    """Extract all tool calls from every step of a specific run.

    Args:
        conn: An open MLflow DB connection.
        run_id_prefix: A run id or a unique prefix of one.
        output_dir: Where to write one numbered file per call.
        skipped: Records conversation input that cannot be used.
    """
    run: dict[str, Any] | None
    error: str | None
    run, error = find_run(conn, run_id_prefix)
    if run is None:
        print(f"Error: {error}")
        return

    print(f"Run: {run['run_id']}")
    records: list[dict[str, Any]]
    problem: str | None
    records, problem = read_run_steps(run["artifact_uri"], skipped)
    if problem:
        print(f"Conversation: {problem}")
        return

    pairs: list[dict[str, Any]] = []
    for record in records:
        print(f"Step {record['step']}:")
        for line in format_sources(record):
            print(line)
        pairs.extend(_step_pairs(record))

    if not pairs:
        print("No tool calls found.")
        return

    print(f"\n{len(pairs)} tool calls found. Writing files:\n")
    output_dir.mkdir(parents=True, exist_ok=True)

    # Number files across all steps to preserve call order
    for i, pair in enumerate(pairs, 1):
        name = str(pair["tool_call"].get("name", "unknown"))
        write_pair(output_dir, f"{i:02d}_{safe_filename(name)}", pair)

    print(f"\nDone. {len(pairs)} files written to {output_dir}")


def main() -> None:
    """Parse arguments and extract tool call/result pairs."""
    parser = argparse.ArgumentParser(
        description="Extract tool call/result pairs from MLflow artifacts",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--unique",
        action="store_true",
        help="Extract one example per unique tool name across recent runs",
    )
    parser.add_argument(
        "--run",
        type=str,
        help="Extract all tool calls from a specific run (prefix match)",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=50,
        help="Max runs to scan when using --unique (default: 50)",
    )
    parser.add_argument(
        "--output",
        type=str,
        default=".",
        help="Output directory (default: current dir)",
    )
    parser.add_argument(
        "--db-path",
        type=str,
        help="Path to MLflow SQLite database (auto-detected if not specified)",
    )

    args = parser.parse_args()

    if not args.unique and not args.run:
        parser.error("Specify --unique or --run <run_id>")

    db_path: Path = Path(args.db_path) if args.db_path else get_mlflow_db_path()
    if not db_path.exists():
        print(f"Error: MLflow database not found at {db_path}")
        return

    print(f"Database: {db_path}\n")
    output_dir = Path(args.output)
    conn = sqlite3.connect(db_path)

    try:
        with Skipped() as skipped:
            if args.unique:
                extract_unique(conn, args.limit, output_dir, skipped)
            elif args.run:
                extract_run(conn, args.run, output_dir, skipped)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
