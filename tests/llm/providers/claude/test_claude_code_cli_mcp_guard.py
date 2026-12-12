"""Tests for the Claude CLI MCP-availability guard on the blocking path.

Split from test_claude_cli_stream_mcp_guard.py to keep file sizes manageable.
Covers the guard behaviour in the blocking code path and the init-event
capture regression (#998). The streaming-path guard tests stay in
test_claude_cli_stream_mcp_guard.py; unit tests for the pure guard helpers
live in test_claude_mcp_guard.py.
"""

import json
import tempfile
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.llm.providers.claude.claude_code_cli import (
    McpServersUnavailableError,
    ask_claude_code_cli,
    find_unavailable_mcp_servers,
    parse_stream_json_string,
)
from mcp_coder.utils.subprocess_runner import CommandResult


def _make_mock_stream(
    lines: list[str],
    *,
    timed_out: bool = False,
    return_code: int = 0,
    stderr: str = "",
) -> MagicMock:
    """Create a mock stream_subprocess return value."""
    mock_stream = MagicMock()
    mock_stream.__iter__ = lambda self: iter(lines)
    mock_stream.result = CommandResult(
        return_code=return_code,
        stdout="",
        stderr=stderr,
        timed_out=timed_out,
    )
    return mock_stream


class TestMcpServerGuardInAskClaude:
    """ask_claude_code_cli aborts when configured MCP servers aren't connected."""

    @staticmethod
    def _stream_with_servers(servers: list[dict[str, str]]) -> str:
        system_msg = json.dumps(
            {
                "type": "system",
                "subtype": "init",
                "session_id": "sess-mcp",
                "tools": [],
                "mcp_servers": servers,
            }
        )
        result_msg = json.dumps(
            {
                "type": "result",
                "subtype": "success",
                "is_error": False,
                "result": "done",
                "session_id": "sess-mcp",
            }
        )
        return f"{system_msg}\n{result_msg}"

    @patch(
        "mcp_coder.llm.providers.claude.claude_code_cli_streaming._find_claude_executable"
    )
    @patch("mcp_coder.llm.providers.claude.claude_code_cli_streaming.stream_subprocess")
    def test_raises_when_server_failed(
        self, mock_stream: MagicMock, mock_find: MagicMock
    ) -> None:
        """A failed server (alongside pending) still aborts; message lists fatal."""
        mock_find.return_value = "claude"
        lines = self._stream_with_servers(
            [
                {"name": "mcp-tools-py", "status": "failed"},
                {"name": "mcp-workspace", "status": "pending"},
            ]
        ).split("\n")
        mock_stream.return_value = _make_mock_stream(lines)

        with tempfile.TemporaryDirectory() as tmpdir:
            with pytest.raises(McpServersUnavailableError) as exc_info:
                ask_claude_code_cli("Test question", logs_dir=tmpdir)

        # Only the fatal server is carried in the abort message; pending is
        # tolerated (self-heals via ToolSearch) and need not appear.
        assert "mcp-tools-py=failed" in str(exc_info.value)

    @patch(
        "mcp_coder.llm.providers.claude.claude_code_cli_streaming._find_claude_executable"
    )
    @patch("mcp_coder.llm.providers.claude.claude_code_cli_streaming.stream_subprocess")
    def test_failed_aborts_single_attempt(
        self, mock_stream: MagicMock, mock_find: MagicMock
    ) -> None:
        """A fatal (failed) server aborts in exactly one attempt — no retry."""
        mock_find.return_value = "claude"
        lines = self._stream_with_servers(
            [{"name": "mcp-tools-py", "status": "failed"}]
        ).split("\n")
        mock_stream.return_value = _make_mock_stream(lines)

        with tempfile.TemporaryDirectory() as tmpdir:
            with pytest.raises(McpServersUnavailableError) as exc_info:
                ask_claude_code_cli("Test question", logs_dir=tmpdir)

        assert "mcp-tools-py=failed" in str(exc_info.value)
        assert mock_stream.call_count == 1

    @patch(
        "mcp_coder.llm.providers.claude.claude_code_cli_streaming._find_claude_executable"
    )
    @patch("mcp_coder.llm.providers.claude.claude_code_cli_streaming.stream_subprocess")
    def test_pending_only_succeeds_single_attempt(
        self, mock_stream: MagicMock, mock_find: MagicMock
    ) -> None:
        """A pending-only init is tolerated: no raise, normal result, one call."""
        mock_find.return_value = "claude"
        lines = self._stream_with_servers(
            [
                {"name": "mcp-tools-py", "status": "pending"},
                {"name": "mcp-workspace", "status": "pending"},
            ]
        ).split("\n")
        mock_stream.return_value = _make_mock_stream(lines)

        with tempfile.TemporaryDirectory() as tmpdir:
            result = ask_claude_code_cli("Test question", logs_dir=tmpdir)

        assert result["session_id"] == "sess-mcp"
        assert result["text"] == "done"
        assert mock_stream.call_count == 1

    @patch(
        "mcp_coder.llm.providers.claude.claude_code_cli_streaming._find_claude_executable"
    )
    @patch("mcp_coder.llm.providers.claude.claude_code_cli_streaming.stream_subprocess")
    def test_succeeds_when_all_connected(
        self, mock_stream: MagicMock, mock_find: MagicMock
    ) -> None:
        mock_find.return_value = "claude"
        lines = self._stream_with_servers(
            [{"name": "mcp-workspace", "status": "connected"}]
        ).split("\n")
        mock_stream.return_value = _make_mock_stream(lines)

        with tempfile.TemporaryDirectory() as tmpdir:
            result = ask_claude_code_cli("Test question", logs_dir=tmpdir)

        assert result["session_id"] == "sess-mcp"
        assert result["text"] == "done"


class TestInitMessageCapture:
    """Regression for #998: the init event must survive later `system` events."""

    def test_init_kept_despite_trailing_thinking_tokens(self) -> None:
        """Stream shaped like the 21:41/21:52 runs: init(pending) then thinking_tokens.

        Previously `_parse_stream_lines` kept the LAST system event, so a trailing
        `thinking_tokens` (no `mcp_servers`) hid the failed startup from the guard.
        """
        init = json.dumps(
            {
                "type": "system",
                "subtype": "init",
                "session_id": "s1",
                "tools": [],
                "mcp_servers": [
                    {"name": "mcp-tools-py", "status": "pending"},
                    {"name": "mcp-workspace", "status": "pending"},
                ],
            }
        )
        think1 = json.dumps(
            {"type": "system", "subtype": "thinking_tokens", "session_id": "s1"}
        )
        think2 = json.dumps(
            {"type": "system", "subtype": "thinking_tokens", "session_id": "s1"}
        )
        assistant = json.dumps(
            {
                "type": "assistant",
                "message": {"content": [{"type": "text", "text": "hi"}]},
                "session_id": "s1",
            }
        )
        result = json.dumps(
            {"type": "result", "subtype": "success", "result": "hi", "session_id": "s1"}
        )
        content = "\n".join([init, think1, assistant, think2, result])

        parsed = parse_stream_json_string(content)
        sm = parsed["system_message"]
        assert sm is not None
        assert sm.get("subtype") == "init"
        # The guard now sees the init's pending servers (it would have missed them).
        assert find_unavailable_mcp_servers(sm) == {
            "mcp-tools-py": "pending",
            "mcp-workspace": "pending",
        }

    def test_first_system_kept_when_no_init(self) -> None:
        """With no init event, fall back to the first system message (not the last)."""
        sys1 = json.dumps(
            {
                "type": "system",
                "subtype": "other",
                "session_id": "s1",
                "marker": "first",
            }
        )
        sys2 = json.dumps(
            {"type": "system", "subtype": "thinking_tokens", "session_id": "s1"}
        )
        result = json.dumps({"type": "result", "result": "x", "session_id": "s1"})
        parsed = parse_stream_json_string("\n".join([sys1, sys2, result]))
        sm = parsed["system_message"]
        assert sm is not None
        assert sm.get("marker") == "first"
