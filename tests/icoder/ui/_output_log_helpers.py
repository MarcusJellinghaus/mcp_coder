"""Shared ContentUnit builders and host app for the OutputLog tests."""

from __future__ import annotations

from datetime import datetime

from textual.app import App, ComposeResult

from mcp_coder.icoder.ui.widgets.output_log import ContentUnit, OutputLog


def _make_tool_unit(
    unit_id: str,
    *,
    tool_name: str = "read_file",
    output_lines: tuple[str, ...] = (),
    total_lines: int = 0,
) -> ContentUnit:
    """Build a tool ContentUnit for tests."""
    return ContentUnit(
        id=unit_id,
        kind="tool",
        timestamp=datetime(2026, 6, 24, 12, 0, 0),
        tool_name=tool_name,
        args={"path": "src/main.py"},
        output_lines=output_lines,
        total_lines=total_lines,
    )


def _make_turn_unit(unit_id: str) -> ContentUnit:
    """Build an assistant_turn ContentUnit for tests."""
    return ContentUnit(
        id=unit_id,
        kind="assistant_turn",
        timestamp=datetime(2026, 6, 24, 12, 0, 0),
    )


class _RegistryApp(App[None]):
    """Minimal app hosting a single OutputLog for registry tests."""

    def compose(self) -> ComposeResult:
        yield OutputLog()
