"""Translate parsed Claude CLI stream-json messages into StreamEvents.

One :class:`ClaudeEventTranslator` per stream: it remembers the name of each
``tool_use`` block by id so the matching ``tool_result`` (sent later in a
``user`` message, which carries only the id) gets its tool name.
"""

from collections.abc import Iterator, Mapping

from ...types import StreamEvent
from .claude_mcp_guard import StreamMessage

__all__ = [
    "ClaudeEventTranslator",
    "tool_result_text",
]


def tool_result_text(content: object) -> str:
    """Return the plain text of a ``tool_result`` block's ``content``.

    Text blocks are joined by newlines; any other block becomes a ``[<type>]``
    marker, so image data (base64) is never stored.

    Args:
        content: The block's ``content``: ``None``, a string or a list of blocks.

    Returns:
        The result as plain text.
    """
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for block in content:
            if not isinstance(block, dict):
                parts.append(str(block))
            elif block.get("type") == "text":
                parts.append(str(block.get("text", "")))
            else:
                parts.append(f"[{block.get('type', '')}]")
        return "\n".join(parts)
    return str(content)


def _done_event(msg: StreamMessage) -> StreamEvent:
    """Build the ``done`` event from a ``result`` message.

    ``permission_denials`` is set only when Claude sent the key, so an absent
    key ("not recorded") stays distinguishable from ``[]`` ("none").

    Args:
        msg: The Claude ``result`` message.

    Returns:
        The ``done`` StreamEvent.
    """
    fields: Mapping[str, object] = msg
    event: StreamEvent = {
        "type": "done",
        "session_id": msg.get("session_id"),
        "usage": msg.get("usage", {}),
        "cost_usd": msg.get("total_cost_usd"),
        # Carry the final result text so the assembler can reproduce the
        # blocking-path fallback (used only when no assistant text is seen).
        "result": msg.get("result"),
        "duration_ms": msg.get("duration_ms"),
    }
    if "permission_denials" in fields:
        event["permission_denials"] = fields["permission_denials"]
    return event


class ClaudeEventTranslator:
    """Stateful mapper from Claude stream-json messages to StreamEvents."""

    def __init__(self) -> None:
        """Start with no known tool calls."""
        self._tool_names: dict[str, str] = {}

    def translate(self, msg: StreamMessage) -> Iterator[StreamEvent]:
        """Map one parsed message to zero or more StreamEvents.

        Args:
            msg: Parsed NDJSON message from Claude CLI.

        Yields:
            ``text_delta`` / ``tool_use_start`` for ``assistant`` messages,
            ``tool_result`` for ``user`` messages with list content, ``done``
            for the ``result`` message.
        """
        msg_type = msg.get("type", "")
        if msg_type == "assistant":
            yield from self._assistant(msg)
        elif msg_type == "user":
            yield from self._user(msg)
        elif msg_type == "result":
            yield _done_event(msg)

    def _assistant(self, msg: StreamMessage) -> Iterator[StreamEvent]:
        """Yield text and tool-call events from an ``assistant`` message."""
        content_blocks = msg.get("message", {}).get("content", [])
        if not isinstance(content_blocks, list):
            return
        # API-error assistant blocks repeat the final result text, which the
        # post-loop error event already reports; streaming it would print twice.
        is_api_error = bool(msg.get("is_api_error_message"))
        for block in content_blocks:
            if not isinstance(block, dict):
                continue
            block_type = block.get("type")
            if block_type == "text":
                if is_api_error:
                    continue
                yield {"type": "text_delta", "text": block.get("text", "")}
            elif block_type == "tool_use":
                tool_use_id = block.get("id", "")
                name = block.get("name", "")
                if isinstance(tool_use_id, str) and isinstance(name, str):
                    self._tool_names[tool_use_id] = name
                yield {
                    "type": "tool_use_start",
                    "name": name,
                    "args": block.get("input", {}),
                    "tool_use_id": tool_use_id,
                }

    def _user(self, msg: StreamMessage) -> Iterator[StreamEvent]:
        """Yield one ``tool_result`` per ``tool_result`` block of a ``user`` message.

        A ``user`` message with string content (the replayed prompt) yields nothing.
        """
        content_blocks = msg.get("message", {}).get("content")
        if not isinstance(content_blocks, list):
            return
        for block in content_blocks:
            if not isinstance(block, dict) or block.get("type") != "tool_result":
                continue
            tool_use_id = block.get("tool_use_id", "")
            name = (
                self._tool_names.get(tool_use_id, "")
                if isinstance(tool_use_id, str)
                else ""
            )
            yield {
                "type": "tool_result",
                "name": name,
                "output": tool_result_text(block.get("content")),
                "is_error": bool(block.get("is_error")),
                "tool_use_id": tool_use_id,
            }
