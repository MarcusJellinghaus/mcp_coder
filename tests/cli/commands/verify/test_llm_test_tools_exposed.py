"""Tests for the _format_tools_exposed_section helper in verify."""

from mcp_coder.cli.commands.verify.llm_test import _format_tools_exposed_section
from mcp_coder.utils.verify_render import STATUS_SYMBOLS, Line, Row

from ..conftest import _render


def _failed(lines: list[Line]) -> bool:
    """True when any row carries the failure marker."""
    return any(
        isinstance(line, Row) and line.marker == STATUS_SYMBOLS["failure"]
        for line in lines
    )


class TestFormatToolsExposedSection:
    """Tests for the _format_tools_exposed_section helper."""

    def test_connected_with_tools_ok(self) -> None:
        """Connected servers exposing >=1 tool -> [OK], names shown."""
        system_message = {
            "mcp_servers": [
                {"name": "mcp-tools-py", "status": "connected"},
                {"name": "mcp-workspace", "status": "connected"},
            ],
            "tools": ["mcp__tools__a", "mcp__workspace__b", "ToolSearch"],
        }
        lines = _format_tools_exposed_section(system_message, STATUS_SYMBOLS)
        text = _render(lines)
        assert not _failed(lines)
        assert STATUS_SYMBOLS["success"] in text
        assert "2" in text
        assert "mcp-tools-py" in text
        assert "mcp-workspace" in text
        assert "alwaysLoad" not in text

    def test_connected_zero_tools_fail_with_hint(self) -> None:
        """Connected but 0 tools -> [ERR], alwaysLoad hint."""
        system_message = {
            "mcp_servers": [{"name": "mcp-tools-py", "status": "connected"}],
            "tools": [],
        }
        lines = _format_tools_exposed_section(system_message, STATUS_SYMBOLS)
        text = _render(lines)
        assert _failed(lines)
        assert STATUS_SYMBOLS["failure"] in text
        assert "alwaysLoad" in text

    def test_pending_server_warn(self) -> None:
        """A pending server -> [WARN], no alwaysLoad hint."""
        system_message = {
            "mcp_servers": [{"name": "mcp-tools-py", "status": "pending"}],
            "tools": [],
        }
        lines = _format_tools_exposed_section(system_message, STATUS_SYMBOLS)
        text = _render(lines)
        assert not _failed(lines)
        assert STATUS_SYMBOLS["warning"] in text
        assert "alwaysLoad" not in text

    def test_failed_server_fail_generic_hint(self) -> None:
        """A failed (fatal) server -> [ERR], generic hint only."""
        system_message = {
            "mcp_servers": [{"name": "mcp-tools-py", "status": "failed"}],
            "tools": [],
        }
        lines = _format_tools_exposed_section(system_message, STATUS_SYMBOLS)
        text = _render(lines)
        assert _failed(lines)
        assert STATUS_SYMBOLS["failure"] in text
        assert "alwaysLoad" not in text
        assert "logs" in text

    def test_none_system_message_warn(self) -> None:
        """None (no init event) -> [WARN]."""
        lines = _format_tools_exposed_section(None, STATUS_SYMBOLS)
        text = _render(lines)
        assert not _failed(lines)
        assert STATUS_SYMBOLS["warning"] in text
