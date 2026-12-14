"""Shared reader for MLflow runs: DB path, run lookup, steps and message sources.

Every step comes back as a ``StepRecord`` holding one Claude-style message
list, whichever source it came from. Sources are checked in this order; the
first that yields messages is ``found``, later ones that exist are
``also present``:

1. ``raw_response["messages"]`` (Claude shape) — runs logged before #1014.
2. The NDJSON file at ``raw_response["stream_file"]`` (Claude shape). A system
   init message is synthesised from ``raw_response["system"]`` when the file
   has none.
3. ``raw_response["tool_trace"]``, turned into ``tool_use`` / ``tool_result``
   messages.

``step_N_tool_trace.json`` is not a source: it duplicates the inline
``tool_trace``.

Each source gets exactly one status — ``found``, ``also present``,
``missing``, ``empty`` or ``unsupported shape (<kind>)`` — so an empty result
always says why it is empty.
"""

import json
import re
import sqlite3
from collections import Counter
from pathlib import Path
from typing import Any, TypedDict
from urllib.parse import unquote, urlparse

from _mlflow_trace import (  # type: ignore[import-not-found]
    detect_shape,
    has_init,
    init_message,
    trace_to_messages,
)

from mcp_coder.utils.user_app_data import get_user_app_data_dir

SOURCE_ORDER = ("messages", "stream_file", "tool_trace")
_STATUS_ORDER = ("found", "also present", "missing", "empty")
_STEP_FILE = re.compile(r"^step_(\d+)_(?:prompt\.txt|conversation\.json)$")
_DRIVE_PATH = re.compile(r"^/[A-Za-z]:")

CONVERSATION_MISSING = "conversation artifact missing (step failed?)"
CONVERSATION_UNREADABLE = "conversation artifact unreadable"
RELATIVE_NOT_RESOLVED = "relative path, not resolved"


class SourceStatus(TypedDict):
    """The outcome of checking one message source of a step."""

    source: str
    status: str
    detail: str
    unpaired: int


class StepRecord(TypedDict):
    """One step's prompt, response, params and Claude-style messages."""

    step: int
    prompt: str | None
    response: str | None
    conversation_error: str | None
    params: dict[str, Any]
    source: str | None
    messages: list[dict[str, Any]]
    sources: list[SourceStatus]
    tool_trace: list[dict[str, Any]]


def get_mlflow_db_path() -> Path:
    """Get the MLflow database path from config or default location.

    Returns:
        The ``sqlite:///`` path from the mcp_coder ``config.toml``, or
        ``~/mlflow_data/mlflow.db``.
    """
    config_path = get_user_app_data_dir("mcp_coder") / "config.toml"
    if config_path.exists():
        config_text = config_path.read_text(encoding="utf-8")
        match = re.search(r'tracking_uri\s*=\s*"sqlite:///([^"]+)"', config_text)
        if match:
            db_path = match.group(1)
            if db_path.startswith("~/"):
                db_path = str(Path.home() / db_path[2:])
            return Path(db_path)
    return Path.home() / "mlflow_data" / "mlflow.db"


def artifact_dir(artifact_uri: str) -> tuple[Path | None, str | None]:
    """Resolve a run's artifact URI to a local directory.

    Args:
        artifact_uri: A ``file:`` URI or a scheme-less local path
            (``C:/...`` counts as scheme-less).

    Returns:
        ``(directory, None)``, or ``(None, problem)`` when the scheme is not
        local or the directory does not exist.
    """
    parsed = urlparse(artifact_uri)
    scheme = parsed.scheme
    if scheme == "file":
        path = unquote(parsed.path)
        if _DRIVE_PATH.match(path):
            path = path[1:]
    elif scheme == "" or (len(scheme) == 1 and scheme.isalpha()):
        path = artifact_uri
    else:
        return None, f"unsupported artifact URI ({scheme})"
    directory = Path(path)
    if directory.is_dir():
        return directory, None
    return None, "artifact directory missing"


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def find_run(
    conn: sqlite3.Connection, prefix: str
) -> tuple[dict[str, Any] | None, str | None]:
    """Find the one active run whose id starts with ``prefix``.

    Args:
        conn: An open MLflow DB connection.
        prefix: A full run id or a prefix of one.

    Returns:
        ``(run, None)`` for exactly one active match, else ``(None, problem)``
        naming the ambiguous, deleted-only or missing match.
    """
    cursor = conn.execute(
        """
        SELECT r.run_uuid, r.name, r.start_time, r.end_time, r.artifact_uri,
               r.status, e.name, r.lifecycle_stage
        FROM runs r
        JOIN experiments e ON r.experiment_id = e.experiment_id
        WHERE r.run_uuid LIKE ? ESCAPE '\\'
        ORDER BY r.start_time DESC
        """,
        (_escape_like(prefix) + "%",),
    )
    runs = [
        {
            "run_id": row[0],
            "name": row[1],
            "start_time": row[2],
            "end_time": row[3],
            "artifact_uri": row[4],
            "status": row[5],
            "experiment_name": row[6],
            "lifecycle_stage": row[7],
        }
        for row in cursor.fetchall()
    ]
    active = [r for r in runs if r["lifecycle_stage"] == "active"]
    if len(active) == 1:
        return active[0], None
    if len(active) > 1:
        ids = ", ".join(str(r["run_id"]) for r in active)
        return None, f"ambiguous prefix '{prefix}' matches: {ids}"
    if runs:
        ids = ", ".join(str(r["run_id"]) for r in runs)
        return None, f"prefix '{prefix}' matches only deleted runs: {ids}"
    return None, f"No run found matching '{prefix}'"


def read_ndjson(path: Path) -> list[dict[str, Any]] | None:
    """Read an NDJSON file, skipping blank, invalid and non-object lines.

    Args:
        path: The file.

    Returns:
        The parsed objects, or None when the file does not exist or cannot
        be read. Invalid UTF-8 (e.g. a truncated tail) is replaced, not
        raised.
    """
    if not path.is_file():
        return None
    try:
        text = path.read_bytes().decode("utf-8", errors="replace")
    except OSError:
        return None
    items: list[dict[str, Any]] = []
    for line in text.splitlines():
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            items.append(value)
    return items


def _status(
    source: str, status: str, detail: str = "", unpaired: int = 0
) -> SourceStatus:
    return {"source": source, "status": status, "detail": detail, "unpaired": unpaired}


def _unsupported(kind: str) -> str:
    return f"unsupported shape ({kind})"


def _list_shape(value: Any) -> str:
    return str(detect_shape(value)) if isinstance(value, list) else "unknown"


def _stream_file_source(
    raw: dict[str, Any], found: bool
) -> tuple[SourceStatus, list[dict[str, Any]] | None]:
    """Check ``raw["stream_file"]``; return its status and messages if found."""
    value = raw.get("stream_file")
    if not isinstance(value, str) or not value:
        return _status("stream_file", "missing"), None
    path = Path(value)
    if not path.is_absolute():
        return _status("stream_file", "missing", RELATIVE_NOT_RESOLVED), None
    if not path.is_file():
        return _status("stream_file", "missing", value), None
    if found:
        return _status("stream_file", "also present", value), None
    items = read_ndjson(path)
    if items is None:
        return _status("stream_file", "missing", value), None
    shape = _list_shape(items)
    if shape == "claude":
        messages = list(items)
        if not has_init(messages):
            init = init_message(raw.get("system"))
            if init is not None:
                messages.insert(0, init)
        return _status("stream_file", "found", value), messages
    if shape == "empty":
        return _status("stream_file", "empty", value), None
    return _status("stream_file", _unsupported(shape), value), None


def _tool_trace_source(
    raw: dict[str, Any], found: bool, step: int
) -> tuple[SourceStatus, list[dict[str, Any]] | None]:
    """Check ``raw["tool_trace"]``; return its status and messages if found."""
    trace = raw.get("tool_trace")
    if trace is None:
        return _status("tool_trace", "missing"), None
    if found:
        return _status("tool_trace", "also present"), None
    if not isinstance(trace, list):
        return _status("tool_trace", _unsupported("unknown")), None
    if not trace:
        return _status("tool_trace", "empty"), None
    messages, unpaired = trace_to_messages(trace, step)
    if messages or unpaired > 0:
        return _status("tool_trace", "found", unpaired=int(unpaired)), list(messages)
    return _status("tool_trace", _unsupported("unknown")), None


def _sources(
    raw: Any, step: int
) -> tuple[str | None, list[dict[str, Any]], list[SourceStatus]]:
    """Check all sources of one ``raw_response`` in order.

    Returns:
        The found source's name (or None), its messages, and every status.
    """
    raw_dict: dict[str, Any] = raw if isinstance(raw, dict) else {}
    source: str | None = None
    messages: list[dict[str, Any]] = []
    statuses: list[SourceStatus] = []

    if "messages" not in raw_dict or raw_dict["messages"] is None:
        statuses.append(_status("messages", "missing"))
    else:
        logged = raw_dict["messages"]
        shape = _list_shape(logged)
        if shape == "claude":
            statuses.append(_status("messages", "found"))
            source, messages = "messages", list(logged)
        elif shape == "empty":
            statuses.append(_status("messages", "empty"))
        else:
            statuses.append(_status("messages", _unsupported(shape)))

    stream_status, stream_messages = _stream_file_source(raw_dict, source is not None)
    statuses.append(stream_status)
    if stream_messages is not None:
        source, messages = "stream_file", stream_messages

    trace_status, trace_messages = _tool_trace_source(
        raw_dict, source is not None, step
    )
    statuses.append(trace_status)
    if trace_messages is not None:
        source, messages = "tool_trace", trace_messages

    return source, messages, statuses


def _read_text(path: Path) -> str | None:
    if not path.is_file():
        return None
    try:
        return path.read_bytes().decode("utf-8", errors="replace")
    except OSError:
        return None


def _read_json_object(path: Path) -> dict[str, Any] | None:
    text = _read_text(path)
    if text is None:
        return None
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, dict) else None


def _record(
    step: int, prompt: str | None, params: dict[str, Any], conv_file: Path
) -> StepRecord:
    record: StepRecord = {
        "step": step,
        "prompt": prompt,
        "response": None,
        "conversation_error": None,
        "params": params,
        "source": None,
        "messages": [],
        "sources": [],
        "tool_trace": [],
    }
    if not conv_file.is_file():
        record["conversation_error"] = CONVERSATION_MISSING
        return record
    conversation = _read_json_object(conv_file)
    if conversation is None:
        record["conversation_error"] = CONVERSATION_UNREADABLE
        return record
    response_data = conversation.get("response_data")
    if not isinstance(response_data, dict):
        response_data = {}
    text = response_data.get("text")
    record["response"] = text if isinstance(text, str) else None
    raw = response_data.get("raw_response")
    trace = raw.get("tool_trace") if isinstance(raw, dict) else None
    if isinstance(trace, list):
        record["tool_trace"] = [e for e in trace if isinstance(e, dict)]
    source, messages, statuses = _sources(raw, step)
    record["source"] = source
    record["messages"] = messages
    record["sources"] = statuses
    return record


def read_step(conv_dir: Path, step: int) -> StepRecord:
    """Read one step's prompt, params and conversation from ``conv_dir``.

    Args:
        conv_dir: The run's ``conversation_data`` directory.
        step: The step number.

    Returns:
        The step record; ``conversation_error`` says why there is no
        conversation.
    """
    prompt = _read_text(conv_dir / f"step_{step}_prompt.txt")
    params = _read_json_object(conv_dir / f"step_{step}_all_params.json") or {}
    return _record(step, prompt, params, conv_dir / f"step_{step}_conversation.json")


def read_run_steps(artifact_uri: str) -> tuple[list[StepRecord], str | None]:
    """Read every step of a run, numerically ordered.

    Falls back to the legacy single ``conversation_data/conversation.json``
    (step 0) when there are no step-prefixed artifacts.

    Args:
        artifact_uri: The run's artifact URI.

    Returns:
        ``(records, None)``, or ``([], problem)`` when the artifact directory
        cannot be used or holds no conversation artifacts.
    """
    base, problem = artifact_dir(artifact_uri)
    if base is None:
        return [], problem or "artifact directory missing"
    conv = base / "conversation_data"
    steps: set[int] = set()
    if conv.is_dir():
        for entry in conv.iterdir():
            match = _STEP_FILE.match(entry.name)
            if match:
                steps.add(int(match.group(1)))
    if steps:
        return [read_step(conv, n) for n in sorted(steps)], None
    legacy = conv / "conversation.json"
    if legacy.is_file():
        data = _read_json_object(legacy) or {}
        prompt = data.get("prompt")
        return [
            _record(0, prompt if isinstance(prompt, str) else None, {}, legacy)
        ], None
    return [], "no conversation artifacts"


def _plural(count: int, word: str) -> str:
    return f"{count} {word}" if count == 1 else f"{count} {word}s"


def format_source(status: SourceStatus) -> str:
    """Format one source status as an indented line.

    Args:
        status: The source status.

    Returns:
        E.g. ``"  tool_trace: found, 2 unpaired results"``.
    """
    line = f"  {status['source']}: {status['status']}"
    if status["detail"]:
        line += f" ({status['detail']})"
    if status["unpaired"]:
        line += f", {_plural(status['unpaired'], 'unpaired result')}"
    return line


def format_sources(record: StepRecord) -> list[str]:
    """Format a step's prompt/conversation problems and source statuses.

    Args:
        record: The step record.

    Returns:
        Indented lines, one per problem and one per checked source.
    """
    lines: list[str] = []
    if record["prompt"] is None:
        lines.append("  prompt: missing")
    if record["conversation_error"]:
        lines.append(f"  {record['conversation_error']}")
    lines.extend(format_source(s) for s in record["sources"])
    return lines


def _status_key(item: tuple[tuple[str, str], int]) -> tuple[int, int, str]:
    (source, status), _ = item
    source_rank = SOURCE_ORDER.index(source) if source in SOURCE_ORDER else 99
    status_rank = (
        _STATUS_ORDER.index(status) if status in _STATUS_ORDER else len(_STATUS_ORDER)
    )
    return source_rank, status_rank, status


def source_summary(records: list[StepRecord], run_problems: list[str]) -> list[str]:
    """Summarise source statuses and problems over many steps and runs.

    Args:
        records: Step records from every scanned run.
        run_problems: One entry per run that yielded no steps.

    Returns:
        A ``"Sources over N steps: ..."`` line, then one indented line per
        distinct run problem and per step problem, with counts.
    """
    counts: Counter[tuple[str, str]] = Counter(
        (s["source"], s["status"]) for r in records for s in r["sources"]
    )
    parts = [
        f"{source} {status} {count}"
        for (source, status), count in sorted(counts.items(), key=_status_key)
    ]
    unpaired = sum(s["unpaired"] for r in records for s in r["sources"])
    if unpaired:
        parts.append(f"tool_trace unpaired results {unpaired}")
    lines = [
        f"Sources over {_plural(len(records), 'step')}: "
        + (", ".join(parts) if parts else "none")
    ]
    for problem, count in Counter(run_problems).most_common():
        lines.append(f"  {problem}: {_plural(count, 'run')}")
    step_problems: Counter[str] = Counter()
    for record in records:
        if record["prompt"] is None:
            step_problems["prompt missing"] += 1
        if record["conversation_error"]:
            step_problems[record["conversation_error"]] += 1
    for problem, count in step_problems.most_common():
        lines.append(f"  {problem}: {_plural(count, 'step')}")
    return lines
