"""Streaming output formatting for Claude CLI stream events.

This module provides ``make_stream_printer``, which returns one printer per
run for one of several formats (rendered, text, ndjson, json-raw) used by the
CLI prompt path. The printer writes each ``StreamEvent`` to an output stream.
"""

import json
import logging
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import IO, Protocol

from ..types import StreamEvent
from .render_actions import ErrorMessage, StreamDone, TextChunk, ToolResult, ToolStart
from .stream_renderer import (
    StreamEventRenderer,
    _render_value_compact,
    format_tool_compressed,
    format_tool_start,
)

logger = logging.getLogger(__name__)

__all__ = [
    "StreamPrinter",
    "make_stream_printer",
]


def _tool_event_id(event: StreamEvent) -> str:
    """Return the tool event's id for the NDJSON ``id`` / ``tool_use_id`` field.

    Same order as ``trace_to_messages``: ``tool_use_id`` (Claude), else
    ``tool_run_id`` (langchain), else ``""`` (Copilot, old logs).

    Args:
        event: A ``tool_use_start`` or ``tool_result`` stream event.

    Returns:
        The id as a string, or ``""`` when the event carries none.
    """
    event_id = event.get("tool_use_id") or event.get("tool_run_id")
    return str(event_id) if event_id else ""


def _normalize_event_to_ndjson(event: StreamEvent) -> dict[str, object] | None:
    """Map a StreamEvent to Claude CLI stream-json compatible NDJSON dict.

    Returns:
        NDJSON dict, or None for event types that have no NDJSON representation.
    """
    event_type = event.get("type")

    if event_type == "text_delta":
        return {
            "type": "assistant",
            "message": {
                "role": "assistant",
                "content": [{"type": "text", "text": event.get("text", "")}],
            },
        }
    if event_type == "tool_use_start":
        return {
            "type": "assistant",
            "message": {
                "role": "assistant",
                "content": [
                    {
                        "type": "tool_use",
                        "id": _tool_event_id(event),
                        "name": event.get("name", ""),
                        "input": event.get("args", {}),
                    }
                ],
            },
        }
    if event_type == "tool_result":
        return {
            "type": "user",
            "message": {
                "role": "user",
                "content": [
                    {
                        "type": "tool_result",
                        "tool_use_id": _tool_event_id(event),
                        "content": str(event.get("output", "")),
                        "is_error": bool(event.get("is_error", False)),
                    }
                ],
            },
        }
    if event_type == "done":
        result: dict[str, object] = {"type": "result"}
        if "session_id" in event:
            result["session_id"] = event["session_id"]
        if "usage" in event:
            result["usage"] = event["usage"]
        if "cost_usd" in event:
            result["total_cost_usd"] = event["cost_usd"]
        return result
    if event_type == "error":
        return {
            "type": "error",
            "message": str(event.get("message", "")),
        }
    return None


class StreamPrinter(Protocol):
    """Prints the stream events of one run in one output format."""

    def print(self, event: StreamEvent) -> None:
        """Print a single stream event."""


@dataclass
class RenderedPrinter:
    """Human-friendly output with box-drawing characters for tool calls.

    Keeps one ``StreamEventRenderer`` for the whole run, so each
    ``tool_result`` is paired with its ``tool_use_start``.
    """

    file: IO[str]
    err_file: IO[str]
    renderer: StreamEventRenderer = field(default_factory=StreamEventRenderer)

    def print(self, event: StreamEvent) -> None:
        """Render the event and print the resulting action."""
        action = self.renderer.render(event)
        if action is None:
            return
        if isinstance(action, TextChunk):
            print(action.text, end="", file=self.file, flush=True)
        elif isinstance(action, ToolStart):
            for line in format_tool_start(action, full=False):
                print(line, file=self.file)
        elif isinstance(action, ToolResult):
            for line in format_tool_compressed(
                name=action.name,
                args={},
                output_lines=tuple(action.output_lines),
                total_lines=action.total_lines,
                truncated=action.truncated,
                duration_ms=action.duration_ms,
                is_error=action.is_error,
            ):
                print(line, file=self.file)
            print(file=self.file)
        elif isinstance(action, ErrorMessage):
            print(action.message, file=self.err_file)
        elif isinstance(action, StreamDone):
            # Tools still pending at the end were interrupted; they are
            # not printed as cancelled.
            self.renderer.cleanup_pending()
            print(file=self.file)


@dataclass
class TextPrinter:
    """Text deltas inline (no newline between them), tool calls in borders."""

    file: IO[str]
    err_file: IO[str]

    def print(self, event: StreamEvent) -> None:
        """Print the event as plain text."""
        event_type = event.get("type")
        if event_type == "text_delta":
            print(event.get("text", ""), end="", file=self.file, flush=True)
        elif event_type == "tool_use_start":
            name = str(event.get("name", ""))
            args = event.get("args") or {}
            if isinstance(args, dict):
                args_str = ", ".join(
                    f"{k}={_render_value_compact(v)}" for k, v in args.items()
                )
            else:
                args_str = ""
            print(f"\n── tool: {name}({args_str}) ──", file=self.file)
        elif event_type == "tool_result":
            output = str(event.get("output", ""))
            print(f"{output}\n{'─' * 26}", file=self.file)
        elif event_type == "error":
            print(event.get("message", ""), file=self.err_file)
        elif event_type == "done":
            print(file=self.file)


@dataclass
class NdjsonPrinter:
    """One normalized NDJSON line per event (Claude CLI stream-json schema).

    Error events become an NDJSON line on ``file``; ``err_file`` is unused.
    """

    file: IO[str]
    err_file: IO[str]

    def print(self, event: StreamEvent) -> None:
        """Print the event as an NDJSON line, if it has a representation."""
        ndjson = _normalize_event_to_ndjson(event)
        if ndjson is not None:
            print(json.dumps(ndjson), file=self.file, flush=True)


@dataclass
class JsonRawPrinter:
    """The provider's raw lines as-is; every other event prints nothing.

    ``err_file`` is unused: error events print nothing.
    """

    file: IO[str]
    err_file: IO[str]

    def print(self, event: StreamEvent) -> None:
        """Print the line of a ``raw_line`` event."""
        if event.get("type") == "raw_line":
            print(event["line"], file=self.file, flush=True)


_PRINTERS: dict[str, Callable[[IO[str], IO[str]], StreamPrinter]] = {
    "rendered": RenderedPrinter,
    "text": TextPrinter,
    "ndjson": NdjsonPrinter,
    "json-raw": JsonRawPrinter,
}


def make_stream_printer(
    output_format: str,
    file: IO[str] | None = None,
    err_file: IO[str] | None = None,
) -> StreamPrinter:
    """Create the printer for one run in the given output format.

    Args:
        output_format: One of "rendered", "text", "ndjson", "json-raw";
            an unknown format prints as "text".
        file: Output stream for normal output (default: stdout)
        err_file: Output stream for errors (default: stderr)

    Returns:
        A printer whose ``print(event)`` is called for every event of the run.
    """
    printer_cls = _PRINTERS.get(output_format, TextPrinter)
    return printer_cls(
        sys.stdout if file is None else file,
        sys.stderr if err_file is None else err_file,
    )
