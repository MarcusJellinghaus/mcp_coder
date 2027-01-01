#!/usr/bin/env python3
"""Search MLflow conversation artifacts by text content.

Searches prompt text, response text, and tool calls across all MLflow runs.

Usage:
    python tools/mlflow/search_mlflow_artifacts.py "680"
    python tools/mlflow/search_mlflow_artifacts.py "task tracker" --field prompt
    python tools/mlflow/search_mlflow_artifacts.py "save_file" --field tools --limit 10
    python tools/mlflow/search_mlflow_artifacts.py "pr_info" --branch 680-refactor
"""

import argparse
import json
import re
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, cast

from _mlflow_reader import (  # type: ignore[import-not-found]
    Skipped,
    get_mlflow_db_path,
    read_run_steps,
    source_summary,
)


def format_timestamp(timestamp_ms: int) -> str:
    """Format timestamp from milliseconds."""
    return datetime.fromtimestamp(timestamp_ms / 1000).strftime("%Y-%m-%d %H:%M:%S")


def get_all_runs(
    conn: sqlite3.Connection,
    limit: int = 50,
    branch: str | None = None,
    working_dir: str | None = None,
) -> list[dict[str, Any]]:
    """Get runs with optional filters."""
    cursor = conn.cursor()
    query = """
        SELECT r.run_uuid, r.name, r.start_time, r.end_time,
               r.artifact_uri, r.status, e.name as experiment_name
        FROM runs r
        JOIN experiments e ON r.experiment_id = e.experiment_id
        WHERE r.lifecycle_stage = 'active'
        ORDER BY r.start_time DESC
        LIMIT ?
    """
    cursor.execute(query, (limit,))

    runs = []
    for row in cursor.fetchall():
        run_id = row[0]

        # Get params for filtering
        pcursor = conn.cursor()
        pcursor.execute("SELECT key, value FROM params WHERE run_uuid = ?", (run_id,))
        params = {r[0]: r[1] for r in pcursor.fetchall()}

        # Apply filters
        if (
            branch
            and params.get("branch_name", "") != branch
            and branch not in params.get("branch_name", "")
        ):
            continue
        if (
            working_dir
            and working_dir.lower() not in params.get("working_directory", "").lower()
        ):
            continue

        runs.append(
            {
                "run_id": run_id,
                "name": row[1],
                "start_time": format_timestamp(row[2]) if row[2] else "N/A",
                "start_time_ms": row[2],
                "end_time": format_timestamp(row[3]) if row[3] else "N/A",
                "artifact_uri": row[4],
                "status": row[5],
                "experiment_name": row[6],
                "params": params,
            }
        )
    return runs


def extract_searchable_text(step: dict[str, Any], field: str) -> list[dict[str, str]]:
    """Extract searchable text blocks from a step record.

    Args:
        step: A ``StepRecord`` from the shared reader.
        field: ``all``, ``prompt``, ``response``, ``tools`` or ``results``.

    Returns:
        ``{"field", "text"}`` entries for the requested field.
    """
    results = []
    prompt = step["prompt"] or ""

    if field in ("all", "prompt") and prompt:
        results.append({"field": "prompt", "text": prompt})

    if field in ("all", "response"):
        text = step["response"] or ""
        if text:
            results.append({"field": "response", "text": text})

    for msg in step["messages"]:
        content = msg.get("message", {}).get("content", [])

        if isinstance(content, list):
            for block in content:
                if not isinstance(block, dict):
                    continue
                bt = block.get("type", "")

                if bt == "tool_use" and field in ("all", "tools"):
                    name = block.get("name", "")
                    inp = json.dumps(block.get("input", {}))
                    results.append(
                        {"field": f"tool_call:{name}", "text": name + " " + inp}
                    )

                if bt == "text" and field in ("all", "response"):
                    t = block.get("text", "")
                    if t.strip():
                        results.append({"field": "assistant_text", "text": t})

        # Tool results
        tr = msg.get("tool_use_result")
        if tr and field in ("all", "results"):
            if isinstance(tr, dict):
                content_str = str(tr.get("content", ""))
            else:
                content_str = str(tr)
            if content_str.strip():
                results.append({"field": "tool_result", "text": content_str})

    return results


def search_runs(
    runs: list[dict[str, Any]],
    query: str,
    skipped: Skipped,
    field: str = "all",
    case_sensitive: bool = False,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Search across all runs for matching text.

    Args:
        runs: Runs from ``get_all_runs``.
        query: Text or regex to search for.
        skipped: Records conversation input that cannot be used.
        field: Which field to search.
        case_sensitive: Match case.

    Returns:
        The runs with matches, and the source summary lines over every
        scanned step and every run that yielded no steps.
    """
    matches = []
    flags = 0 if case_sensitive else re.IGNORECASE
    records_all: list[dict[str, Any]] = []
    problems: list[str] = []

    for run in runs:
        found, problem = read_run_steps(run["artifact_uri"], skipped)
        if problem:
            problems.append(cast(str, problem))
            continue
        steps = cast(list[dict[str, Any]], found)
        records_all.extend(steps)
        run_matches = []

        for step in steps:
            texts = extract_searchable_text(step, field)
            for entry in texts:
                if re.search(query, entry["text"], flags):
                    # Extract context around match
                    m = re.search(query, entry["text"], flags)
                    if m:
                        start = max(0, m.start() - 80)
                        end = min(len(entry["text"]), m.end() + 80)
                        context = entry["text"][start:end]
                        if start > 0:
                            context = "..." + context
                        if end < len(entry["text"]):
                            context = context + "..."

                    run_matches.append(
                        {
                            "step": step["step"],
                            "field": entry["field"],
                            "context": context,
                        }
                    )

        if run_matches:
            matches.append(
                {
                    "run": run,
                    "matches": run_matches,
                }
            )

    return matches, cast(list[str], source_summary(records_all, problems))


def safe_print(text: str) -> None:
    """Print with Unicode fallback."""
    try:
        print(text)
    except UnicodeEncodeError:
        print(text.encode("ascii", "replace").decode("ascii"))


def main() -> None:
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Search MLflow conversation artifacts by text content",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("query", help="Text or regex to search for")
    parser.add_argument(
        "--field",
        choices=["all", "prompt", "response", "tools", "results"],
        default="all",
        help="Which field to search (default: all)",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=50,
        help="Max runs to scan (default: 50)",
    )
    parser.add_argument(
        "--branch", type=str, help="Filter by branch name (substring match)"
    )
    parser.add_argument(
        "--working-dir",
        type=str,
        help="Filter by working directory (substring match)",
    )
    parser.add_argument(
        "--case-sensitive", action="store_true", help="Case-sensitive search"
    )
    parser.add_argument("--db-path", type=str, help="Path to MLflow SQLite database")

    args = parser.parse_args()

    db_path = Path(args.db_path) if args.db_path else get_mlflow_db_path()
    if not db_path.exists():
        print(f"Error: MLflow database not found at {db_path}")
        return

    print(f"Database: {db_path}")
    print(f"Searching for: {args.query!r} in field={args.field}")
    if args.branch:
        print(f"Branch filter: {args.branch}")
    if args.working_dir:
        print(f"Working dir filter: {args.working_dir}")
    print()

    conn = sqlite3.connect(db_path)
    try:
        runs = get_all_runs(conn, args.limit, args.branch, args.working_dir)
        print(f"Scanning {len(runs)} runs...")
        with Skipped() as skipped:
            matches, summary = search_runs(
                runs, args.query, skipped, args.field, args.case_sensitive
            )

        print(f"Found {len(matches)} runs with matches.\n")
        print("=" * 80)

        for hit in matches:
            run = hit["run"]
            branch = run["params"].get("branch_name", "N/A")
            wdir = run["params"].get("working_directory", "N/A")
            print(f"\nRun: {run['run_id']}")
            print(f"  Time: {run['start_time']} -> {run['end_time']}")
            print(f"  Branch: {branch}")
            print(f"  Working Dir: {wdir}")
            print(f"  Status: {run['status']}")
            print(f"  Matches ({len(hit['matches'])}):")

            for m in hit["matches"]:
                safe_print(f"    [step {m['step']}] {m['field']}:")
                safe_print(f"      {m['context']}")
            print("-" * 80)

        print()
        for line in summary:
            safe_print(line)

    finally:
        conn.close()


if __name__ == "__main__":
    main()
