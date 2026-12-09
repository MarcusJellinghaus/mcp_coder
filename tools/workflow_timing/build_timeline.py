"""Timeline of one Jenkins executor build: LLM turns, gaps and server-side checks.

End to end for a single build:

1. Jenkins: name, start, duration and archived artifacts of the build.
2. Transcripts: the build's LLM turns from the turns CSV of
   ``extract_llm_timing.py --jenkins`` (run it first, covering the build date),
   each with its top time buckets.
3. Console phase lines (``log_phase``, INFO level): each workflow phase with
   its nesting depth and self-time (its time minus the shorter phases it
   contains and the LLM turns), "pipeline time" before the first / after the
   last phase line, and unexplained gaps between them. Without phase lines:
   the gaps between LLM turns.
4. Archived MCP server logs (``logs/mcp_tools_py_*.log``): each check's
   server-side start and end, i.e. real execution time without client queueing.

Console asctimes are local time without zone: run this in the executor's
time zone.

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
    PhaseSpan,
    artifact_text,
    jenkins_handle,
    phase_spans,
    server_check_spans,
)
from analyze_llm_timing import bucket_seconds  # type: ignore[import-not-found]  # noqa: E402

from mcp_coder.jenkins_operations.client import create_jenkins_client

# A start taken from the ``duration_s`` fallback may lie this far before the
# real start; ends are always exact (the end line's asctime).
CONTAINMENT_TOLERANCE_S = 0.1
OUTSIDE_LLM = "outside LLM (mcp-coder, git, GitHub, CI)"
NO_PHASES_NOTICE = "No phase lines in the console (INFO log level needed)"

Interval = tuple[float, float]
Row = tuple[float, float, str]


def _fmt(seconds: float) -> str:
    seconds = max(seconds, 0.0)
    return f"{int(seconds // 60):3d}m{int(seconds % 60):02d}s"


def _merged(intervals: list[Interval], lo: float, hi: float) -> list[Interval]:
    """Union of ``intervals`` clipped to ``[lo, hi]``, sorted and disjoint."""
    merged: list[Interval] = []
    for a, b in sorted(intervals):
        a, b = max(a, lo), min(b, hi)
        if b <= a:
            continue
        if merged and a <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        else:
            merged.append((a, b))
    return merged


def covered_seconds(intervals: list[Interval], lo: float, hi: float) -> float:
    """Length of the union of ``intervals`` clipped to ``[lo, hi]``."""
    return sum(b - a for a, b in _merged(intervals, lo, hi))


def uncovered(intervals: list[Interval], lo: float, hi: float) -> list[Interval]:
    """Parts of ``[lo, hi]`` that no interval covers, in order."""
    holes: list[Interval] = []
    cursor = lo
    for a, b in _merged(intervals, lo, hi):
        if a > cursor:
            holes.append((cursor, a))
        cursor = b
    if hi > cursor:
        holes.append((cursor, hi))
    return holes


def _contains(outer: PhaseSpan, inner: PhaseSpan) -> bool:
    """Whether phase ``inner`` lies inside ``outer`` and is strictly shorter."""
    return bool(
        inner.start >= outer.start - CONTAINMENT_TOLERANCE_S
        and inner.end <= outer.end
        and inner.end - inner.start < outer.end - outer.start
    )


def phase_rows(
    phases: list[PhaseSpan], llm: list[Interval]
) -> list[tuple[PhaseSpan, int, float]]:
    """Each phase with its nesting depth and self-time.

    Self-time is the phase's time minus the union of the phases it contains
    and the LLM turns; depth is the number of phases containing it.

    Returns:
        ``(phase, depth, self_s)`` in ``phases`` order.
    """
    rows: list[tuple[PhaseSpan, int, float]] = []
    for phase in phases:
        inside = [(q.start, q.end) for q in phases if _contains(phase, q)] + llm
        covered = covered_seconds(inside, phase.start, phase.end)
        self_s = max(0.0, (phase.end - phase.start) - covered)
        depth = sum(1 for q in phases if _contains(outer=q, inner=phase))
        rows.append((phase, depth, self_s))
    return rows


def timeline_rows(
    phases: list[PhaseSpan],
    llm: list[Interval],
    start: float,
    end: float,
    min_gap: float,
) -> tuple[list[Row], list[str]]:
    """Phase, gap and pipeline rows plus the notice/summary lines of one build.

    Args:
        phases: The console's phase spans.
        llm: The build's LLM turns as ``(start, end)``.
        start: Build start (epoch seconds).
        end: Build end (epoch seconds).
        min_gap: Shortest gap shown as a row.

    Returns:
        ``(rows, lines)``: rows as ``(t0, t1, label)``; lines are the
        optional notice and the summary line.
    """
    llm_total = sum(b - a for a, b in llm)
    if not phases:
        gaps = [
            (a, b, OUTSIDE_LLM)
            for a, b in uncovered(llm, start, end)
            if b - a >= min_gap
        ]
        gap_total = sum(b - a for a, b, _ in gaps)
        summary = (
            f"build {_fmt(end - start)} = LLM turns {_fmt(llm_total)}"
            f" + gaps >= {min_gap:.0f}s {_fmt(gap_total)} + small gaps"
        )
        return gaps, [NO_PHASES_NOTICE, summary]

    rows: list[Row] = []
    self_total = 0.0
    for p, depth, self_s in phase_rows(phases, llm):
        step = f" step={p.step}" if p.step is not None else ""
        label = f"phase {p.name}{step} {p.status} self {_fmt(self_s)}"
        rows.append((p.start, p.end, "  " * depth + label))
        self_total += self_s

    first = min(p.start for p in phases)
    last = max(p.end for p in phases)
    if first > start:
        rows.append((start, first, "pipeline time"))
    if end > last:
        rows.append((last, end, "pipeline time"))
    holes = uncovered([(p.start, p.end) for p in phases] + llm, first, last)
    rows.extend((a, b, "unexplained") for a, b in holes if b - a >= min_gap)

    summary = (
        f"build {_fmt(end - start)} = pipeline before {_fmt(first - start)}"
        f" + phase self-time {_fmt(self_total)} + LLM turns {_fmt(llm_total)}"
        f" + unexplained {_fmt(sum(b - a for a, b in holes))}"
        f" + pipeline after {_fmt(end - last)}"
    )
    return rows, [summary]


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
    job = resolve_job(args.jenkins_job)
    info = jenkins_handle(client).get_build_info(job, args.build)
    phases = phase_spans(client.get_console_output(job, args.build))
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
    for turn in turns:
        t0 = datetime.fromisoformat(turn["start"]).timestamp()
        wall = float(turn["wall_s"])
        top = sorted(bucket_seconds(turn).items(), key=lambda kv: -kv[1])[:4]
        parts = ", ".join(f"{k} {_fmt(v).strip()}" for k, v in top if v >= 1)
        events.append(
            (t0, t0 + wall, f"LLM {turn['workflow']}/{turn['step']}: {parts}")
        )
    llm = [(t0, t1) for t0, t1, _ in events]
    timeline, lines = timeline_rows(phases, llm, start, end, args.min_gap)

    server: list[tuple[float, float, str]] = []
    if not args.no_server_logs:
        for path in paths:
            if "/logs/mcp_tools_py_" in path:
                text = artifact_text(client, info["url"], path)
                for s0, s1, check, detail in server_check_spans(text):
                    server.append((s0, s1, f"  [mcp-tools-py] {check} {detail}"))

    print(f"\n{'offset':>8s} {'duration':>8s}  what")
    for t0, t1, label in sorted(events + timeline + server):
        print(f"{_fmt(t0 - start)} {_fmt(t1 - t0)}  {label[:150]}")

    by_check: dict[str, float] = defaultdict(float)
    for s0, s1, label in server:
        by_check[label.split()[1]] += s1 - s0
    print()
    for line in lines:
        print(line)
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
