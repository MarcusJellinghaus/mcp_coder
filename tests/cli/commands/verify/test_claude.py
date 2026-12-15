"""Tests for the BASIC VERIFICATION section function."""

from unittest.mock import MagicMock

import pytest

from mcp_coder.cli.commands.verify.claude import print_claude_section
from mcp_coder.utils.verify_render import SectionBuilder

from .conftest import _claude_ok, fake_probes


def test_active_prints_section_and_returns_result(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Claude active: BASIC VERIFICATION prints; its result feeds the hints."""
    result = _claude_ok()
    probes = fake_probes(verify_claude=MagicMock(return_value=result))
    with SectionBuilder() as out:
        assert print_claude_section("claude", probes, out) is result
    assert "=== BASIC VERIFICATION" in capsys.readouterr().out


def test_inactive_found_prints_line_only(capsys: pytest.CaptureFixture[str]) -> None:
    """Claude inactive but installed: one availability line, no result."""
    verify_claude = MagicMock()
    probes = fake_probes(
        verify_claude=verify_claude,
        find_claude_executable=MagicMock(return_value="/usr/bin/claude"),
    )
    with SectionBuilder() as out:
        assert print_claude_section("langchain", probes, out) is None
    output = capsys.readouterr().out
    assert "Claude CLI: available at /usr/bin/claude (not active)" in output
    assert "BASIC VERIFICATION" not in output
    verify_claude.assert_not_called()


def test_inactive_not_found_prints_nothing(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Claude inactive and not installed: nothing printed."""
    probes = fake_probes(find_claude_executable=MagicMock(return_value=None))
    with SectionBuilder() as out:
        assert print_claude_section("langchain", probes, out) is None
    assert capsys.readouterr().out == ""
