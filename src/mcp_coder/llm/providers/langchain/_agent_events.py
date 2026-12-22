"""Translation of langgraph ``astream_events`` v2 events into ``StreamEvent``s.

``run_agent_stream`` feeds every graph event to :class:`EventTranslator` and
forwards what it yields. The translator also collects what the ``done`` event
needs: the streamed text, the summed usage and the graph's final message list.
"""

from __future__ import annotations

import json
import logging
from typing import TYPE_CHECKING, Any

from mcp_coder.llm.types import UsageInfo

from ._messages import text_parts
from ._usage import _extract_usage, _sum_usage

if TYPE_CHECKING:
    from collections.abc import Iterator

    from mcp_coder.llm.types import StreamEvent

logger = logging.getLogger(__name__)


class EventTranslator:
    """Translate langgraph ``astream_events`` v2 events into ``StreamEvent``s."""

    def __init__(self) -> None:
        # `text` does not feed history reconstruction, but it is the `result`
        # fallback when no terminal graph event is captured. Without it that
        # branch would emit `result: ""`, and the non-stream agent path (which
        # drains the stream and reads `final_text` off that key) would return
        # an empty answer instead of merely skipping storage.
        self.text: str = ""
        self.usage: UsageInfo = {}
        self.final_messages: list[Any] | None = None
        self.terminal_seen: bool = False
        self._root_run_id: str | None = None

    def translate(self, event: dict[str, Any]) -> Iterator[StreamEvent]:
        """Yield the ``StreamEvent``s for one graph event and record its state.

        A generator, so translation stays lazy: when a later content block
        fails, the earlier text has already been sent.

        Args:
            event: One ``astream_events(version="v2")`` event dict.

        Yields:
            ``text_delta``, ``tool_use_start`` or ``tool_result`` events.
        """
        kind = event.get("event", "")
        if kind == "on_chat_model_stream":
            yield from self._text_deltas(event)
        elif kind == "on_tool_start":
            yield _tool_start(event)
        elif kind == "on_tool_end":
            yield _tool_result(event)
        elif kind == "on_chat_model_end":
            self._add_usage(event)
        elif kind == "on_chain_start":
            if self._root_run_id is None:
                # The first on_chain_start is the outermost graph run.
                self._root_run_id = event.get("run_id")
        elif (
            kind == "on_chain_end"
            and self._root_run_id is not None
            and event.get("run_id") == self._root_run_id
        ):
            # Matching by root run_id rather than by event name:
            # astream_events emits one on_chain_end per node/sub-chain, and
            # the names are version-specific LangGraph internals.
            self._chain_end(event)

    def _text_deltas(self, event: dict[str, Any]) -> Iterator[StreamEvent]:
        """Yield one ``text_delta`` per non-empty text part of the chunk."""
        chunk = event.get("data", {}).get("chunk")
        for text in text_parts(chunk.content if chunk else ""):
            # The agent stream never emits empty deltas.
            if text:
                self.text += text
                yield {"type": "text_delta", "text": text}

    def _add_usage(self, event: dict[str, Any]) -> None:
        """Add the usage of an ``on_chat_model_end`` output to the total."""
        output_msg = event.get("data", {}).get("output")
        if output_msg is not None:
            msg_usage = _extract_usage(output_msg)
            if msg_usage:
                self.usage = _sum_usage(self.usage, msg_usage)

    def _chain_end(self, event: dict[str, Any]) -> None:
        """Record the root graph's final message list, if it carries one."""
        self.terminal_seen = True
        chain_output = event.get("data", {}).get("output")
        if isinstance(chain_output, dict) and "messages" in chain_output:
            self.final_messages = list(chain_output["messages"])
        else:
            logger.warning(
                "Terminal graph event carried no 'messages'; history not stored"
            )


def _tool_start(event: dict[str, Any]) -> StreamEvent:
    """Build the ``tool_use_start`` event for an ``on_tool_start`` event.

    Args:
        event: The ``on_tool_start`` graph event.

    Returns:
        The ``tool_use_start`` event; its run id is both pairing keys.
    """
    run_id = event.get("run_id", "")
    return {
        "type": "tool_use_start",
        "name": event.get("name", ""),
        "args": event.get("data", {}).get("input", {}),
        "tool_call_id": run_id,
        "tool_run_id": run_id,
    }


def _tool_result(event: dict[str, Any]) -> StreamEvent:
    """Build the ``tool_result`` event for an ``on_tool_end`` event.

    Args:
        event: The ``on_tool_end`` graph event.

    Returns:
        The ``tool_result`` event, with ``is_error`` set for a failed tool.
    """
    output = event.get("data", {}).get("output", "")
    run_id = event.get("run_id", "")
    tool_call_id = getattr(output, "tool_call_id", None) or run_id

    # A ToolMessage with status == "error" signals a failed tool.
    # Surface tool errors via is_error so the stream continues
    # rather than aborting the turn.
    is_error = getattr(output, "status", None) == "error"

    return {
        "type": "tool_result",
        "name": event.get("name", ""),
        "output": _tool_result_text(output),
        "tool_call_id": tool_call_id,
        "tool_run_id": run_id,
        "is_error": is_error,
    }


def _tool_result_text(output: Any) -> str:
    """Return the text of a tool output, cascading through its content forms.

    ``structured_content`` in the artifact comes first, then the text blocks of
    a content list joined by newlines, then a string content, then ``str()``.

    Args:
        output: The ``on_tool_end`` output, usually a ``ToolMessage``.

    Returns:
        The text to report as the tool result.
    """
    if hasattr(output, "artifact") and isinstance(output.artifact, dict):
        sc = output.artifact.get("structured_content")
        if sc is not None:
            return json.dumps(sc)
    if hasattr(output, "content"):
        if isinstance(output.content, list):
            return "\n".join(
                b["text"]
                for b in output.content
                if isinstance(b, dict) and b.get("type") == "text"
            )
        if isinstance(output.content, str):
            return output.content
    return str(output)
