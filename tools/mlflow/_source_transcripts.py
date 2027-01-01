"""Interactive source: tool-use events from Claude Code transcripts.

Reads Claude Code's own session logs under
``~/.claude/projects/<sanitised-project>/*.jsonl`` (one file per session; *not*
MLflow). ``Bash`` and native tools are exposed and the human approves/rejects,
so this reader emits one event per tool-use call with an ``outcome`` and a
``was_allowlisted`` flag matched against ``.claude/settings*.json``.
"""

import argparse
import json
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

sys.path.append(str(Path(__file__).resolve().parents[1]))
from _log_input import (  # type: ignore[import-not-found]  # noqa: E402
    Skipped,
    json_objects,
    read_text,
)
from _permission_common import (  # type: ignore[import-not-found]
    analyze_followup,
    bash_verb,
    mcp_server,
    result_text,
    tool_category,
)

REJECTION_MARKER = "doesn't want to proceed with this tool use"


def sanitize_project_dir(path: Path) -> str:
    r"""Turn a working directory into Claude Code's transcript-folder name.

    Claude replaces every non-alphanumeric char with '-', e.g.
    ``C:\Users\Marcus\...\mcp_coder`` -> ``C--Users-Marcus-...-mcp-coder``.
    """
    return re.sub(r"[^A-Za-z0-9]", "-", str(path))


def default_transcript_dir(project_dir: Path) -> Path:
    """Locate the transcript folder for a project under ~/.claude/projects/."""
    return Path.home() / ".claude" / "projects" / sanitize_project_dir(project_dir)


def load_allowlist(project_dir: Path, skipped: Skipped) -> dict[str, Any]:
    """Parse .claude/settings*.json permissions.allow into mcp + bash rules.

    Returns ``{"mcp": set[str], "bash_prefixes": list[str], "bash_exact": set[str]}``.
    Bash entries look like ``Bash(git rebase:*)`` (prefix) or ``Bash(exact cmd)``.
    """
    mcp: set[str] = set()
    bash_prefixes: list[str] = []
    bash_exact: set[str] = set()
    for name in ("settings.json", "settings.local.json"):
        path = project_dir / ".claude" / name
        if not path.exists():
            continue
        text = read_text(path, skipped)
        if text is None:
            continue
        try:
            data = json.loads(text)
        except ValueError as exc:
            # The type only: the message can quote the file's content.
            skipped.add(type(exc).__name__, path, kind="file")
            continue
        if not isinstance(data, dict):
            skipped.add("not a JSON object", path, kind="file")
            continue
        permissions = data.get("permissions") or {}
        if not isinstance(permissions, dict):
            skipped.add("unexpected shape", path, kind="file")
            continue
        entries = permissions.get("allow") or []
        if not isinstance(entries, list):
            skipped.add("unexpected shape", path, kind="file")
            continue
        for entry in entries:
            if not isinstance(entry, str):
                continue
            if entry.startswith("mcp__"):
                mcp.add(entry)
            elif entry.startswith("Bash(") and entry.endswith(")"):
                inner = entry[5:-1].strip()
                if inner.endswith(":*"):
                    bash_prefixes.append(inner[:-2].strip())
                else:
                    bash_exact.add(inner)
    return {"mcp": mcp, "bash_prefixes": bash_prefixes, "bash_exact": bash_exact}


def bash_matches(command: str, allow: dict[str, Any]) -> bool:
    """Approximate Claude's Bash allow-matching (prefix / exact) on a command.

    Note: checks the whole command string; it does not split on ``&&``/``|`` the
    way Claude Code does, so treat as a close estimate.
    """
    command = command.strip()
    if command in allow["bash_exact"]:
        return True
    return any(command.startswith(p) for p in allow["bash_prefixes"] if p)


def was_allowlisted(
    tool_name: str, tool_input: dict[str, Any], allow: dict[str, Any]
) -> bool | None:
    """Whether a call was pre-authorised. None when it can't be determined."""
    if tool_name.startswith("mcp__"):
        return tool_name in allow["mcp"]
    if tool_name == "Bash":
        return bash_matches(str(tool_input.get("command", "")), allow)
    return None


def classify_outcome(result: dict[str, Any] | None) -> str:
    """Executed / denied_by_user / interrupted / error / no_result."""
    if result is None:
        return "no_result"
    if REJECTION_MARKER in result.get("text", ""):
        return "denied_by_user"
    if result.get("interrupted"):
        return "interrupted"
    if result.get("is_error"):
        return "error"
    return "executed"


def result_size(content: Any) -> tuple[int, str]:
    """Characters and format of a raw tool_result content field.

    Strings count in full; lists count only the string ``text`` of ``text``
    blocks, other blocks (images, tool references) count as 0. The format is
    ``string``, ``list:<sorted block types>``, ``empty`` or ``other``.
    """
    if content is None or content == []:
        return 0, "empty"
    if isinstance(content, str):
        return len(content), "string"
    if isinstance(content, list):
        # A block without a string type still shows up in the format.
        types = {
            b["type"]
            if isinstance(b, dict) and isinstance(b.get("type"), str)
            else "unknown"
            for b in content
        }
        chars = sum(
            len(b["text"])
            for b in content
            if isinstance(b, dict)
            and b.get("type") == "text"
            and isinstance(b.get("text"), str)
        )
        return chars, "list:" + ",".join(sorted(types))
    return 0, "other"


def load_jsonl(path: Path, skipped: Skipped) -> list[dict[str, Any]]:
    """Read a transcript file into a list of JSON objects.

    An unreadable file and unusable lines are recorded in ``skipped``.
    """
    text = read_text(path, skipped)
    if text is None:
        return []
    return list(json_objects(text, path, skipped))


def index_transcript(
    lines: list[dict[str, Any]],
) -> tuple[
    list[tuple[str, str, dict[str, Any], dict[str, Any]]], dict[str, dict[str, Any]]
]:
    """Return ordered tool-use calls (id, name, input, envelope) and a result map."""
    calls: list[tuple[str, str, dict[str, Any], dict[str, Any]]] = []
    results: dict[str, dict[str, Any]] = {}
    for line in lines:
        ltype = line.get("type")
        msg = line.get("message", {})
        content = msg.get("content", []) if isinstance(msg, dict) else []
        if ltype == "assistant" and isinstance(content, list):
            env = {
                "timestamp": line.get("timestamp", ""),
                "branch": line.get("gitBranch", ""),
                "version": line.get("version", ""),
                "cwd": line.get("cwd", ""),
                "session_id": line.get("sessionId", ""),
            }
            for b in content:
                if isinstance(b, dict) and b.get("type") == "tool_use":
                    calls.append(
                        (b.get("id", ""), b.get("name", ""), b.get("input", {}), env)
                    )
        elif ltype == "user" and isinstance(content, list):
            for b in content:
                if isinstance(b, dict) and b.get("type") == "tool_result":
                    tur = line.get("toolUseResult")
                    interrupted = bool(isinstance(tur, dict) and tur.get("interrupted"))
                    chars, fmt = result_size(b.get("content"))
                    results[b.get("tool_use_id", "")] = {
                        "is_error": bool(b.get("is_error")),
                        "text": result_text(b.get("content")),
                        "interrupted": interrupted,
                        "chars": chars,
                        "format": fmt,
                    }
    return calls, results


def extract_session_events(
    path: Path, allow: dict[str, Any], skipped: Skipped
) -> list[dict[str, Any]]:
    """Build one event per tool-use call in an interactive transcript file."""
    calls, results = index_transcript(load_jsonl(path, skipped))
    calls3 = [(c[0], c[1], c[2]) for c in calls]
    events: list[dict[str, Any]] = []
    for call_id, name, inp, env in calls:
        if not name:
            continue
        result = results.get(call_id)
        followup = analyze_followup(call_id, name, inp, calls3, results)
        ts = env.get("timestamp", "")
        try:
            dt: datetime | None = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        except ValueError:
            dt = None
        events.append(
            {
                "source": "interactive",
                "session_id": env.get("session_id") or path.stem,
                "run_id": env.get("session_id") or path.stem,
                "date": dt.strftime("%Y-%m-%d") if dt else "",
                "time": dt.strftime("%H:%M:%S") if dt else "",
                "hour": dt.hour if dt else None,
                "start_time": ts,
                "branch_name": env.get("branch") or "(none)",
                "claude_code_version": env.get("version"),
                "working_directory": env.get("cwd"),
                "tool_name": name,
                "mcp_server": mcp_server(name),
                "tool_category": tool_category(name),
                "bash_verb": bash_verb(name, inp),
                "tool_input": inp,
                "tool_use_id": call_id,
                "outcome": classify_outcome(result),
                "was_available": None,
                "was_allowlisted": was_allowlisted(name, inp, allow),
                "retry_count": 1,
                "result_is_error": result.get("is_error") if result else None,
                "result_chars": result["chars"] if result else None,
                "result_format": result["format"] if result else None,
                "user_reply": (result.get("text", "") if result else "")[:300],
                "followup_action": followup["followup_action"],
                "next_tool": followup["next_tool"],
                "eventually_succeeded": followup["eventually_succeeded"],
            }
        )
    return events


def collect_interactive(args: argparse.Namespace) -> list[dict[str, Any]]:
    """Scan interactive transcripts and return tool-use events."""
    project_dir = Path(args.project_dir).resolve()
    tdir = (
        Path(args.transcripts_dir)
        if args.transcripts_dir
        else default_transcript_dir(project_dir)
    )
    if not tdir.exists():
        print(f"Error: transcript folder not found at {tdir}")
        return []
    events: list[dict[str, Any]] = []
    with Skipped() as skipped:
        allow = load_allowlist(project_dir, skipped)
        print(f"Transcripts: {tdir}")
        print(
            f"Allow rules: {len(allow['mcp'])} mcp tools, "
            f"{len(allow['bash_prefixes']) + len(allow['bash_exact'])} bash patterns"
        )
        files = sorted(tdir.glob("*.jsonl"))
        print(f"Scanning {len(files)} sessions...")
        for path in files:
            events.extend(extract_session_events(path, allow, skipped))
    return events


def _pct(values: list[int], q: float) -> int:
    """q-quantile: sorted value at int(q * n), capped at the last one.

    Same rule as ``pct`` in tools/workflow_timing/analyze_llm_timing.py, so
    both tools report comparable percentiles. Callers pass non-empty lists.
    """
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(q * len(ordered)))]


def _print_result_sizes(events: list[dict[str, Any]]) -> None:
    """Per-tool result-size table (top 15 by total) and a per-format count line."""
    # `is not None`, not truthiness: 0-character results are real results.
    sized = [e for e in events if e.get("result_chars") is not None]
    print("\nResult size by tool (chars, top 15 by total):")
    if not sized:
        print("  (none)")
        return
    by_tool: dict[str, list[int]] = {}
    for e in sized:
        by_tool.setdefault(str(e["tool_name"]), []).append(int(e["result_chars"]))
    ranked = sorted(by_tool.items(), key=lambda kv: (-sum(kv[1]), kv[0]))[:15]
    print(
        f"  {'tool':<45} {'calls':>6} {'total':>10} {'median':>8} {'p90':>8} {'max':>8}"
    )
    for tool, values in ranked:
        print(
            f"  {tool:<45} {len(values):6d} {sum(values):10d} "
            f"{_pct(values, 0.5):8d} {_pct(values, 0.9):8d} {max(values):8d}"
        )
    formats = Counter(e["result_format"] for e in sized)
    print("  Formats: " + ", ".join(f"{c} {fmt}" for fmt, c in formats.most_common()))


def print_summary_interactive(events: list[dict[str, Any]]) -> None:
    """Interactive summary: outcomes, bash usage, rejections, approval candidates."""
    if not events:
        print("\nNo interactive tool events found.")
        return
    sessions = {e["session_id"] for e in events}
    by_outcome = Counter(e["outcome"] for e in events)
    denied = [e for e in events if e["outcome"] == "denied_by_user"]
    executed = [e for e in events if e["outcome"] == "executed"]

    def _label(e: dict[str, Any]) -> str:
        if e["tool_name"] == "Bash":
            return f"Bash:{e['bash_verb'] or '?'}"
        return str(e["tool_name"])

    approval_candidates = Counter(
        _label(e) for e in executed if e["was_allowlisted"] is False
    )
    bash = [e for e in events if e["tool_name"] == "Bash"]

    print("\n" + "=" * 60)
    print(f"INTERACTIVE: {len(events)} tool calls across {len(sessions)} sessions")
    print("=" * 60)
    print("\nOutcome:")
    for o, c in by_outcome.most_common():
        print(f"  {c:6d}  {o}")
    print(f"\nBash calls: {len(bash)}  (by verb)")
    for v, c in Counter(e["bash_verb"] for e in bash).most_common(12):
        print(f"  {c:6d}  {v or '(empty)'}")
    print(f"\nUser-rejected calls: {len(denied)}  (by tool)")
    for t, c in Counter(e["tool_name"] for e in denied).most_common(12):
        print(f"  {c:6d}  {t}")
    print("\nExecuted but NOT allow-listed (≈ manually approved), by tool:")
    if approval_candidates:
        for t, c in approval_candidates.most_common(15):
            print(f"  {c:6d}  {t}")
    else:
        print("  (none — every executed mcp tool was on the allow-list)")
    _print_result_sizes(events)
