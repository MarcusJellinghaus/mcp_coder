#!/usr/bin/env python3
"""Tests for the Claude CLI MCP-availability guard on the streaming path.

Split from test_claude_cli_stream_parsing.py to keep file sizes manageable.
Covers the guard behaviour in the streaming code path. The blocking path and
the init-event capture regression (#998) are tested in
test_claude_code_cli_mcp_guard.py. Unit tests for the pure guard helpers live
in test_claude_mcp_guard.py.
"""

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.llm.providers.claude.claude_code_cli import (
    McpServersUnavailableError,
)
from mcp_coder.llm.providers.claude.claude_code_cli_streaming import (
    ask_claude_code_cli_stream,
)
from mcp_coder.llm.types import StreamEvent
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


class TestMcpServerGuardInStream:
    """ask_claude_code_cli_stream aborts when configured MCP servers fail."""

    @staticmethod
    def _stream_lines(servers: list[dict[str, str]]) -> list[str]:
        system_msg = json.dumps(
            {
                "type": "system",
                "subtype": "init",
                "session_id": "sess-mcp",
                "tools": [],
                "mcp_servers": servers,
            }
        )
        assistant_msg = json.dumps(
            {
                "type": "assistant",
                "message": {"content": [{"type": "text", "text": "blind answer"}]},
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
        return [system_msg, assistant_msg, result_msg]

    @patch(
        "mcp_coder.llm.providers.claude.claude_code_cli_streaming._find_claude_executable",
        return_value="claude",
    )
    @patch(
        "mcp_coder.llm.providers.claude.claude_code_cli_streaming.get_stream_log_path",
    )
    @patch(
        "mcp_coder.llm.providers.claude.claude_code_cli_streaming.stream_subprocess",
    )
    def test_raises_when_server_failed(
        self,
        mock_stream_sub: MagicMock,
        mock_log_path: MagicMock,
        _mock_find: MagicMock,
        tmp_path: Path,
    ) -> None:
        """Streamed init with a non-connected server aborts before content."""
        mock_log_path.return_value = tmp_path / "stream.ndjson"
        lines = self._stream_lines(
            [
                {"name": "mcp-tools-py", "status": "failed"},
                {"name": "mcp-workspace", "status": "pending"},
            ]
        )
        mock_stream_sub.return_value = _make_mock_stream(lines)

        events: list[StreamEvent] = []
        with pytest.raises(McpServersUnavailableError) as exc_info:
            for event in ask_claude_code_cli_stream("test question"):
                events.append(event)

        # Only the fatal server is carried in the abort message; pending is
        # tolerated (self-heals via ToolSearch) and need not appear.
        assert "mcp-tools-py=failed" in str(exc_info.value)
        # Aborted before any assistant content was yielded.
        assert not [e for e in events if e.get("type") == "text_delta"]

    @patch(
        "mcp_coder.llm.providers.claude.claude_code_cli_streaming._find_claude_executable",
        return_value="claude",
    )
    @patch(
        "mcp_coder.llm.providers.claude.claude_code_cli_streaming.get_stream_log_path",
    )
    @patch(
        "mcp_coder.llm.providers.claude.claude_code_cli_streaming.stream_subprocess",
    )
    def test_no_servers_configured_does_not_raise(
        self,
        mock_stream_sub: MagicMock,
        mock_log_path: MagicMock,
        _mock_find: MagicMock,
        tmp_path: Path,
    ) -> None:
        """A no-MCP stream (zero configured servers) is not aborted."""
        mock_log_path.return_value = tmp_path / "stream.ndjson"
        mock_stream_sub.return_value = _make_mock_stream(self._stream_lines([]))

        events = list(ask_claude_code_cli_stream("test question"))
        text_deltas = [e for e in events if e.get("type") == "text_delta"]
        assert [e["text"] for e in text_deltas] == ["blind answer"]


class TestStreamMcpGuard:
    """Streaming path tolerates pending but still aborts on fatal (#998, #999)."""

    @patch(
        "mcp_coder.llm.providers.claude.claude_code_cli_streaming._find_claude_executable",
        return_value="claude",
    )
    @patch(
        "mcp_coder.llm.providers.claude.claude_code_cli_streaming.get_stream_log_path",
    )
    @patch(
        "mcp_coder.llm.providers.claude.claude_code_cli_streaming.stream_subprocess",
    )
    def test_stream_pending_init_proceeds(
        self,
        mock_stream_sub: MagicMock,
        mock_log_path: MagicMock,
        _mock_find: MagicMock,
        tmp_path: Path,
    ) -> None:
        """Pending-only init self-heals via ToolSearch: proceed and yield content.

        Matches the blocking path (D4): a still-starting server is tolerated,
        even with a trailing thinking_tokens system event, so the stream
        proceeds and the assistant text_delta reaches the consumer.
        """
        mock_log_path.return_value = tmp_path / "stream.ndjson"
        init = json.dumps(
            {
                "type": "system",
                "subtype": "init",
                "session_id": "s",
                "tools": [],
                "mcp_servers": [{"name": "mcp-workspace", "status": "pending"}],
            }
        )
        think = json.dumps(
            {"type": "system", "subtype": "thinking_tokens", "session_id": "s"}
        )
        assistant = json.dumps(
            {
                "type": "assistant",
                "message": {"content": [{"type": "text", "text": "real answer"}]},
            }
        )
        mock_stream_sub.return_value = _make_mock_stream([init, think, assistant])

        events = list(ask_claude_code_cli_stream("q"))

        text_deltas = [e for e in events if e.get("type") == "text_delta"]
        assert [e["text"] for e in text_deltas] == ["real answer"]

    @patch(
        "mcp_coder.llm.providers.claude.claude_code_cli_streaming._find_claude_executable",
        return_value="claude",
    )
    @patch(
        "mcp_coder.llm.providers.claude.claude_code_cli_streaming.get_stream_log_path",
    )
    @patch(
        "mcp_coder.llm.providers.claude.claude_code_cli_streaming.stream_subprocess",
    )
    def test_stream_needs_auth_only_proceeds(
        self,
        mock_stream_sub: MagicMock,
        mock_log_path: MagicMock,
        _mock_find: MagicMock,
        tmp_path: Path,
    ) -> None:
        """needs-auth-only connectors are optional account connectors: no abort (#1090)."""
        mock_log_path.return_value = tmp_path / "stream.ndjson"
        init = json.dumps(
            {
                "type": "system",
                "subtype": "init",
                "session_id": "s",
                "tools": [],
                "mcp_servers": [
                    {"name": "mcp-workspace", "status": "connected"},
                    {"name": "claude.ai Google Drive", "status": "needs-auth"},
                ],
            }
        )
        assistant = json.dumps(
            {
                "type": "assistant",
                "message": {"content": [{"type": "text", "text": "real answer"}]},
            }
        )
        mock_stream_sub.return_value = _make_mock_stream([init, assistant])

        events = list(ask_claude_code_cli_stream("q"))

        text_deltas = [e for e in events if e.get("type") == "text_delta"]
        assert [e["text"] for e in text_deltas] == ["real answer"]

    @patch(
        "mcp_coder.llm.providers.claude.claude_code_cli_streaming._find_claude_executable",
        return_value="claude",
    )
    @patch(
        "mcp_coder.llm.providers.claude.claude_code_cli_streaming.get_stream_log_path",
    )
    @patch(
        "mcp_coder.llm.providers.claude.claude_code_cli_streaming.stream_subprocess",
    )
    def test_stream_incident_1090_shape_proceeds(
        self,
        mock_stream_sub: MagicMock,
        mock_log_path: MagicMock,
        _mock_find: MagicMock,
        tmp_path: Path,
    ) -> None:
        """The #1090 incident init (pending + 3 needs-auth connectors) must not abort."""
        mock_log_path.return_value = tmp_path / "stream.ndjson"
        init = json.dumps(
            {
                "type": "system",
                "subtype": "init",
                "session_id": "s",
                "tools": [],
                "mcp_servers": [
                    {"name": "obsidian-wiki", "status": "pending"},
                    {"name": "claude.ai Google Drive", "status": "needs-auth"},
                    {"name": "claude.ai Gmail", "status": "needs-auth"},
                    {"name": "claude.ai Google Calendar", "status": "needs-auth"},
                ],
            }
        )
        assistant = json.dumps(
            {
                "type": "assistant",
                "message": {"content": [{"type": "text", "text": "commit msg"}]},
            }
        )
        mock_stream_sub.return_value = _make_mock_stream([init, assistant])

        events = list(ask_claude_code_cli_stream("q"))

        text_deltas = [e for e in events if e.get("type") == "text_delta"]
        assert [e["text"] for e in text_deltas] == ["commit msg"]

    @patch(
        "mcp_coder.llm.providers.claude.claude_code_cli_streaming._find_claude_executable",
        return_value="claude",
    )
    @patch(
        "mcp_coder.llm.providers.claude.claude_code_cli_streaming.get_stream_log_path",
    )
    @patch(
        "mcp_coder.llm.providers.claude.claude_code_cli_streaming.stream_subprocess",
    )
    def test_stream_aborts_on_failed_alongside_needs_auth(
        self,
        mock_stream_sub: MagicMock,
        mock_log_path: MagicMock,
        _mock_find: MagicMock,
        tmp_path: Path,
    ) -> None:
        """A failed configured server still aborts even with needs-auth connectors present."""
        mock_log_path.return_value = tmp_path / "stream.ndjson"
        init = json.dumps(
            {
                "type": "system",
                "subtype": "init",
                "session_id": "s",
                "tools": [],
                "mcp_servers": [
                    {"name": "mcp-workspace", "status": "failed"},
                    {"name": "claude.ai Gmail", "status": "needs-auth"},
                ],
            }
        )
        mock_stream_sub.return_value = _make_mock_stream([init])

        with pytest.raises(McpServersUnavailableError) as exc:
            list(ask_claude_code_cli_stream("q"))

        assert "mcp-workspace=failed" in str(exc.value)
        assert exc.value.unavailable_servers == {"mcp-workspace": "failed"}

    @patch(
        "mcp_coder.llm.providers.claude.claude_code_cli_streaming._find_claude_executable",
        return_value="claude",
    )
    @patch(
        "mcp_coder.llm.providers.claude.claude_code_cli_streaming.get_stream_log_path",
    )
    @patch(
        "mcp_coder.llm.providers.claude.claude_code_cli_streaming.stream_subprocess",
    )
    def test_stream_aborts_on_fatal_despite_thinking(
        self,
        mock_stream_sub: MagicMock,
        mock_log_path: MagicMock,
        _mock_find: MagicMock,
        tmp_path: Path,
    ) -> None:
        """A failed server still aborts even when followed by thinking_tokens (#998)."""
        mock_log_path.return_value = tmp_path / "stream.ndjson"
        init = json.dumps(
            {
                "type": "system",
                "subtype": "init",
                "session_id": "s",
                "tools": [],
                "mcp_servers": [{"name": "mcp-workspace", "status": "failed"}],
            }
        )
        think = json.dumps(
            {"type": "system", "subtype": "thinking_tokens", "session_id": "s"}
        )
        assistant = json.dumps(
            {
                "type": "assistant",
                "message": {"content": [{"type": "text", "text": "leak"}]},
            }
        )
        mock_stream_sub.return_value = _make_mock_stream([init, think, assistant])

        events: list[StreamEvent] = []
        with pytest.raises(McpServersUnavailableError) as exc:
            for event in ask_claude_code_cli_stream("q"):
                events.append(event)

        assert "mcp-workspace=failed" in str(exc.value)
        # Aborted before any assistant content was leaked to the consumer.
        assert not any(e.get("type") == "text_delta" for e in events)


class TestStreamMcpGuardScoping:
    """With mcp_config supplied, only servers listed in it can abort (#1090)."""

    @staticmethod
    def _write_config(tmp_path: Path, server_names: list[str]) -> str:
        config = tmp_path / "mcp.json"
        config.write_text(
            json.dumps({"mcpServers": {name: {} for name in server_names}}),
            encoding="utf-8",
        )
        return str(config)

    @staticmethod
    def _init_line(servers: list[dict[str, str]]) -> str:
        return json.dumps(
            {
                "type": "system",
                "subtype": "init",
                "session_id": "s",
                "tools": [],
                "mcp_servers": servers,
            }
        )

    @patch(
        "mcp_coder.llm.providers.claude.claude_code_cli_streaming._find_claude_executable",
        return_value="claude",
    )
    @patch(
        "mcp_coder.llm.providers.claude.claude_code_cli_streaming.get_stream_log_path",
    )
    @patch(
        "mcp_coder.llm.providers.claude.claude_code_cli_streaming.stream_subprocess",
    )
    def test_non_configured_failed_server_does_not_raise(
        self,
        mock_stream_sub: MagicMock,
        mock_log_path: MagicMock,
        _mock_find: MagicMock,
        tmp_path: Path,
    ) -> None:
        """A failed server outside --mcp-config is ignored (with needs-auth too)."""
        mock_log_path.return_value = tmp_path / "stream.ndjson"
        mcp_config = self._write_config(tmp_path, ["mcp-workspace"])
        init = self._init_line(
            [
                {"name": "mcp-workspace", "status": "connected"},
                {"name": "obsidian-wiki", "status": "failed"},
                {"name": "claude.ai Gmail", "status": "needs-auth"},
            ]
        )
        assistant = json.dumps(
            {
                "type": "assistant",
                "message": {"content": [{"type": "text", "text": "real answer"}]},
            }
        )
        mock_stream_sub.return_value = _make_mock_stream([init, assistant])

        events = list(ask_claude_code_cli_stream("q", mcp_config=mcp_config))

        text_deltas = [e for e in events if e.get("type") == "text_delta"]
        assert [e["text"] for e in text_deltas] == ["real answer"]

    @patch(
        "mcp_coder.llm.providers.claude.claude_code_cli_streaming._find_claude_executable",
        return_value="claude",
    )
    @patch(
        "mcp_coder.llm.providers.claude.claude_code_cli_streaming.get_stream_log_path",
    )
    @patch(
        "mcp_coder.llm.providers.claude.claude_code_cli_streaming.stream_subprocess",
    )
    def test_configured_failed_server_still_raises(
        self,
        mock_stream_sub: MagicMock,
        mock_log_path: MagicMock,
        _mock_find: MagicMock,
        tmp_path: Path,
    ) -> None:
        """A failed server that IS listed in --mcp-config still aborts."""
        mock_log_path.return_value = tmp_path / "stream.ndjson"
        mcp_config = self._write_config(tmp_path, ["mcp-workspace"])
        init = self._init_line([{"name": "mcp-workspace", "status": "failed"}])
        mock_stream_sub.return_value = _make_mock_stream([init])

        with pytest.raises(McpServersUnavailableError) as exc:
            list(ask_claude_code_cli_stream("q", mcp_config=mcp_config))

        assert "mcp-workspace=failed" in str(exc.value)

    @patch(
        "mcp_coder.llm.providers.claude.claude_code_cli_streaming._find_claude_executable",
        return_value="claude",
    )
    @patch(
        "mcp_coder.llm.providers.claude.claude_code_cli_streaming.get_stream_log_path",
    )
    @patch(
        "mcp_coder.llm.providers.claude.claude_code_cli_streaming.stream_subprocess",
    )
    def test_mixed_failures_raise_naming_only_configured(
        self,
        mock_stream_sub: MagicMock,
        mock_log_path: MagicMock,
        _mock_find: MagicMock,
        tmp_path: Path,
    ) -> None:
        """Configured and non-configured failures: only the configured one aborts."""
        mock_log_path.return_value = tmp_path / "stream.ndjson"
        mcp_config = self._write_config(tmp_path, ["mcp-workspace"])
        init = self._init_line(
            [
                {"name": "mcp-workspace", "status": "failed"},
                {"name": "obsidian-wiki", "status": "failed"},
            ]
        )
        mock_stream_sub.return_value = _make_mock_stream([init])

        with pytest.raises(McpServersUnavailableError) as exc:
            list(ask_claude_code_cli_stream("q", mcp_config=mcp_config))

        assert exc.value.unavailable_servers == {"mcp-workspace": "failed"}
        assert "obsidian-wiki" not in str(exc.value)

    @patch(
        "mcp_coder.llm.providers.claude.claude_code_cli_streaming._find_claude_executable",
        return_value="claude",
    )
    @patch(
        "mcp_coder.llm.providers.claude.claude_code_cli_streaming.get_stream_log_path",
    )
    @patch(
        "mcp_coder.llm.providers.claude.claude_code_cli_streaming.stream_subprocess",
    )
    def test_bad_config_path_raises_before_subprocess(
        self,
        mock_stream_sub: MagicMock,
        mock_log_path: MagicMock,
        _mock_find: MagicMock,
        tmp_path: Path,
    ) -> None:
        """An unreadable --mcp-config is an operator error: fail fast, no launch."""
        mock_log_path.return_value = tmp_path / "stream.ndjson"
        missing = tmp_path / "missing.json"

        with pytest.raises(ValueError) as exc:
            list(ask_claude_code_cli_stream("q", mcp_config=str(missing)))

        assert str(missing) in str(exc.value)
        mock_stream_sub.assert_not_called()
