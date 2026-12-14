"""Shape detection and ``tool_trace`` → Claude-style messages (no I/O).

Shape detection looks at the shape of the entries, not at the provider that
wrote them: a list of ``{"type": "assistant"|"user", "message": {...}}`` is
Claude-shaped whoever logged it.

``trace_to_messages`` turns a ``raw_response["tool_trace"]`` into
``assistant`` ``tool_use`` and ``user`` ``tool_result`` messages, so callers
can walk every source with the same message-walking code. Pairing a result
with its call copies the semantics of ``stream_renderer.pop_pending_tool``
(a supplied ``tool_run_id`` is strict, name FIFO only without one), with a
``tool_use_id`` step added in front. ``tool_call_id`` is never used for
pairing: langchain reuses it across unrelated events.

``tool_timings`` uses the same pairing to give each streamed call its ``ts``
and, where a stamped result pairs with it, a duration. ``parse_ts`` accepts
aware times only, so an aware time is never subtracted from a naive one.
"""

from datetime import datetime
from typing import Any

Message = dict[str, Any]

_LANGCHAIN_TYPES = {"human", "ai", "tool", "system"}


def detect_shape(items: list[Any]) -> str:
    """Classify a logged message list by its entry shape.

    Args:
        items: The logged entries.

    Returns:
        ``"empty"``, ``"claude"``, ``"copilot"``, ``"langchain"`` or
        ``"unknown"``.
    """
    if not items:
        return "empty"
    dicts = [i for i in items if isinstance(i, dict)]
    if any(
        d.get("type") in {"assistant", "user"} and isinstance(d.get("message"), dict)
        for d in dicts
    ):
        return "claude"
    if any("." in str(d.get("type")) for d in dicts):
        return "copilot"
    if len(dicts) == len(items) and all(
        {"type", "data"} <= d.keys() and d["type"] in _LANGCHAIN_TYPES for d in dicts
    ):
        return "langchain"
    return "unknown"


def has_init(messages: list[Message]) -> bool:
    """Return True when a ``{"type": "system", "subtype": "init"}`` message exists.

    Args:
        messages: Claude-style messages.
    """
    return any(
        isinstance(m, dict) and m.get("type") == "system" and m.get("subtype") == "init"
        for m in messages
    )


def init_message(system: Any) -> Message | None:
    """Synthesise a system init message from ``raw_response["system"]``.

    Args:
        system: The logged ``system`` value.

    Returns:
        The init message, or None when ``system`` is not a dict.
    """
    if not isinstance(system, dict):
        return None
    return {**system, "type": "system", "subtype": "init"}


def _tool_use_message(call_id: str, name: Any, args: Any) -> Message:
    return {
        "type": "assistant",
        "message": {
            "content": [
                {"type": "tool_use", "id": call_id, "name": name, "input": args}
            ]
        },
    }


def _tool_result_message(call_id: str, result: Any, is_error: bool) -> Message:
    return {
        "type": "user",
        "message": {
            "content": [
                {
                    "type": "tool_result",
                    "tool_use_id": call_id,
                    "content": result,
                    "is_error": is_error,
                }
            ]
        },
        "tool_use_result": result,
    }


def _pop_open(
    open_calls: list[dict[str, Any]], event: dict[str, Any]
) -> dict[str, Any] | None:
    """Remove and return the open call that ``event`` (a result) belongs to.

    Order: matching ``tool_use_id`` if one matches; then, when the result has
    a ``tool_run_id``, the call with that id or None; otherwise the oldest
    open call with the same name. Empty ids count as absent.
    """
    use_id = event.get("tool_use_id") or None
    if use_id is not None:
        for i, call in enumerate(open_calls):
            if call["use_id"] == use_id:
                return open_calls.pop(i)
    run_id = event.get("tool_run_id") or None
    if run_id is not None:
        for i, call in enumerate(open_calls):
            if call["run_id"] == run_id:
                return open_calls.pop(i)
        return None
    name = event.get("name")
    for i, call in enumerate(open_calls):
        if call["name"] == name:
            return open_calls.pop(i)
    return None


def trace_to_messages(trace: list[Any], step: int) -> tuple[list[Message], int]:
    """Convert a ``tool_trace`` into Claude-style messages.

    Handles streamed ``tool_use_start`` / ``tool_result`` events and
    langchain's blocking ``{name, args, result}`` entries. Calls without an
    id get ``trace-<step>-<n>``. A call without a paired result gets no
    ``user`` message.

    Args:
        trace: The logged ``tool_trace`` entries; non-dicts are skipped.
        step: The step number, used in synthesised ids.

    Returns:
        The messages and the number of results that matched no open call.
    """
    open_calls: list[dict[str, Any]] = []
    out: list[Message] = []
    unpaired = 0
    n = 0
    for event in trace:
        if not isinstance(event, dict):
            continue
        kind = event.get("type")
        if kind == "tool_use_start":
            n += 1
            use_id = event.get("tool_use_id") or None
            run_id = event.get("tool_run_id") or None
            cid = str(use_id or run_id or f"trace-{step}-{n}")
            out.append(_tool_use_message(cid, event.get("name"), event.get("args")))
            open_calls.append(
                {
                    "cid": cid,
                    "use_id": use_id,
                    "run_id": run_id,
                    "name": event.get("name"),
                }
            )
        elif kind == "tool_result":
            call = _pop_open(open_calls, event)
            if call is None:
                unpaired += 1
            else:
                out.append(
                    _tool_result_message(
                        call["cid"],
                        event.get("output"),
                        bool(event.get("is_error")),
                    )
                )
        elif "name" in event and "args" in event and "type" not in event:
            n += 1
            cid = f"trace-{step}-{n}"
            out.append(_tool_use_message(cid, event["name"], event["args"]))
            out.append(_tool_result_message(cid, event.get("result"), False))
    return out, unpaired


def parse_ts(value: Any) -> datetime | None:
    """Parse an aware ISO 8601 time.

    Args:
        value: The logged value.

    Returns:
        The datetime, or None when ``value`` is not a string, is not ISO
        8601 or has no time zone (naive).
    """
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return None if parsed.tzinfo is None else parsed


def tool_timings(trace: list[Any]) -> list[dict[str, Any]]:
    """List each streamed tool call with its start time and duration.

    Results pair with calls as in ``trace_to_messages``. A duration needs
    an aware ``ts`` on both the call and its paired result.

    Args:
        trace: The logged ``tool_trace`` entries; non-dicts are skipped.

    Returns:
        One ``{"name", "ts", "duration_s"}`` row per ``tool_use_start``, in
        trace order; ``duration_s`` is None when it cannot be computed.
    """
    open_calls: list[dict[str, Any]] = []
    rows: list[dict[str, Any]] = []
    for event in trace:
        if not isinstance(event, dict):
            continue
        kind = event.get("type")
        if kind == "tool_use_start":
            ts = event.get("ts")
            row: dict[str, Any] = {
                "name": event.get("name"),
                "ts": ts if isinstance(ts, str) else None,
                "duration_s": None,
            }
            rows.append(row)
            open_calls.append(
                {
                    "use_id": event.get("tool_use_id") or None,
                    "run_id": event.get("tool_run_id") or None,
                    "name": event.get("name"),
                    "row": row,
                }
            )
        elif kind == "tool_result":
            call = _pop_open(open_calls, event)
            if call is None:
                continue
            start = parse_ts(call["row"]["ts"])
            end = parse_ts(event.get("ts"))
            if start is not None and end is not None:
                call["row"]["duration_s"] = (end - start).total_seconds()
    return rows
