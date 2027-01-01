#!/usr/bin/env python3
"""View latest MLflow database entries.

This script queries the MLflow SQLite database and displays recent runs
with their parameters, metrics, and artifact locations.

Usage:
    python tools/mlflow/get_latest_mlflow_db_entries.py [--limit N] [--experiment NAME]

Examples:
    # Show last 5 runs
    python tools/mlflow/get_latest_mlflow_db_entries.py

    # Show last 10 runs
    python tools/mlflow/get_latest_mlflow_db_entries.py --limit 10

    # Show runs from specific experiment
    python tools/mlflow/get_latest_mlflow_db_entries.py --experiment mcp-coder-conversations
"""

import argparse
import sqlite3
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

from _mlflow_reader import (  # type: ignore[import-not-found]
    Skipped,
    format_sources,
    get_mlflow_db_path,
    read_run_steps,
)


def format_timestamp(timestamp_ms: int) -> str:
    """Format timestamp from milliseconds to readable string."""
    return datetime.fromtimestamp(timestamp_ms / 1000).strftime("%Y-%m-%d %H:%M:%S")


def get_experiments(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Get all active experiments."""
    cursor = conn.cursor()
    cursor.execute("""
        SELECT experiment_id, name, artifact_location, lifecycle_stage
        FROM experiments
        WHERE lifecycle_stage = 'active'
        ORDER BY experiment_id
    """)

    experiments = []
    for row in cursor.fetchall():
        experiments.append(
            {
                "id": row[0],
                "name": row[1],
                "artifact_location": row[2],
                "lifecycle_stage": row[3],
            }
        )

    return experiments


def get_latest_runs(
    conn: sqlite3.Connection, limit: int = 5, experiment_name: str | None = None
) -> list[dict[str, Any]]:
    """Get latest runs with their details."""
    cursor = conn.cursor()

    # Build query
    query = """
        SELECT 
            r.run_uuid,
            r.experiment_id,
            r.name,
            r.start_time,
            r.end_time,
            r.artifact_uri,
            r.status,
            e.name as experiment_name
        FROM runs r
        JOIN experiments e ON r.experiment_id = e.experiment_id
        WHERE r.lifecycle_stage = 'active'
    """

    params: list[Any] = []
    if experiment_name:
        query += " AND e.name = ?"
        params.append(experiment_name)

    query += " ORDER BY r.start_time DESC LIMIT ?"
    params.append(limit)

    cursor.execute(query, params)

    runs = []
    for row in cursor.fetchall():
        run_id = row[0]
        runs.append(
            {
                "run_id": run_id,
                "experiment_id": row[1],
                "name": row[2],
                "start_time": format_timestamp(row[3]) if row[3] else "N/A",
                "end_time": format_timestamp(row[4]) if row[4] else "N/A",
                "artifact_uri": row[5],
                "status": row[6],
                "experiment_name": row[7],
                "params": get_run_params(conn, run_id),
                "metrics": get_run_metrics(conn, run_id),
            }
        )

    return runs


def get_run_params(conn: sqlite3.Connection, run_id: str) -> dict[str, str]:
    """Get parameters for a run."""
    cursor = conn.cursor()
    cursor.execute(
        "SELECT key, value FROM params WHERE run_uuid = ? ORDER BY key", (run_id,)
    )
    return {row[0]: row[1] for row in cursor.fetchall()}


def get_run_metrics(conn: sqlite3.Connection, run_id: str) -> dict[str, float]:
    """Get metrics for a run."""
    cursor = conn.cursor()
    cursor.execute(
        "SELECT key, value FROM metrics WHERE run_uuid = ? ORDER BY key", (run_id,)
    )
    return {row[0]: float(row[1]) for row in cursor.fetchall()}


def _truncate(text: str, limit: int) -> str:
    return text[:limit] + "..." if len(text) > limit else text


def _count_tool_uses(messages: list[dict[str, Any]]) -> int:
    count = 0
    for msg in messages:
        message = msg.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        if isinstance(content, list):
            count += sum(
                1
                for block in content
                if isinstance(block, dict) and block.get("type") == "tool_use"
            )
    return count


def step_activity(record: dict[str, Any]) -> str:
    """Summarise one step's activity in a single line.

    Args:
        record: A step record from ``read_run_steps``.

    Returns:
        ``"<source>: <type> <count>, ..."`` for message sources,
        ``"tool_trace: N tool calls"`` for a tool trace, else the
        conversation error or ``"no source found"``.
    """
    source = record.get("source")
    messages: list[dict[str, Any]] = record.get("messages") or []
    if source == "tool_trace":
        count = _count_tool_uses(messages)
        noun = "tool call" if count == 1 else "tool calls"
        return f"tool_trace: {count} {noun}"
    if source is not None:
        counts = Counter(str(msg.get("type", "unknown")) for msg in messages)
        parts = ", ".join(f"{kind} {n}" for kind, n in sorted(counts.items()))
        return f"{source}: {parts or 'no messages'}"
    error = record.get("conversation_error")
    return str(error) if error else "no source found"


def _print_conversation(artifact_uri: str, skipped: Skipped) -> None:
    """Print the conversation block of one run from its step records."""
    records, problem = read_run_steps(artifact_uri, skipped)
    if problem:
        print(f"\n    Conversation: {problem}")
        return
    print("\n    Conversation:")
    print(f"      Steps: {len(records)}")
    first = records[0]
    prompt = first["prompt"] or "missing"
    safe_print(f"      Prompt (step {first['step']}): {_truncate(prompt, 100)}")
    response = records[-1]["response"] or "no response recorded"
    safe_print(f"      Response (last step): {_truncate(response, 150)}")
    for rec in records:
        safe_print(f"      step {rec['step']}: {step_activity(rec)}")
    for rec in records:
        if rec["source"] is None:
            print(f"      step {rec['step']} sources:")
            for line in format_sources(rec):
                safe_print(f"      {line}")


def print_experiments(experiments: list[dict[str, Any]]) -> None:
    """Print experiments in a formatted table."""
    print("\n" + "=" * 80)
    print("EXPERIMENTS")
    print("=" * 80)

    for exp in experiments:
        print(f"\nID: {exp['id']}")
        print(f"Name: {exp['name']}")
        print(f"Artifact Location: {exp['artifact_location']}")
        print(f"Status: {exp['lifecycle_stage']}")


def safe_print(text: str) -> None:
    """Print text with Unicode fallback for Windows console.

    Args:
        text: Text to print
    """
    try:
        print(text)
    except UnicodeEncodeError:
        # Fallback for Windows console with cp1252 encoding
        print(text.encode("ascii", "replace").decode("ascii"))


def print_runs(
    runs: list[dict[str, Any]], skipped: Skipped, show_conversation: bool = True
) -> None:
    """Print runs in a formatted table.

    Args:
        runs: List of run data dictionaries
        skipped: Records conversation input that cannot be used
        show_conversation: Whether to show conversation details
    """
    print("\n" + "=" * 80)
    print(f"LATEST RUNS ({len(runs)} total)")
    print("=" * 80)

    for i, run in enumerate(runs, 1):
        print(f"\n[{i}] Run: {run['name'] or 'Unnamed'}")
        print(f"    ID: {run['run_id']}")
        print(f"    Experiment: {run['experiment_name']}")
        print(f"    Status: {run['status']}")
        print(f"    Start: {run['start_time']}")
        print(f"    End: {run['end_time']}")
        print(f"    Artifacts: {run['artifact_uri']}")

        # Show conversation details
        if show_conversation:
            _print_conversation(run["artifact_uri"], skipped)

        if run["params"]:
            print(f"\n    Parameters ({len(run['params'])}):")
            for key, value in sorted(run["params"].items()):
                print(f"      {key}: {value}")

        if run["metrics"]:
            print(f"\n    Metrics ({len(run['metrics'])}):")
            for key, value in sorted(run["metrics"].items()):
                print(f"      {key}: {value:.4f}")


def main() -> None:
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="View latest MLflow database entries",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--limit", type=int, default=5, help="Number of runs to display (default: 5)"
    )
    parser.add_argument("--experiment", type=str, help="Filter by experiment name")
    parser.add_argument(
        "--db-path",
        type=str,
        help="Path to MLflow SQLite database (auto-detected if not specified)",
    )
    parser.add_argument(
        "--experiments-only",
        action="store_true",
        help="Only show experiments, not runs",
    )
    parser.add_argument(
        "--no-conversation",
        action="store_true",
        help="Don't show conversation details (faster)",
    )

    args = parser.parse_args()

    # Get database path
    db_path = Path(args.db_path) if args.db_path else get_mlflow_db_path()

    if not db_path.exists():
        print(f"Error: MLflow database not found at {db_path}")
        print("\nLooked in:")
        print(f"  - {db_path}")
        return

    print(f"MLflow Database: {db_path}")

    # Connect to database
    conn = sqlite3.connect(db_path)

    try:
        # Get experiments
        experiments = get_experiments(conn)
        print_experiments(experiments)

        if not args.experiments_only:
            # Get latest runs
            runs = get_latest_runs(conn, args.limit, args.experiment)
            with Skipped() as skipped:
                print_runs(runs, skipped, show_conversation=not args.no_conversation)

    finally:
        conn.close()

    print("\n" + "=" * 80)


if __name__ == "__main__":
    main()
