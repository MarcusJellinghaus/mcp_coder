"""Timeline of one Jenkins executor build: LLM turns, gaps and server-side checks.

End to end for a single build:

1. Jenkins: name, start, duration and archived artifacts of the build.
2. Transcripts: the build's LLM turns from the turns CSV of
   ``extract_llm_timing.py --jenkins`` (run it first, covering the build date),
   each with its top time buckets.
3. Gaps between turns: time the build spent outside any LLM session
   (mcp-coder gates, git, GitHub, CI polling, start-up).
4. Archived MCP server logs (``logs/mcp_tools_py_*.log``): each check's
   server-side start and end, i.e. real execution time without client queueing.

Usage::

    python tools/workflow_timing/build_timeline.py 3794
    python tools/workflow_timing/build_timeline.py 3794 --min-gap 10 --no-server-logs
"""

import argparse
import csv
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _jenkins_join import resolve_job  # type: ignore[import-not-found]  # noqa: E402
from _sources import (  # type: ignore[import-not-found]  # noqa: E402
    artifact_text,
    jenkins_handle,
    server_check_spans,
)
from analyze_llm_timing import bucket_seconds  # type: ignore[import-not-found]  # noqa: E402

from mcp_coder.jenkins_operations.client import create_jenkins_client


def _fmt(seconds: float) -> str:
    seconds = max(seconds, 0.0)
    return f"{int(seconds // 60):3d}m{int(seconds % 60):02d}s"


def _turns_of(build: int, csv_path: Path) -> list[dict[str, Any]]:
    if not csv_path.is_file():
        return []
    with csv_path.open(encoding="utf-8") as fh:
        return [r for r in csv.DictReader(fh) if r.get("build") == str(build)]


def main(argv: list[str] | None = None) -> int:
    """CLI entry point.

    Args:
        argv: Arguments (default: ``sys.argv[1:]``).

    Returns:
        Exit code.
    """
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("build", type=int, help="executor build number")
    parser.add_argument("--jenkins-job", help="job path (default: configured executor)")
    parser.add_argument("--input", default=".ml_flow_analysis")
    parser.add_argument("--min-gap", type=float, default=20, help="show gaps >= N s")
    parser.add_argument("--no-server-logs", action="store_true")
    args = parser.parse_args(argv)

    client = create_jenkins_client()
    info = jenkins_handle(client).get_build_info(
        resolve_job(args.jenkins_job), args.build
    )
    start = info["timestamp"] / 1000
    duration = (info.get("duration") or 0) / 1000
    end = start + duration if duration else datetime.now().timestamp()
    paths = [str(a["relativePath"]) for a in info.get("artifacts", [])]
    print(f"{info.get('displayName')}  {info.get('result') or 'RUNNING'}")
    print(
        f"start {datetime.fromtimestamp(start):%Y-%m-%d %H:%M:%S}  duration {_fmt(end - start)}"
    )

    events: list[tuple[float, float, str]] = []
    turns = _turns_of(args.build, Path(args.input) / "llm_timing_turns.csv")
    if not turns:
        print(
            "No LLM turns for this build in the turns CSV (re-run extract_llm_timing.py --jenkins?)"
        )
    llm_total = 0.0
    for turn in turns:
        t0 = datetime.fromisoformat(turn["start"]).timestamp()
        wall = float(turn["wall_s"])
        llm_total += wall
        top = sorted(bucket_seconds(turn).items(), key=lambda kv: -kv[1])[:4]
        parts = ", ".join(f"{k} {_fmt(v).strip()}" for k, v in top if v >= 1)
        events.append(
            (t0, t0 + wall, f"LLM {turn['workflow']}/{turn['step']}: {parts}")
        )

    cursor = start
    gaps: list[tuple[float, float, str]] = []
    for t0, t1, _label in sorted(events):
        if t0 - cursor >= args.min_gap:
            gaps.append((cursor, t0, "outside LLM (mcp-coder, git, GitHub, CI)"))
        cursor = max(cursor, t1)
    if end - cursor >= args.min_gap:
        gaps.append((cursor, end, "outside LLM (mcp-coder, git, GitHub, CI)"))

    server: list[tuple[float, float, str]] = []
    if not args.no_server_logs:
        for path in paths:
            if "/logs/mcp_tools_py_" in path:
                text = artifact_text(client, info["url"], path)
                for s0, s1, check, detail in server_check_spans(text):
                    server.append((s0, s1, f"  [mcp-tools-py] {check} {detail}"))

    print(f"\n{'offset':>8s} {'duration':>8s}  what")
    for t0, t1, label in sorted(events + gaps + server):
        print(f"{_fmt(t0 - start)} {_fmt(t1 - t0)}  {label[:150]}")

    gap_total = sum(t1 - t0 for t0, t1, _ in gaps)
    by_check: dict[str, float] = defaultdict(float)
    for s0, s1, label in server:
        by_check[label.split()[1]] += s1 - s0
    print(
        f"\nbuild {_fmt(end - start)} = LLM turns {_fmt(llm_total)} + gaps >= {args.min_gap:.0f}s {_fmt(gap_total)} + small gaps"
    )
    if by_check:
        print(
            "server-side check time: "
            + ", ".join(f"{k} {_fmt(v).strip()}" for k, v in sorted(by_check.items()))
        )
    other = [p for p in paths if "/logs/mcp_" not in p]
    print(
        f"artifacts: {len(paths)} ({len(paths) - len(other)} MCP server logs; others: {', '.join(Path(p).name for p in other[:6])})"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
