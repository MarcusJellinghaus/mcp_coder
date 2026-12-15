"""Tests for iCoder CLI parser flags and defaults."""

from __future__ import annotations

import argparse
from typing import Any
from unittest.mock import patch

import pytest

from mcp_coder.cli.main import create_parser


def test_icoder_parser_registered() -> None:
    """Test parser is registered (icoder appears in subcommands)."""
    parser = create_parser()
    args = parser.parse_args(["icoder"])
    assert args.command == "icoder"


def test_icoder_llm_method_flag() -> None:
    """Test parser accepts --llm-method flag."""
    parser = create_parser()
    args = parser.parse_args(["icoder", "--llm-method", "langchain"])
    assert args.llm_method == "langchain"


def test_icoder_project_dir_flag() -> None:
    """Test parser accepts --project-dir flag."""
    parser = create_parser()
    args = parser.parse_args(["icoder", "--project-dir", "/tmp/test"])
    assert args.project_dir == "/tmp/test"


def test_icoder_mcp_config_flag() -> None:
    """Test parser accepts --mcp-config flag."""
    parser = create_parser()
    args = parser.parse_args(["icoder", "--mcp-config", "/tmp/.mcp.json"])
    assert args.mcp_config == "/tmp/.mcp.json"


def test_icoder_default_values() -> None:
    """Test parser default values."""
    parser = create_parser()
    args = parser.parse_args(["icoder"])
    assert args.llm_method is None
    assert args.project_dir is None
    assert args.mcp_config is None


def test_icoder_no_format_tools_flag() -> None:
    """Test parser accepts --no-format-tools flag."""
    parser = create_parser()
    args = parser.parse_args(["icoder", "--no-format-tools"])
    assert args.no_format_tools is True


def test_icoder_no_format_tools_default() -> None:
    """Test --no-format-tools defaults to False (formatting on)."""
    parser = create_parser()
    args = parser.parse_args(["icoder"])
    assert args.no_format_tools is False


def test_execute_icoder_importable() -> None:
    """Test execute_icoder is importable and callable."""
    from mcp_coder.cli.commands.icoder import execute_icoder

    assert callable(execute_icoder)


def test_main_routes_icoder(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify main() dispatches 'icoder' to execute_icoder."""
    called: dict[str, Any] = {}

    def mock_execute(args: argparse.Namespace) -> int:
        called["args"] = args
        return 0

    monkeypatch.setattr("sys.argv", ["mcp-coder", "icoder"])

    with patch("mcp_coder.cli.commands.icoder.execute_icoder", mock_execute):
        from mcp_coder.cli.main import main

        result = main()

    assert result == 0
    args_obj = called["args"]
    assert args_obj.command == "icoder"


def test_icoder_initial_color_flag() -> None:
    """Parser accepts --initial-color."""
    parser = create_parser()
    args = parser.parse_args(["icoder", "--initial-color", "red"])
    assert args.initial_color == "red"


def test_icoder_initial_color_default() -> None:
    """Default --initial-color is None."""
    parser = create_parser()
    args = parser.parse_args(["icoder"])
    assert args.initial_color is None


def test_tool_display_arg_default_compressed() -> None:
    """--tool-display defaults to 'compressed'."""
    parser = create_parser()
    args = parser.parse_args(["icoder"])
    assert args.tool_display == "compressed"


def test_tool_display_arg_accepts_oneline() -> None:
    """--tool-display accepts 'oneline'."""
    parser = create_parser()
    args = parser.parse_args(["icoder", "--tool-display", "oneline"])
    assert args.tool_display == "oneline"


def test_tool_display_arg_rejects_unknown_value() -> None:
    """--tool-display rejects values outside the choices."""
    parser = create_parser()
    with pytest.raises(SystemExit):
        parser.parse_args(["icoder", "--tool-display", "verbose"])


@pytest.mark.parametrize(
    "flags",
    [
        ["--continue-session", "--continue-session-from", "log.jsonl"],
        ["--continue-session", "--session-id", "sess-1"],
        ["--continue-session-from", "log.jsonl", "--session-id", "sess-1"],
    ],
)
def test_icoder_session_resume_flags_mutually_exclusive(flags: list[str]) -> None:
    """Passing two of {--continue-session, --continue-session-from, --session-id}
    raises an argparse error before any session resolution runs.
    """
    parser = create_parser()
    with pytest.raises(SystemExit):
        parser.parse_args(["icoder", *flags])


class TestICoderSessionArgs:
    """Tests for icoder session continuation arguments."""

    def _parse(self, *args: str) -> argparse.Namespace:
        """Parse CLI args using the full parser."""
        parser = create_parser()
        return parser.parse_args(list(args))

    def test_icoder_parser_continue_session_flag(self) -> None:
        """icoder --continue-session sets continue_session=True."""
        args = self._parse("icoder", "--continue-session")
        assert args.continue_session is True

    def test_icoder_parser_continue_session_from(self) -> None:
        """icoder --continue-session-from sets the file path."""
        args = self._parse("icoder", "--continue-session-from", "/path/to/file")
        assert args.continue_session_from == "/path/to/file"

    def test_icoder_parser_session_id(self) -> None:
        """icoder --session-id sets the session ID."""
        args = self._parse("icoder", "--session-id", "abc123")
        assert args.session_id == "abc123"

    def test_icoder_parser_default_no_continuation(self) -> None:
        """icoder with no flags has continuation defaults."""
        args = self._parse("icoder")
        assert args.continue_session is False
        assert args.session_id is None

    def test_icoder_parser_timeout_default(self) -> None:
        """icoder with no --timeout flag defaults to 300."""
        args = self._parse("icoder")
        assert args.timeout == 300

    def test_icoder_parser_timeout_custom(self) -> None:
        """icoder --timeout 600 sets timeout=600."""
        args = self._parse("icoder", "--timeout", "600")
        assert args.timeout == 600

    def test_icoder_parser_continue_flags_mutually_exclusive(self) -> None:
        """--continue-session and --continue-session-from are mutually exclusive."""
        with pytest.raises(SystemExit):
            self._parse(
                "icoder", "--continue-session", "--continue-session-from", "/path"
            )
