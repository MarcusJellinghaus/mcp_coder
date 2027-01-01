"""Extract per-prompt wall-time breakdowns from Claude Code transcripts.

MLflow artifacts carry no per-event timestamps, so this reads Claude Code's own
transcripts (``~/.claude/projects/<sanitised cwd>/<session>.jsonl``). Headless
workflow runs write them too; Jenkins executors show up as
``C--Jenkins-workspace-...`` folders.

Each user prompt starts a *turn* (one ``prompt_llm`` call = one MLflow step).
The turn's timeline is rebuilt from:

- ``queue-operation`` -> prompt entry: CLI start-up (MCP servers, session load)
- ``api-request`` timestamp: request sent
- assistant block timestamps (block end) with ``thinkingDurationMs`` and
  ``toolInputStreamMs`` (block duration): thinking / text / tool-input
  generation; request start -> first block start is time-to-first-token
- ``tool_use`` block end -> ``tool_result`` timestamp: tool execution

Claude Code runs MCP calls without a read-only hint one at a time, so a call
issued while another runs waits for it. Its execution is taken to start at
``max(own tool_use end, previous tool_result)``; the wait is ``queued_s``.
Results that arrive out of issue order (real parallelism) are counted in
``out_of_order`` so the assumption can be checked.

Every second of the turn is attributed to exactly one label. Overlaps (tools
run while the model still streams later blocks) go to the tool; parallel
tools split the overlap evenly. Uncovered time is ``harness`` (Claude Code
between a tool result and the next request).

Outputs (default ``.ml_flow_analysis/``):

- ``llm_timing_turns.csv``  one row per turn, exclusive seconds per label
- ``llm_timing_api.csv``    one row per API request (latency, tokens)
- ``llm_timing_tools.csv``  one row per tool call (duration, bucket; pytest
  calls also test_paths and pytest_kind)

- ``llm_timing_builds.csv`` one row per Jenkins build (with ``--jenkins``)

Transcripts don't record the repository: Jenkins checks every repo out to the
same ``.../repo`` folder. ``--jenkins`` joins each turn to the executor build
whose display name (``<repo> - #<issue> - <workflow> - #<n>``) has the turn's
issue and whose run time contains the turn start. That fills ``repo``,
``build`` and ``jenkins_workflow``, and gives the build's total duration, so
the time outside the LLM session (mcp-coder, git, CI polling) becomes visible.

Usage::

    python tools/workflow_timing/extract_llm_timing.py --days 10 --jenkins
    python tools/workflow_timing/extract_llm_timing.py --days 3 --project-glob "*"
"""

import argparse
import contextlib
import csv
import json
import ntpath
import posixpath
import re
import sys
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _llm_timing_common import (  # type: ignore[import-not-found]  # noqa: E402
    classify_prompt,
    tool_bucket,
)

sys.path.append(str(Path(__file__).resolve().parents[1]))
from _log_input import (  # type: ignore[import-not-found]  # noqa: E402
    Skipped,
    json_objects,
    read_text,
)

DEFAULT_GLOB = "C--Jenkins-workspace-*"


def parse_ts(value: Any) -> float | None:
    """Parse an ISO timestamp (``...Z``) to epoch seconds."""
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def load_entries(path: Path, skipped: Skipped) -> list[dict[str, Any]]:
    """Read a transcript without its sidechain entries.

    What cannot be read is recorded in ``skipped``.
    """
    text = read_text(path, skipped)
    if text is None:
        return []
    return [o for o in json_objects(text, path, skipped) if not o.get("isSidechain")]


def _content(entry: dict[str, Any]) -> Any:
    message = entry.get("message")
    return message.get("content") if isinstance(message, dict) else None


def is_prompt(entry: dict[str, Any]) -> bool:
    """A user entry that is a new prompt (not a tool result / meta message)."""
    if entry.get("type") != "user" or entry.get("isMeta"):
        return False
    if entry.get("isCompactSummary"):
        return False
    content = _content(entry)
    if isinstance(content, str):
        return bool(content.strip())
    if isinstance(content, list):
        types = {b.get("type") for b in content if isinstance(b, dict)}
        return "tool_result" not in types and "text" in types
    return False


def prompt_text(entry: dict[str, Any]) -> str:
    """The prompt text of a prompt entry."""
    content = _content(entry)
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(
            b.get("text", "")
            for b in content
            if isinstance(b, dict) and b.get("type") == "text"
        )
    return ""


def split_turns(entries: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """Split a session into turns, each starting at its queue-op/prompt entry."""
    turns: list[list[dict[str, Any]]] = []
    pending: list[dict[str, Any]] = []  # queue-operations before the prompt
    current: list[dict[str, Any]] | None = None
    for entry in entries:
        if entry.get("type") == "queue-operation":
            pending.append(entry)
            continue
        if is_prompt(entry):
            current = pending + [entry]
            pending = []
            turns.append(current)
            continue
        if current is not None:
            current.extend(pending)
            pending = []
            current.append(entry)
    return turns


def exclusive_seconds(
    intervals: list[tuple[float, float, str]], start: float, end: float
) -> dict[str, float]:
    """Attribute each moment of [start, end] to one label.

    Tool labels (``tool:*``) win over LLM labels; concurrent labels of the
    same class share the moment evenly. Uncovered time is ``harness``.
    """
    points: list[tuple[float, int, str]] = []
    for raw_a, raw_b, label in intervals:
        a, b = max(raw_a, start), min(raw_b, end)
        if b > a:
            points.append((a, 1, label))
            points.append((b, -1, label))
    points.sort()
    result: dict[str, float] = defaultdict(float)
    active: dict[str, int] = defaultdict(int)
    cursor = start
    for t, delta, label in points:
        if t > cursor:
            _attribute(result, active, t - cursor)
            cursor = t
        active[label] += delta
    if end > cursor:
        _attribute(result, active, end - cursor)
    return dict(result)


def _attribute(result: dict[str, float], active: dict[str, int], dt: float) -> None:
    live = [k for k, n in active.items() if n > 0]
    tools = [k for k in live if k.startswith("tool:")]
    chosen = tools or live
    if not chosen:
        result["harness"] += dt
        return
    for label in chosen:
        result[label] += dt / len(chosen)


def analyse_turn(  # noqa: C901  # complexity baseline, #1894
    turn: list[dict[str, Any]], session: str, path: Path
) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]] | None:
    """Rebuild one turn's timeline.

    Returns:
        ``(turn_row, api_rows, tool_rows)``, or None when the prompt has no
        readable timestamp.
    """
    prompt_entry = next(e for e in turn if is_prompt(e))
    prompt_ts = parse_ts(prompt_entry.get("timestamp"))
    if prompt_ts is None:
        return None
    queue_ts: list[float] = []
    for e in turn:
        if e.get("type") == "queue-operation" and e.get("operation") == "enqueue":
            t = parse_ts(e.get("timestamp"))
            if t is not None and t <= prompt_ts:
                queue_ts.append(t)
    turn_start = min(queue_ts) if queue_ts else prompt_ts

    intervals: list[tuple[float, float, str]] = []
    if prompt_ts > turn_start:
        intervals.append((turn_start, prompt_ts, "cli_startup"))

    api_start: dict[str, float] = {}  # api-request id -> ts
    requests: dict[str, dict[str, Any]] = {}  # request key -> info
    request_order: list[str] = []
    # tool_use id -> (ts, name, input, issue order)
    tool_starts: dict[str, tuple[float, str, Any, int]] = {}
    tool_rows: list[dict[str, Any]] = []
    last_input_ts = prompt_ts
    last_result_ts = prompt_ts
    last_result_order = -1
    issued_count = 0
    out_of_order = 0
    turn_end = prompt_ts
    errors = 0

    for entry in turn:
        etype = entry.get("type")
        ts = parse_ts(entry.get("timestamp"))
        if etype == "api-request":
            if ts is not None:
                api_start[str(entry.get("id"))] = ts
                last_input_ts = ts
            continue
        if ts is None:
            continue
        if etype == "assistant":
            turn_end = max(turn_end, ts)
            message = entry.get("message") or {}
            key = str(
                entry.get("requestRef")
                or entry.get("requestId")
                or message.get("id")
                or ts
            )
            req = requests.get(key)
            if req is None:
                start = api_start.get(key, last_input_ts)
                req = {"start": start, "cursor": start, "first": None, "blocks": 0}
                requests[key] = req
                request_order.append(key)
            req["usage"] = message.get("usage") or {}
            req["model"] = message.get("model")
            req["end"] = ts
            for block in _content(entry) or []:
                if not isinstance(block, dict):
                    continue
                btype = block.get("type")
                if btype == "thinking":
                    dur = (entry.get("thinkingDurationMs") or 0) / 1000
                    label = "llm_thinking"
                elif btype == "tool_use":
                    dur = (entry.get("toolInputStreamMs") or 0) / 1000
                    label = "llm_toolinput:" + tool_bucket(str(block.get("name")))
                    tool_starts[str(block.get("id"))] = (
                        ts,
                        str(block.get("name")),
                        block.get("input"),
                        issued_count,
                    )
                    issued_count += 1
                else:
                    dur = 0.0
                    label = "llm_text"
                b_start = max(req["cursor"], ts - dur) if dur else req["cursor"]
                if b_start > req["cursor"]:
                    gap_label = "llm_ttft" if req["blocks"] == 0 else "llm_gap"
                    intervals.append((req["cursor"], b_start, gap_label))
                if req["first"] is None:
                    req["first"] = b_start
                intervals.append((b_start, ts, label))
                req["cursor"] = max(req["cursor"], ts)
                req["blocks"] += 1
        elif etype == "user":
            content = _content(entry)
            if not isinstance(content, list):
                continue
            for block in content:
                if not isinstance(block, dict) or block.get("type") != "tool_result":
                    continue
                turn_end = max(turn_end, ts)
                last_input_ts = max(last_input_ts, ts)
                tid = str(block.get("tool_use_id"))
                started = tool_starts.pop(tid, None)
                if started is None:
                    continue
                issued, name, tool_input, order = started
                if order < last_result_order:
                    out_of_order += 1
                last_result_order = max(last_result_order, order)
                t0 = min(max(issued, last_result_ts), ts)
                last_result_ts = max(last_result_ts, ts)
                bucket = tool_bucket(name)
                is_error = bool(block.get("is_error"))
                errors += int(is_error)
                intervals.append((t0, ts, "tool:" + bucket))
                tool_rows.append(
                    {
                        "session_id": session,
                        "tool": name,
                        "bucket": bucket,
                        "start": datetime.fromtimestamp(t0).isoformat(
                            timespec="seconds"
                        ),
                        "duration_s": round(ts - t0, 3),
                        "queued_s": round(t0 - issued, 3),
                        "is_error": is_error,
                        "args": _args_summary(bucket, tool_input),
                        **_pytest_columns(bucket, tool_input),
                        "result_head": _result_head(bucket, block.get("content")),
                    }
                )

    # Tool calls without a result (killed / timed out): run until turn end.
    for issued, name, _input, _order in tool_starts.values():
        t0 = max(issued, last_result_ts)
        intervals.append((t0, turn_end, "tool:" + tool_bucket(name)))

    workflow, step = classify_prompt(prompt_text(prompt_entry))
    seconds = exclusive_seconds(intervals, turn_start, turn_end)
    usage_tot: dict[str, int] = defaultdict(int)
    api_rows: list[dict[str, Any]] = []
    for key in request_order:
        req = requests[key]
        usage = req.get("usage") or {}
        out_details = usage.get("output_tokens_details") or {}
        row = {
            "session_id": session,
            "request": key,
            "model": req.get("model"),
            "start": datetime.fromtimestamp(req["start"]).isoformat(timespec="seconds"),
            "ttft_s": round((req["first"] or req["start"]) - req["start"], 3),
            "duration_s": round(req["end"] - req["start"], 3),
            "blocks": req["blocks"],
            "input_tokens": usage.get("input_tokens", 0),
            "cache_read_tokens": usage.get("cache_read_input_tokens", 0),
            "cache_creation_tokens": usage.get("cache_creation_input_tokens", 0),
            "output_tokens": usage.get("output_tokens", 0),
            "thinking_tokens": out_details.get("thinking_tokens", 0),
        }
        for k in (
            "input_tokens",
            "cache_read_tokens",
            "cache_creation_tokens",
            "output_tokens",
            "thinking_tokens",
        ):
            usage_tot[k] += int(row[k] or 0)
        api_rows.append(row)

    first = next((e for e in turn if e.get("gitBranch") or e.get("cwd")), {})
    branch = str(first.get("gitBranch") or "")
    issue = branch.split("-", 1)[0] if branch[:1].isdigit() else ""
    turn_row: dict[str, Any] = {
        "session_id": session,
        "transcript": str(path),
        "cwd": first.get("cwd"),
        "branch": branch,
        "issue": issue,
        "cc_version": first.get("version"),
        "workflow": workflow,
        "step": step,
        "start": datetime.fromtimestamp(turn_start).isoformat(timespec="seconds"),
        "wall_s": round(turn_end - turn_start, 3),
        "api_calls": len(api_rows),
        "tool_calls": len(tool_rows),
        "tool_errors": errors,
        "out_of_order": out_of_order,
        "queued_s": round(sum(r["queued_s"] for r in tool_rows), 3),
        **usage_tot,
    }
    for label, value in seconds.items():
        turn_row["t:" + label] = round(value, 3)
    for row in tool_rows + api_rows:
        row.update({"workflow": workflow, "step": step, "issue": issue})
    return turn_row, api_rows, tool_rows


_ARGS_BUCKETS = {"pytest", "pylint", "mypy", "ruff", "format", "other_checks", "bash"}


def _args_summary(bucket: str, tool_input: Any) -> str:
    """Compact arguments of check/bash calls (they explain slow runs)."""
    if bucket not in _ARGS_BUCKETS:
        return ""
    if isinstance(tool_input, str):
        return tool_input[:200]
    return json.dumps(tool_input, sort_keys=True, default=str)[:200]


# Options whose next token is a value, never a test path.
_VALUE_OPTIONS = frozenset(
    {
        "-m",
        "-k",
        "-p",
        "-o",
        "-c",
        "--deselect",
        "--ignore",
        "--ignore-glob",
        "--tach-base",
        "--rootdir",
        "--basetemp",
        "--cov",
    }
)


def _pytest_columns(bucket: str, tool_input: Any) -> dict[str, Any]:
    """``test_paths`` and ``pytest_kind`` of a pytest call; ``""`` for other buckets.

    Reads the full input, not the cut ``args``: a long ``-m`` filter pushes
    test paths past its 200 characters. A relative test path makes the call
    ``targeted`` (mcp-tools-py ignores absolute paths and runs the whole
    suite); otherwise a ``not ...`` marker filter without ``-k`` makes it
    ``unit_suite``; everything else is ``other``.
    """
    if bucket != "pytest":
        return {"test_paths": "", "pytest_kind": ""}
    params = tool_input if isinstance(tool_input, dict) else {}
    extra = params.get("extra_args")
    words = [str(t) for t in extra] if isinstance(extra, list) else []
    markers = params.get("markers")
    if isinstance(markers, list):
        filters = [str(m) for m in markers]
    elif isinstance(markers, str):
        filters = [markers]
    else:
        filters = []
    has_path = has_k = False
    it = iter(words)
    for word in it:
        if word in _VALUE_OPTIONS:
            value = next(it, "")
            if word == "-m":
                filters.append(value)
            elif word == "-k":
                has_k = True
        elif (
            not word.startswith("-")
            and ("/" in word or "\\" in word or "::" in word or word.endswith(".py"))
            and not (ntpath.isabs(word) or posixpath.isabs(word))
        ):
            has_path = True
    if has_path:
        kind = "targeted"
    elif has_k:
        kind = "other"
    elif any(re.search(r"\bnot\b", f) for f in filters):
        kind = "unit_suite"
    else:
        kind = "other"
    return {"test_paths": has_path, "pytest_kind": kind}


def _result_head(bucket: str, content: Any) -> str:
    """First 120 chars of a check/bash result (pass/fail, issue counts)."""
    if bucket not in _ARGS_BUCKETS:
        return ""
    if isinstance(content, list):
        content = " ".join(
            str(b.get("text", "")) for b in content if isinstance(b, dict)
        )
    text = str(content or "")
    if text.startswith('{"result":'):  # MCP structured reply
        with contextlib.suppress(json.JSONDecodeError, AttributeError):
            text = str(json.loads(text).get("result", text))
    return " ".join(text.split())[:120]


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    """Write rows with the union of their keys as header (stable order)."""
    header: list[str] = []
    for row in rows:
        for key in row:
            if key not in header:
                header.append(key)
    fixed = [h for h in header if not h.startswith("t:")]
    timed = sorted(h for h in header if h.startswith("t:"))
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fixed + timed, restval=0)
        writer.writeheader()
        writer.writerows(rows)


def main(argv: list[str] | None = None) -> int:
    """CLI entry point.

    Args:
        argv: Arguments (default: ``sys.argv[1:]``).

    Returns:
        Exit code.
    """
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--days", type=float, default=10, help="look-back (default 10)")
    parser.add_argument(
        "--project-glob",
        default=DEFAULT_GLOB,
        help=f"transcript folders under ~/.claude/projects (default {DEFAULT_GLOB!r})",
    )
    parser.add_argument(
        "--projects-root", default=str(Path.home() / ".claude" / "projects")
    )
    parser.add_argument("--output", default=".ml_flow_analysis")
    parser.add_argument(
        "--jenkins",
        action="store_true",
        help="join turns to executor builds (needs the Jenkins config of mcp-coder)",
    )
    parser.add_argument("--jenkins-job", help="job path (default: configured executor)")
    parser.add_argument(
        "--jenkins-limit",
        type=int,
        default=1000,
        help="newest builds to fetch (default 1000; ~1500+ times out)",
    )
    args = parser.parse_args(argv)

    root = Path(args.projects_root)
    cutoff = time.time() - args.days * 86400
    files = [
        f
        for d in root.glob(args.project_glob)
        if d.is_dir()
        for f in d.glob("*.jsonl")
        if f.stat().st_mtime >= cutoff
    ]
    print(f"Scanning {len(files)} transcripts under {root} ({args.project_glob})")
    turns_out: list[dict[str, Any]] = []
    api_out: list[dict[str, Any]] = []
    tools_out: list[dict[str, Any]] = []
    with Skipped() as skipped:
        for i, path in enumerate(sorted(files), 1):
            entries = load_entries(path, skipped)
            for n, turn in enumerate(split_turns(entries)):
                result = analyse_turn(turn, path.stem, path)
                if result is None:
                    skipped.add("no readable prompt timestamp", path, kind="turn")
                    continue
                turn_row, api_rows, tool_rows = result
                for row in [turn_row, *api_rows, *tool_rows]:
                    row["turn_id"] = f"{path.stem}#{n}"
                if datetime.fromisoformat(turn_row["start"]).timestamp() < cutoff:
                    continue
                turns_out.append(turn_row)
                api_out.extend(api_rows)
                tools_out.extend(tool_rows)
            if i % 200 == 0:
                print(f"  ...{i}/{len(files)} transcripts, {len(turns_out)} turns")

    _resolve_review_kind(turns_out)

    builds_out: list[dict[str, Any]] = []
    if args.jenkins:
        from _jenkins_join import (  # type: ignore[import-not-found]  # pylint: disable=import-outside-toplevel  # needs Jenkins config only with --jenkins
            fetch_builds,
            join_builds,
        )

        builds = fetch_builds(args.jenkins_job, cutoff, args.jenkins_limit)
        builds_out = join_builds(builds, turns_out)
        matched = sum(1 for t in turns_out if t.get("build"))
        print(
            f"Jenkins: {len(builds)} builds, {matched}/{len(turns_out)} turns matched"
        )
    by_turn = {t["turn_id"]: t for t in turns_out}
    for row in api_out + tools_out:  # inherit workflow and the Jenkins join
        owner = by_turn[row["turn_id"]]
        for key in ("workflow", "repo", "build"):
            row[key] = owner.get(key, "")

    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)
    write_csv(out / "llm_timing_turns.csv", turns_out)
    write_csv(out / "llm_timing_api.csv", api_out)
    write_csv(out / "llm_timing_tools.csv", tools_out)
    builds_csv = out / "llm_timing_builds.csv"
    if builds_out:
        write_csv(builds_csv, builds_out)
    elif builds_csv.exists():
        builds_csv.unlink()  # would describe an earlier extraction
    print(
        f"{len(turns_out)} turns, {len(api_out)} API requests, "
        f"{len(tools_out)} tool calls -> {out}/llm_timing_*.csv"
    )
    return 0


def _resolve_review_kind(turns: list[dict[str, Any]]) -> None:
    """Replace ``review_?`` with the reviewer workflow that ran last on the branch.

    Triage and fix prompts are shared by plan and implementation review; the
    reviewer prompt that preceded them on the branch tells which one ran.
    """
    last: dict[str, str] = {}
    by_session: dict[str, str] = {}
    for turn in sorted(turns, key=lambda r: r["start"]):
        if turn["workflow"] in ("review_plan", "review_impl"):
            last[turn["branch"]] = turn["workflow"]
            by_session[turn["session_id"]] = turn["workflow"]
        elif turn["workflow"] == "review_?":
            turn["workflow"] = by_session.get(turn["session_id"]) or last.get(
                turn["branch"], "review_unknown"
            )


if __name__ == "__main__":
    sys.exit(main())
