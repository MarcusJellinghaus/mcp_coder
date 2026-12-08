"""Summarise where LLM workflow time goes, from ``extract_llm_timing.py`` CSVs.

Reports, per workflow step:

1. Wall time: turns, median / p90 / total minutes.
2. Breakdown: share of wall time per bucket (LLM thinking, LLM writing
   tool input, tool execution per category, start-up, harness).
3. Tools: calls, total, median, p90 and max seconds per tool bucket.
4. API latency: time-to-first-token and request duration vs tokens.
5. With ``--outcomes``: check results grouped by their first line.
6. With a builds CSV: Jenkins build duration vs. LLM time inside it.
7. With pytest in ``--args-for`` (default): pytest calls per step split into
   targeted / unit_suite / other, with calls per turn.

Usage::

    python tools/workflow_timing/analyze_llm_timing.py
    python tools/workflow_timing/analyze_llm_timing.py --workflow implement --detail
    python tools/workflow_timing/analyze_llm_timing.py --group-by repo-workflow
    python tools/workflow_timing/analyze_llm_timing.py --repo mcp_coder --args-for pytest pylint
    python tools/workflow_timing/analyze_llm_timing.py --outcomes pylint pytest mypy
"""

import argparse
import csv
import re
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

# Report columns: (header, labels from the turns CSV that sum into it).
# Labels not listed fall into "other".
_COLUMNS: list[tuple[str, tuple[str, ...]]] = [
    ("startup", ("t:cli_startup",)),
    ("ttft", ("t:llm_ttft",)),
    ("think", ("t:llm_thinking",)),
    ("text", ("t:llm_text", "t:llm_gap")),
    ("gen_write", ("t:llm_toolinput:write", "t:llm_toolinput:refactor")),
    ("gen_call", ()),  # every other llm_toolinput:* label
    ("read", ("t:tool:read",)),
    ("write", ("t:tool:write", "t:tool:refactor")),
    ("pytest", ("t:tool:pytest",)),
    ("pylint", ("t:tool:pylint",)),
    ("mypy", ("t:tool:mypy",)),
    ("ruff+fmt", ("t:tool:ruff", "t:tool:format")),
    ("chk_oth", ("t:tool:other_checks",)),
    ("git", ("t:tool:git", "t:tool:git_write")),
    ("github", ("t:tool:github", "t:tool:ci_status")),
    ("toolsrch", ("t:tool:toolsearch",)),
    ("harness", ("t:harness",)),
    ("other", ()),
]
_LEGEND = """\
Columns (share of wall time, exclusive):
  startup   CLI start-up before the prompt (MCP servers, session load)
  ttft      request sent -> first output (queueing + reading the context)
  think     model thinking            text      model writing prose
  gen_write model generating edit_file/save_file content ("writing code")
  gen_call  model generating arguments of other tool calls
  read/write/pytest/pylint/mypy/ruff+fmt/chk_oth/git/github/toolsrch
            tool execution            harness   Claude Code between tool result and next request
"""


def read_csv(path: Path) -> list[dict[str, Any]]:
    """Read a CSV into dicts (empty list when missing)."""
    if not path.is_file():
        print(f"Missing {path}: run extract_llm_timing.py first")
        return []
    with path.open(encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def num(value: Any) -> float:
    """Parse a CSV cell as float (blank -> 0)."""
    try:
        return float(value or 0)
    except ValueError:
        return 0.0


def pct(values: list[float], q: float) -> float:
    """Return the q-quantile (0..1) of values, nearest-rank."""
    if not values:
        return 0.0
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(q * len(ordered)))]


def bucket_seconds(row: dict[str, Any]) -> dict[str, float]:
    """Sum a turn's ``t:*`` labels into the report columns."""
    out: dict[str, float] = defaultdict(float)
    claimed: set[str] = set()
    for header, labels in _COLUMNS:
        for label in labels:
            out[header] += num(row.get(label))
            claimed.add(label)
    for key, value in row.items():
        if not key.startswith("t:") or key in claimed:
            continue
        header = "gen_call" if key.startswith("t:llm_toolinput:") else "other"
        out[header] += num(value)
    return out


def group_key(row: dict[str, Any], group_by: str) -> str:
    """Key a row by workflow, workflow/step, issue or day."""
    if group_by == "workflow":
        return str(row["workflow"])
    if group_by == "day":
        return str(row["start"])[:10]
    if group_by == "issue":
        return str(row.get("issue") or "-")
    if group_by == "repo":
        return str(row.get("repo") or "(unknown)")
    if group_by == "repo-workflow":
        return f"{row.get('repo') or '(unknown)'}:{row['workflow']}"
    return f"{row['workflow']}/{row['step']}"


def print_wall(groups: dict[str, list[dict[str, Any]]]) -> None:
    """Section 1: wall time per group."""
    print("\n## Wall time per step (minutes)")
    print(
        f"{'step':40s} {'turns':>6s} {'median':>7s} {'p90':>7s} {'max':>7s} {'total':>8s} {'share':>6s}"
    )
    grand = sum(num(r["wall_s"]) for rows in groups.values() for r in rows) or 1
    for key, rows in sorted(
        groups.items(), key=lambda kv: -sum(num(r["wall_s"]) for r in kv[1])
    ):
        walls = [num(r["wall_s"]) / 60 for r in rows]
        total = sum(walls)
        print(
            f"{key[:40]:40s} {len(rows):6d} {statistics.median(walls):7.1f} "
            f"{pct(walls, 0.9):7.1f} {max(walls):7.1f} {total:8.0f} {100 * total * 60 / grand:5.1f}%"
        )


def print_breakdown(groups: dict[str, list[dict[str, Any]]]) -> None:
    """Section 2: share of wall time per bucket, per group."""
    headers = [h for h, _ in _COLUMNS]
    print("\n## Where the time goes (% of wall time)")
    print(_LEGEND)
    print(f"{'step':32s} " + " ".join(f"{h:>8s}" for h in headers) + f" {'hours':>6s}")
    total_all: dict[str, float] = defaultdict(float)
    ordered = sorted(
        groups.items(), key=lambda kv: -sum(num(r["wall_s"]) for r in kv[1])
    )
    for key, rows in ordered + [("ALL", [r for rs in groups.values() for r in rs])]:
        sums: dict[str, float] = defaultdict(float)
        for row in rows:
            for h, v in bucket_seconds(row).items():
                sums[h] += v
        wall = sum(sums.values()) or 1
        if key != "ALL":
            for h, v in sums.items():
                total_all[h] += v
        print(
            f"{key[:32]:32s} "
            + " ".join(f"{100 * sums[h] / wall:8.1f}" for h in headers)
            + f" {wall / 3600:6.1f}"
        )


def print_tools(tool_rows: list[dict[str, Any]], by: str) -> None:
    """Section 3: tool execution statistics."""
    stats: dict[str, list[float]] = defaultdict(list)
    errors: dict[str, int] = defaultdict(int)
    for row in tool_rows:
        key = row[by]
        stats[key].append(num(row["duration_s"]))
        errors[key] += row.get("is_error") == "True"
    print(f"\n## Tool execution by {by} (seconds; not exclusive)")
    print(
        f"{by:45s} {'calls':>6s} {'total_min':>9s} {'median':>7s} {'p90':>7s} {'max':>7s} {'errors':>6s}"
    )
    for key, values in sorted(stats.items(), key=lambda kv: -sum(kv[1]))[:30]:
        print(
            f"{key[:45]:45s} {len(values):6d} {sum(values) / 60:9.1f} {statistics.median(values):7.1f} "
            f"{pct(values, 0.9):7.1f} {max(values):7.1f} {errors[key]:6d}"
        )


def print_queue(turns: list[dict[str, Any]], tool_rows: list[dict[str, Any]]) -> None:
    """Check the serial-execution assumption and show how long calls wait."""
    ooo = sum(num(r.get("out_of_order")) for r in turns)
    queued = [num(r.get("queued_s")) for r in tool_rows]
    waited = [q for q in queued if q > 1]
    print("\n## Tool queueing (calls issued while another call runs)")
    print(
        f"results out of issue order: {ooo:.0f} of {len(tool_rows)} calls (0 = strictly serial)"
    )
    print(
        f"calls that waited >1s: {len(waited)}   total wait {sum(waited) / 3600:.1f} h (already excluded from durations)"
    )


def print_check_args(tool_rows: list[dict[str, Any]], bucket: str, top: int) -> None:
    """Group one check bucket's calls by their arguments."""
    stats: dict[str, list[float]] = defaultdict(list)
    for row in tool_rows:
        if row["bucket"] == bucket:
            stats[row.get("args") or ""].append(num(row["duration_s"]))
    if not stats:
        return
    print(f"\n## {bucket} calls by arguments (top {top} by total time)")
    print(f"{'calls':>6s} {'total_min':>9s} {'median':>7s} {'p90':>7s}  args")
    for args, values in sorted(stats.items(), key=lambda kv: -sum(kv[1]))[:top]:
        print(
            f"{len(values):6d} {sum(values) / 60:9.1f} {statistics.median(values):7.1f} "
            f"{pct(values, 0.9):7.1f}  {args[:150]}"
        )


def print_pytest_split(
    turns: list[dict[str, Any]], tools: list[dict[str, Any]]
) -> None:
    """Print pytest calls per step and kind (targeted / unit_suite / other), with calls per turn."""
    rows = [r for r in tools if r["bucket"] == "pytest"]
    if not rows:
        return
    if "pytest_kind" not in rows[0]:
        print(
            "\n(no pytest_kind column in the tools CSV: re-run extract_llm_timing.py"
            " for the pytest split)"
        )
        return
    turns_per_step = Counter(group_key(t, "step") for t in turns)
    stats: dict[tuple[str, str], list[float]] = defaultdict(list)
    for row in rows:
        key = (group_key(row, "step"), row["pytest_kind"] or "other")
        stats[key].append(num(row["duration_s"]))
    print("\n## pytest split per step")
    print(
        f"{'step':40s} {'kind':10s} {'calls':>6s} {'total_min':>9s} {'median':>7s} {'per_turn':>8s}"
    )
    for (step, kind), values in sorted(stats.items()):
        per_turn = len(values) / (turns_per_step[step] or 1)
        print(
            f"{step[:40]:40s} {kind:10s} {len(values):6d} {sum(values) / 60:9.1f} "
            f"{statistics.median(values):7.1f} {per_turn:8.2f}"
        )


def print_outcomes(tool_rows: list[dict[str, Any]], bucket: str, top: int) -> None:
    """Group one bucket's results by their first words (digits -> N)."""
    stats: dict[str, list[float]] = defaultdict(list)
    for row in tool_rows:
        if row["bucket"] != bucket:
            continue
        head = re.sub(r"\d+(\.\d+)?", "N", row.get("result_head") or "")[:70]
        stats[head].append(num(row["duration_s"]))
    if not stats:
        return
    total = sum(len(v) for v in stats.values())
    print(f"\n## {bucket} outcomes (first line of the result, top {top})")
    print(f"{'calls':>6s} {'share':>6s} {'total_min':>9s}  result")
    for head, values in sorted(stats.items(), key=lambda kv: -len(kv[1]))[:top]:
        print(
            f"{len(values):6d} {100 * len(values) / total:5.1f}% {sum(values) / 60:9.1f}  {head}"
        )


def print_builds(builds: list[dict[str, Any]], repo: str | None) -> None:
    """Build duration vs. LLM time inside it, per repo and Jenkins workflow."""
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in builds:
        if repo and row["repo"] != repo:
            continue
        groups[f"{row['repo']}:{row['jenkins_workflow']}"].append(row)
    if not groups:
        return
    print("\n## Jenkins builds: total duration vs. LLM session time inside")
    print(
        f"{'repo:workflow':40s} {'builds':>6s} {'median_min':>10s} {'hours':>6s}"
        f" {'llm%':>5s} {'outside%':>8s} {'no_llm':>6s}"
    )
    ordered = sorted(
        groups.items(), key=lambda kv: -sum(num(r["duration_s"]) for r in kv[1])
    )
    for key, rows in ordered:
        dur = [num(r["duration_s"]) for r in rows]
        total = sum(dur) or 1
        llm = sum(min(num(r["llm_wall_s"]), num(r["duration_s"])) for r in rows)
        no_llm = sum(1 for r in rows if num(r["llm_turns"]) == 0)
        print(
            f"{key[:40]:40s} {len(rows):6d} {statistics.median(dur) / 60:10.1f}"
            f" {total / 3600:6.1f} {100 * llm / total:5.0f} {100 - 100 * llm / total:8.0f}"
            f" {no_llm:6d}"
        )


def print_api(api_rows: list[dict[str, Any]]) -> None:
    """Section 4: API request latency and tokens."""
    if not api_rows:
        return
    ttft = [num(r["ttft_s"]) for r in api_rows]
    dur = [num(r["duration_s"]) for r in api_rows]
    out = [num(r["output_tokens"]) for r in api_rows]
    think = [num(r["thinking_tokens"]) for r in api_rows]
    ctx = [
        num(r["cache_read_tokens"])
        + num(r["cache_creation_tokens"])
        + num(r["input_tokens"])
        for r in api_rows
    ]
    gen = [d - t for d, t in zip(dur, ttft, strict=True)]
    tok_rate = sum(out) / (sum(gen) or 1)
    print("\n## API requests")
    print(f"requests: {len(api_rows)}   total request time: {sum(dur) / 3600:.1f} h")
    print(
        f"time to first output  median {statistics.median(ttft):.1f}s  p90 {pct(ttft, 0.9):.1f}s"
    )
    print(
        f"request duration      median {statistics.median(dur):.1f}s  p90 {pct(dur, 0.9):.1f}s"
    )
    print(
        f"output tokens/request median {statistics.median(out):.0f}  (thinking median {statistics.median(think):.0f})"
    )
    print(
        f"context tokens/request median {statistics.median(ctx):.0f}  p90 {pct(ctx, 0.9):.0f}"
    )
    print(f"output rate ~{tok_rate:.0f} tokens/s over generation time")
    # TTFT vs context size
    bands = [(0, 50e3), (50e3, 100e3), (100e3, 200e3), (200e3, 1e9)]
    print("TTFT by context size:")
    for lo, hi in bands:
        vals = [t for t, c in zip(ttft, ctx, strict=True) if lo <= c < hi]
        if vals:
            print(
                f"  {int(lo / 1000):4d}k-{'' if hi > 1e8 else int(hi / 1000)}k: n={len(vals):5d} median {statistics.median(vals):5.1f}s p90 {pct(vals, 0.9):5.1f}s"
            )


def main(argv: list[str] | None = None) -> int:
    """CLI entry point.

    Args:
        argv: Arguments (default: ``sys.argv[1:]``).

    Returns:
        Exit code.
    """
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--input", default=".ml_flow_analysis")
    parser.add_argument(
        "--group-by",
        choices=["step", "workflow", "issue", "day", "repo", "repo-workflow"],
        default="step",
    )
    parser.add_argument("--workflow", help="only this workflow (e.g. implement)")
    parser.add_argument("--repo", help="only this repo (inferred, e.g. mcp_coder)")
    parser.add_argument(
        "--include-interactive",
        action="store_true",
        help="keep interactive/verify/other turns",
    )
    parser.add_argument(
        "--detail",
        action="store_true",
        help="tool table per tool name instead of bucket",
    )
    parser.add_argument(
        "--slowest", type=int, default=10, help="list the N slowest turns"
    )
    parser.add_argument(
        "--args-for",
        nargs="*",
        default=["pytest"],
        help="buckets to group by call arguments",
    )
    parser.add_argument("--args-top", type=int, default=15)
    parser.add_argument(
        "--outcomes",
        nargs="*",
        default=[],
        help="buckets to group by result (e.g. pylint pytest mypy)",
    )
    args = parser.parse_args(argv)

    base = Path(args.input)
    turns = read_csv(base / "llm_timing_turns.csv")
    tools = read_csv(base / "llm_timing_tools.csv")
    api = read_csv(base / "llm_timing_api.csv")
    if not turns:
        return 1

    def keep(row: dict[str, Any]) -> bool:
        if args.workflow and row["workflow"] != args.workflow:
            return False
        if args.repo and row.get("repo") != args.repo:
            return False
        return args.include_interactive or row["workflow"] not in (
            "interactive",
            "verify",
            "other",
        )

    turns, tools, api = (
        [r for r in turns if keep(r)],
        [r for r in tools if keep(r)],
        [r for r in api if keep(r)],
    )
    days = sorted({r["start"][:10] for r in turns})
    print(
        f"{len(turns)} turns, {len(api)} API requests, {len(tools)} tool calls, {days[0] if days else ''} .. {days[-1] if days else ''}"
    )

    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in turns:
        groups[group_key(row, args.group_by)].append(row)

    print_wall(groups)
    print_breakdown(groups)
    print_tools(tools, "tool" if args.detail else "bucket")
    print_queue(turns, tools)
    for bucket in args.args_for:
        print_check_args(tools, bucket, args.args_top)
    if "pytest" in args.args_for:
        print_pytest_split(turns, tools)
    for bucket in args.outcomes:
        print_outcomes(tools, bucket, args.args_top)
    print_api(api)
    if (base / "llm_timing_builds.csv").is_file():
        print_builds(read_csv(base / "llm_timing_builds.csv"), args.repo)

    if args.slowest:
        print(f"\n## {args.slowest} slowest turns")
        for row in sorted(turns, key=lambda r: -num(r["wall_s"]))[: args.slowest]:
            top = sorted(bucket_seconds(row).items(), key=lambda kv: -kv[1])[:3]
            parts = ", ".join(f"{k} {v / 60:.0f}m" for k, v in top)
            print(
                f"  {num(row['wall_s']) / 60:6.1f} min  {row['start']}  #{row['issue'] or '-':5s} "
                f"{row['workflow']}/{row['step']:18s} {parts}  ({row['session_id'][:8]})"
            )
    return 0


if __name__ == "__main__":
    sys.exit(main())
