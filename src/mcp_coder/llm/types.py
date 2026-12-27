"""Type definitions for LLM responses and serialization.

This module provides TypedDict definitions and constants for structured
LLM responses with session management and versioned serialization support.
"""

from datetime import UTC, datetime
from typing import TypedDict

__all__ = [
    "LLMAuthError",
    "LLMResponseDict",
    "LLM_RESPONSE_VERSION",
    "ResponseAssembler",
    "StreamEvent",
    "TRANSIENT_EVENT_TYPES",
    "UsageInfo",
]


TRANSIENT_EVENT_TYPES: frozenset[str] = frozenset({"raw_line", "approval_request"})
"""Event types that are neither persisted nor replayed (R5).

Every other stream event is written twice — into ``raw_response["events"]`` by
:class:`ResponseAssembler` and into the icoder session ``.jsonl`` by
``AppCore.stream_llm`` — and ``ui/replay.py`` re-feeds the log to the same
handler that renders a live stream. Replaying an ``approval_request`` would
therefore pop a modal nobody can answer, so it is filtered at both sinks from
this one constant rather than from two literals that can drift apart.

Public on purpose: ``AppCore`` imports it cross-module, so an underscore name
would advertise a privacy the code does not honour.
"""


class LLMAuthError(Exception):
    """Authentication failure from an LLM provider (Claude CLI login, API key, ...)."""


class UsageInfo(TypedDict, total=False):
    """Provider-agnostic token usage. All fields optional (total=False)."""

    input_tokens: int
    output_tokens: int
    cache_read_input_tokens: int
    cache_creation_input_tokens: int


class LLMResponseDict(TypedDict):
    """Structured LLM response with session and serialization support.

    This TypedDict defines the complete structure for LLM responses that include
    session management, timestamps, and raw response data for comprehensive logging.

    Attributes:
        version: Serialization format version (e.g., "1.0")
        timestamp: ISO format timestamp when response was created
        text: The actual text response from the LLM
        session_id: Unique session identifier for conversation continuity.
                   None if session ID is not available or not provided by LLM.
        provider: LLM provider name (e.g., "claude", "langchain")
        raw_response: Complete unmodified response data from CLI JSON or API
                     This preserves all metadata, usage stats, and provider-specific
                     information for future analysis and parsing

    Example:
        {
            "version": "1.0",
            "timestamp": "2025-10-01T10:30:00.123456",
            "text": "Python is a programming language...",
            "session_id": "550e8400-e29b-41d4-a716-446655440000",
            "provider": "claude",
            "raw_response": {
                "duration_ms": 2801,
                "cost_usd": 0.058,
                ...
            }
        }
    """

    version: str
    timestamp: str
    text: str
    session_id: str | None
    provider: str
    raw_response: dict[str, object]


# Current serialization version
# Version numbering:
# - Major version (X.0): Breaking changes to structure
# - Minor version (1.X): Backward-compatible additions
LLM_RESPONSE_VERSION = "1.0"

StreamEvent = dict[str, object]
"""Stream event dict. Always has a "type" key. Known types:

- {"type": "text_delta", "text": "..."} — incremental text token
- {"type": "tool_use_start", "name": "...", "args": {...}} — tool call begins
- {"type": "tool_result", "name": "...", "output": "...", "is_error": bool} — tool
  call result; the optional ``is_error`` flag (default ``False`` when absent)
  signals the tool reported a failure
- {"type": "approval_request", "approval_id": "...", "tool_name": "...",
  "args": {...}, "source": "..."} — an ``ask``-gated MCP call is parked on a
  human decision (langchain provider only); ``approval_id`` is the key the UI
  answers with, and ``source`` is the plain-string provenance of the asking
  decision (bare layer name, ``"frame"`` or ``"default"`` — never a
  ``Decision.Source`` dataclass, so the payload stays JSON-safe).
  **Transient** (see ``TRANSIENT_EVENT_TYPES``): never persisted, never
  replayed. Exactly one is outstanding at a time
- {"type": "error", "message": "...", "reason": "..."} — error during stream; the
  optional ``reason`` discriminator (e.g. ``"inactivity_timeout"``, ``"nonzero_exit"``,
  ``"auth"`` for a logged-out / expired-credential CLI, ``"result_error"`` for an
  ``is_error`` result on exit 0) lets consumers translate the failure without
  string-matching the message
- {"type": "done", "usage": {...}, "result": "...", "cost_usd": float | None,
  "duration_ms": int | None, "permission_denials": [...]} — stream complete
  with optional usage stats and the final result text; ``cost_usd`` and
  ``duration_ms`` are copied into ``raw_response`` when numeric.
  ``permission_denials`` (Claude) is present only when the provider sent it and
  is then copied into ``raw_response["permission_denials"]``, also when empty:
  absent means "not recorded", ``[]`` means "no denials"
- {"type": "raw_line", "line": "..."} — raw NDJSON line passthrough (json-raw mode)
- {"type": "stream_file", "path": "..."} — announces the NDJSON stream log path
- {"type": "system", "data": {...}} — the Claude CLI init/system message dict
  (carries ``mcp_servers``/``tools``); surfaced so blocking consumers can read
  ``raw_response["system"]``
- {"type": "permission_warning", "message": "..."} — a per-invocation permission
  note (e.g. a dropped ``deny`` entry that forced ``base=none``); emitted by
  ``AppCore.stream_llm`` in front of the provider stream from the resolved
  skill frame's warnings, then rendered/logged like any other stream event

Optional correlation fields on the two tool events (absent from any log
recorded before they existed):

- ``tool_use_id`` — Claude's native tool-call id on **both** tool events, so it
  pairs a ``tool_result`` with its ``tool_use_start`` (Claude provider only)
- ``tool_call_id`` — provider-specific and **not** a matched pair: the langchain
  provider puts the langgraph ``run_id`` on ``tool_use_start`` and the model's
  own ``call_N`` id on ``tool_result``. Consumers that need to pair a result
  with its call must not key on it
- ``tool_run_id`` — the langgraph ``run_id`` on **both** tool events, i.e. the
  one langchain field that does pair them. Pairing falls back to name-FIFO only
  when a ``tool_result`` carries neither ``tool_run_id`` nor ``tool_use_id``

``ts`` on the two tool events: set by :class:`ResponseAssembler` on its stored
copy of each ``tool_use_start`` / ``tool_result`` — an aware UTC ISO 8601 string,
the time the assembler received the event, never overwritten when already
present. Absent from live streams and from the iCoder session log, which see
the provider's original dict.
"""


class ResponseAssembler:
    """Accumulates StreamEvents into a complete LLMResponseDict."""

    def __init__(self, provider: str) -> None:
        """Initialize assembler for given provider name."""
        self._provider = provider
        self._text_parts: list[str] = []
        self._session_id: str | None = None
        self._usage: dict[str, object] = {}
        self._raw_events: list[StreamEvent] = []
        self._tool_trace: list[StreamEvent] = []
        self._error: str | None = None
        self._stream_file: str | None = None
        self._system: object | None = None
        self._saw_assistant_text: bool = False
        self._result_text: str | None = None
        self._cost_usd: float | None = None
        self._duration_ms: int | float | None = None
        self._permission_denials: list[object] | None = None

    def add(self, event: StreamEvent) -> None:
        """Process a single stream event, accumulating text and metadata."""
        event_type = event.get("type")
        if event_type in ("tool_use_start", "tool_result"):
            # Copy: the caller's dict (live consumers, iCoder session log) stays unstamped
            event = {**event}
            event.setdefault("ts", datetime.now(UTC).isoformat())
        # `raw_line` events duplicate the parsed events and are already persisted
        # separately in `stream_file`; keep them out of the assembled `events`
        # list to avoid ~2x payload. `approval_request` is transient for a
        # different reason (replaying it pops an unanswerable modal). Live
        # consumers still receive both from the generator directly.
        if event_type not in TRANSIENT_EVENT_TYPES:
            self._raw_events.append(event)
        if event_type == "text_delta":
            self._saw_assistant_text = True
            text = event.get("text", "")
            if isinstance(text, str):
                self._text_parts.append(text)
        elif event_type == "done":
            self._add_done(event)
        elif event_type == "stream_file":
            path = event.get("path")
            if isinstance(path, str):
                self._stream_file = path
        elif event_type == "system":
            # The Claude init message payload; kept so the blocking path can
            # repopulate raw_response["system"] (parity with main), which the
            # MCP-guard consumers (env_setup, verify) read.
            self._system = event.get("data")
        elif event_type in ("tool_use_start", "tool_result"):
            self._tool_trace.append(event)
        elif event_type == "error":
            message = event.get("message")
            if isinstance(message, str):
                self._error = message

    def _add_done(self, event: StreamEvent) -> None:
        """Take usage, session id, result text, cost, duration and denials from ``done``."""
        usage = event.get("usage")
        if isinstance(usage, dict):
            self._usage = usage
        session_id = event.get("session_id")
        if isinstance(session_id, str):
            self._session_id = session_id
        result_text = event.get("result")
        if isinstance(result_text, str):
            self._result_text = result_text
        cost = event.get("cost_usd")
        if isinstance(cost, (int, float)) and not isinstance(cost, bool):
            self._cost_usd = float(cost)
        duration = event.get("duration_ms")
        if isinstance(duration, (int, float)) and not isinstance(duration, bool):
            self._duration_ms = duration
        denials = event.get("permission_denials")
        if isinstance(denials, list):
            self._permission_denials = list(denials)

    @property
    def has_error(self) -> bool:
        """Whether an error event was received during streaming."""
        return self._error is not None

    def result(self) -> LLMResponseDict:
        """Build and return the final LLMResponseDict from accumulated events.

        Returns:
            LLMResponseDict with text, session info, and raw events.
        """
        raw_response: dict[str, object] = {"events": list(self._raw_events)}
        if self._stream_file is not None:
            raw_response["stream_file"] = self._stream_file
        if self._system is not None:
            raw_response["system"] = self._system
        if self._usage:
            raw_response["usage"] = self._usage
        if self._cost_usd is not None:
            raw_response["cost_usd"] = self._cost_usd
        if self._duration_ms is not None:
            raw_response["duration_ms"] = self._duration_ms
        # Absent = not recorded; [] = Claude reported no denials.
        if self._permission_denials is not None:
            raw_response["permission_denials"] = self._permission_denials
        if self._tool_trace:
            raw_response["tool_trace"] = list(self._tool_trace)
        if self._error is not None:
            raw_response["error"] = self._error
        # Text parity (AC3) with the blocking _parse_stream_lines output: strip the
        # concatenated assistant text, and fall back to the result-message `result`
        # value only when no assistant-text event was seen.
        text = "".join(self._text_parts).strip()
        if not self._saw_assistant_text and self._result_text is not None:
            text = self._result_text.strip()
        return LLMResponseDict(
            version=LLM_RESPONSE_VERSION,
            timestamp=datetime.now().isoformat(),
            text=text,
            session_id=self._session_id,
            provider=self._provider,
            raw_response=raw_response,
        )
