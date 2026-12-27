"""Tests for response formatting functions."""

import argparse
import io
import json
import re
from collections.abc import Iterator
from unittest.mock import Mock, patch

import pytest

from mcp_coder.cli.commands.prompt import execute_prompt
from mcp_coder.llm.formatting.formatters import (
    RenderedPrinter,
    TextPrinter,
    make_stream_printer,
)
from mcp_coder.llm.types import StreamEvent


def _print(
    event: StreamEvent,
    output_format: str,
    file: io.StringIO | None = None,
    err_file: io.StringIO | None = None,
) -> None:
    """Print one event with a fresh printer for the given format."""
    make_stream_printer(output_format, file, err_file).print(event)


def _make_stream_events(events: list[StreamEvent]) -> Iterator[StreamEvent]:
    """Return an iterator over the given stream events."""
    return iter(events)


class TestTextStreamFormat:
    """Tests for text output format via execute_prompt streaming."""

    @patch("mcp_coder.cli.commands.prompt.prepare_llm_environment")
    @patch("mcp_coder.cli.commands.prompt.prompt_llm_stream")
    def test_text_output_with_tool_calls(
        self,
        mock_stream: Mock,
        mock_prepare_env: Mock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Test text format renders text deltas, tool calls, and results."""
        mock_prepare_env.return_value = {"MCP_CODER_PROJECT_DIR": "/test"}
        mock_stream.return_value = _make_stream_events(
            [
                {"type": "text_delta", "text": "Here's how to create a file."},
                {
                    "type": "tool_use_start",
                    "name": "file_writer",
                    "args": {"filename": "example.py"},
                },
                {
                    "type": "tool_result",
                    "name": "file_writer",
                    "output": "File created.",
                },
                {"type": "done", "usage": {"input_tokens": 25, "output_tokens": 18}},
            ]
        )

        args = argparse.Namespace(
            prompt="How do I create a file?",
            output_format="text",
            mcp_config=None,
            settings=None,
            project_dir=None,
        )

        result = execute_prompt(args)
        assert result == 0

        captured = capsys.readouterr()
        out: str = captured.out or ""

        assert "Here's how to create a file." in out
        assert "file_writer" in out
        assert "example.py" in out
        assert "File created." in out
        assert "──" in out


class TestNdjsonStreamFormat:
    """Tests for ndjson output format via execute_prompt streaming."""

    @patch("mcp_coder.cli.commands.prompt.prepare_llm_environment")
    @patch("mcp_coder.cli.commands.prompt.prompt_llm_stream")
    def test_ndjson_output(
        self,
        mock_stream: Mock,
        mock_prepare_env: Mock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Test ndjson format outputs JSON lines with Claude schema."""
        mock_prepare_env.return_value = {"MCP_CODER_PROJECT_DIR": "/test"}
        mock_stream.return_value = _make_stream_events(
            [
                {"type": "text_delta", "text": "Hello world."},
                {
                    "type": "tool_use_start",
                    "name": "read_file",
                    "args": {"path": "x.py"},
                },
                {
                    "type": "tool_result",
                    "name": "read_file",
                    "output": "file content",
                },
                {
                    "type": "done",
                    "session_id": "ndjson-session-123",
                    "usage": {"input_tokens": 10, "output_tokens": 5},
                },
            ]
        )

        args = argparse.Namespace(
            prompt="Read file",
            output_format="ndjson",
            mcp_config=None,
            settings=None,
            project_dir=None,
        )

        result = execute_prompt(args)
        assert result == 0

        captured = capsys.readouterr()
        lines = [ln for ln in (captured.out or "").strip().split("\n") if ln.strip()]
        assert len(lines) == 4

        text_msg = json.loads(lines[0])
        assert text_msg["type"] == "assistant"
        assert text_msg["message"]["content"][0]["text"] == "Hello world."

        tool_msg = json.loads(lines[1])
        assert tool_msg["message"]["content"][0]["type"] == "tool_use"
        assert tool_msg["message"]["content"][0]["name"] == "read_file"

        result_msg = json.loads(lines[3])
        assert result_msg["type"] == "result"
        assert result_msg["session_id"] == "ndjson-session-123"


class TestJsonRawStreamFormat:
    """Tests for json-raw output format via execute_prompt streaming."""

    @patch("mcp_coder.cli.commands.prompt.prepare_llm_environment")
    @patch("mcp_coder.cli.commands.prompt.prompt_llm_stream")
    def test_json_raw_output(
        self,
        mock_stream: Mock,
        mock_prepare_env: Mock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Test json-raw format passes raw lines through and ignores other events."""
        mock_prepare_env.return_value = {"MCP_CODER_PROJECT_DIR": "/test"}
        raw_json = '{"type":"assistant","message":{"role":"assistant"}}'
        mock_stream.return_value = _make_stream_events(
            [
                {"type": "text_delta", "text": "ignored"},
                {"type": "raw_line", "line": raw_json},
                {"type": "done", "usage": {}},
            ]
        )

        args = argparse.Namespace(
            prompt="Test",
            output_format="json-raw",
            mcp_config=None,
            settings=None,
            project_dir=None,
        )

        result = execute_prompt(args)
        assert result == 0

        captured = capsys.readouterr()
        out: str = captured.out or ""

        assert raw_json in out
        assert "ignored" not in out


class TestStreamFormatComparison:
    """Tests comparing different streaming output formats via execute_prompt."""

    @patch("mcp_coder.cli.commands.prompt.prepare_llm_environment")
    @patch("mcp_coder.cli.commands.prompt.prompt_llm_stream")
    def test_text_vs_ndjson_difference(
        self,
        mock_stream: Mock,
        mock_prepare_env: Mock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Test that text and ndjson formats produce different output for same events."""
        mock_prepare_env.return_value = {"MCP_CODER_PROJECT_DIR": "/test"}
        events: list[StreamEvent] = [
            {"type": "text_delta", "text": "Test response."},
            {
                "type": "tool_use_start",
                "name": "test_tool",
                "args": {"key": "val"},
            },
            {"type": "done", "usage": {"input_tokens": 5}},
        ]

        # text format
        mock_stream.return_value = _make_stream_events(events)
        args_text = argparse.Namespace(
            prompt="Test",
            output_format="text",
            mcp_config=None,
            settings=None,
            project_dir=None,
        )
        execute_prompt(args_text)
        text_output = capsys.readouterr().out or ""

        # ndjson format
        mock_stream.return_value = _make_stream_events(events)
        args_ndjson = argparse.Namespace(
            prompt="Test",
            output_format="ndjson",
            mcp_config=None,
            settings=None,
            project_dir=None,
        )
        execute_prompt(args_ndjson)
        ndjson_output = capsys.readouterr().out or ""

        # text output has human-readable formatting
        assert "Test response." in text_output
        assert "──" in text_output

        # ndjson output has JSON lines
        ndjson_lines = [ln for ln in ndjson_output.strip().split("\n") if ln.strip()]
        for line in ndjson_lines:
            parsed = json.loads(line)
            assert "type" in parsed

    @patch("mcp_coder.cli.commands.prompt.prepare_llm_environment")
    @patch("mcp_coder.cli.commands.prompt.prompt_llm_stream")
    def test_json_raw_vs_ndjson_difference(
        self,
        mock_stream: Mock,
        mock_prepare_env: Mock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Test that json-raw only outputs raw_line events while ndjson normalizes."""
        mock_prepare_env.return_value = {"MCP_CODER_PROJECT_DIR": "/test"}
        raw_line = '{"type":"assistant","message":{}}'
        events: list[StreamEvent] = [
            {"type": "text_delta", "text": "Hello"},
            {"type": "raw_line", "line": raw_line},
            {"type": "done", "usage": {}},
        ]

        # ndjson format
        mock_stream.return_value = _make_stream_events(events)
        args_ndjson = argparse.Namespace(
            prompt="Test",
            output_format="ndjson",
            mcp_config=None,
            settings=None,
            project_dir=None,
        )
        execute_prompt(args_ndjson)
        ndjson_output = capsys.readouterr().out or ""

        # json-raw format
        mock_stream.return_value = _make_stream_events(events)
        args_raw = argparse.Namespace(
            prompt="Test",
            output_format="json-raw",
            mcp_config=None,
            settings=None,
            project_dir=None,
        )
        execute_prompt(args_raw)
        raw_output = capsys.readouterr().out or ""

        # ndjson normalizes text_delta and done events
        assert "Hello" in ndjson_output
        # json-raw only passes through raw_line events
        assert raw_line in raw_output
        assert "Hello" not in raw_output


class TestRenderedStreamFormat:
    """Tests for the rendered output format of make_stream_printer()."""

    @pytest.mark.parametrize(
        "event,expected_output,use_stderr",
        [
            pytest.param(
                {"type": "text_delta", "text": "Hello world"},
                "Hello world",
                False,
                id="text_delta",
            ),
            pytest.param(
                {"type": "error", "message": "Something failed"},
                "Something failed",
                True,
                id="error_to_stderr",
            ),
            pytest.param(
                {"type": "done", "usage": {}},
                "\n",
                False,
                id="done_newline",
            ),
        ],
    )
    def test_non_tool_events(
        self, event: StreamEvent, expected_output: str, use_stderr: bool
    ) -> None:
        """Non-tool events: text_delta, error, done."""
        out = io.StringIO()
        err = io.StringIO()
        _print(event, output_format="rendered", file=out, err_file=err)
        if use_stderr:
            assert expected_output in err.getvalue()
            assert out.getvalue() == ""
        else:
            assert out.getvalue() == expected_output

    def test_inline_params(self) -> None:
        """Tool with short args renders inline header + separator."""
        buf = io.StringIO()
        _print(
            {
                "type": "tool_use_start",
                "name": "mcp__mcp-workspace__read_file",
                "args": {"file_path": "x.py"},
            },
            output_format="rendered",
            file=buf,
        )
        output = buf.getvalue()
        assert output.startswith("\u250c")
        assert "workspace > read_file" in output
        assert "file_path='x.py'" in output
        # Inline header + separator = 2 lines
        assert "\u251c\u2500\u2500" in output

    def test_block_params(self) -> None:
        """Tool with args exceeding 100 chars renders block format."""
        # 50-char values (repr form) with 3 args easily exceed 100 chars inline.
        val = "x" * 50
        buf = io.StringIO()
        _print(
            {
                "type": "tool_use_start",
                "name": "mcp__mcp-workspace__edit_file",
                "args": {
                    "file_path": "a.py",
                    "old_text": val,
                    "new_text": val,
                },
            },
            output_format="rendered",
            file=buf,
        )
        output = buf.getvalue()
        lines = output.strip().split("\n")
        assert lines[0].startswith("\u250c")
        assert "workspace > edit_file" in lines[0]
        # Block lines with │
        assert any("\u2502" in line for line in lines[1:])
        assert any("file_path" in line for line in lines[1:])
        assert any("old_text" in line for line in lines[1:])
        assert any("new_text" in line for line in lines[1:])
        # Separator is last line
        assert lines[-1] == "\u251c\u2500\u2500"

    @pytest.mark.parametrize(
        "output_str,expected_lines,expected_footer",
        [
            pytest.param(
                "line one\nline two",
                ["\u2502  line one", "\u2502  line two"],
                "\u2514 done",
                id="short_result",
            ),
            pytest.param(
                "\n".join(f"line {i}" for i in range(20)),
                [f"\u2502  line {i}" for i in range(10)],
                "\u2514 done (20 lines, truncated)",
                id="long_result_truncated",
            ),
            pytest.param(
                "",
                [],
                "\u2514 done",
                id="empty_result",
            ),
        ],
    )
    def test_result_variations(
        self,
        output_str: str,
        expected_lines: list[str],
        expected_footer: str,
    ) -> None:
        """Result rendering: short, long (truncated), empty."""
        buf = io.StringIO()
        _print(
            {"type": "tool_result", "output": output_str},
            output_format="rendered",
            file=buf,
        )
        output = buf.getvalue()
        all_lines = output.split("\n")
        # Check expected │ lines
        for exp in expected_lines:
            assert exp in all_lines
        # Check footer
        assert expected_footer in output

    def test_json_result_expanded(self) -> None:
        """JSON dict result expands keys with indented multiline strings."""
        data = json.dumps({"success": True, "diff": "@@ -1 @@\n-foo\n+bar"})
        buf = io.StringIO()
        _print(
            {"type": "tool_result", "output": data},
            output_format="rendered",
            file=buf,
        )
        output = buf.getvalue()
        assert "\u2502  success: true" in output
        assert "\u2502  diff:" in output
        assert "\u2502    @@ -1 @@" in output
        assert "\u2514 done" in output

    def test_blank_line_after_footer(self) -> None:
        """Output ends with blank line after └ done."""
        buf = io.StringIO()
        _print(
            {"type": "tool_result", "output": "ok"},
            output_format="rendered",
            file=buf,
        )
        output = buf.getvalue()
        # Should end with └ done\n\n (footer + blank line)
        assert output.endswith("\n\n")

    def test_error_result_footer(self) -> None:
        """A failed tool prints the error footer, not the done footer."""
        buf = io.StringIO()
        _print(
            {"type": "tool_result", "output": "boom", "is_error": True},
            output_format="rendered",
            file=buf,
        )
        output = buf.getvalue()
        assert "└ error" in output
        assert "└ done" not in output

    def test_paired_result_footer_has_duration(self) -> None:
        """A result paired with its tool start reports line count and duration."""
        buf = io.StringIO()
        printer = make_stream_printer("rendered", buf, io.StringIO())
        printer.print(
            {"type": "tool_use_start", "name": "read_file", "args": {"path": "a"}}
        )
        printer.print({"type": "tool_result", "name": "read_file", "output": "ok"})
        assert re.search(r"└ done \(1 line, \d+ms\)", buf.getvalue())


class TestStreamPrinters:
    """Tests for the printers returned by make_stream_printer()."""

    def test_text_delta(self) -> None:
        """text_delta prints text with no newline."""
        buf = io.StringIO()
        _print(
            {"type": "text_delta", "text": "Hello"},
            output_format="text",
            file=buf,
        )
        assert buf.getvalue() == "Hello"

    def test_tool_use_bordered(self) -> None:
        """tool_use_start prints bordered header."""
        buf = io.StringIO()
        _print(
            {"type": "tool_use_start", "name": "read_file", "args": {"path": "x.py"}},
            output_format="text",
            file=buf,
        )
        output = buf.getvalue()
        assert "tool:" in output
        assert "read_file" in output
        assert "──" in output

    def test_tool_result_bordered(self) -> None:
        """tool_result prints result + border close."""
        buf = io.StringIO()
        _print(
            {"type": "tool_result", "name": "read_file", "output": "file content"},
            output_format="text",
            file=buf,
        )
        output = buf.getvalue()
        assert "file content" in output
        assert "─" in output

    def test_error_to_stderr(self) -> None:
        """error event goes to stderr."""
        out = io.StringIO()
        err = io.StringIO()
        _print(
            {"type": "error", "message": "Something failed"},
            output_format="text",
            file=out,
            err_file=err,
        )
        assert out.getvalue() == ""
        assert "Something failed" in err.getvalue()

    def test_done_newline(self) -> None:
        """done event prints a final newline."""
        buf = io.StringIO()
        _print(
            {"type": "done", "usage": {}},
            output_format="text",
            file=buf,
        )
        assert buf.getvalue() == "\n"

    def test_ndjson_text(self) -> None:
        """ndjson format outputs JSON line with Claude schema."""
        buf = io.StringIO()
        _print(
            {"type": "text_delta", "text": "Hello"},
            output_format="ndjson",
            file=buf,
        )
        line = buf.getvalue().strip()
        parsed = json.loads(line)
        assert parsed["type"] == "assistant"
        assert parsed["message"]["role"] == "assistant"
        content = parsed["message"]["content"]
        assert len(content) == 1
        assert content[0]["type"] == "text"
        assert content[0]["text"] == "Hello"

    def test_ndjson_tool_use(self) -> None:
        """ndjson format maps tool_use_start to assistant message with tool_use."""
        buf = io.StringIO()
        _print(
            {"type": "tool_use_start", "name": "sleep", "args": {"seconds": 2}},
            output_format="ndjson",
            file=buf,
        )
        parsed = json.loads(buf.getvalue().strip())
        assert parsed["type"] == "assistant"
        content = parsed["message"]["content"]
        assert content[0]["type"] == "tool_use"
        assert content[0]["name"] == "sleep"
        assert content[0]["input"] == {"seconds": 2}

    def test_ndjson_done(self) -> None:
        """ndjson format maps done to result message."""
        buf = io.StringIO()
        _print(
            {"type": "done", "session_id": "abc", "usage": {"input_tokens": 10}},
            output_format="ndjson",
            file=buf,
        )
        parsed = json.loads(buf.getvalue().strip())
        assert parsed["type"] == "result"
        assert parsed["session_id"] == "abc"
        assert parsed["usage"]["input_tokens"] == 10

    def test_json_raw(self) -> None:
        """json-raw format prints raw_line content as-is."""
        buf = io.StringIO()
        _print(
            {"type": "raw_line", "line": '{"type":"assistant","message":{}}'},
            output_format="json-raw",
            file=buf,
        )
        assert buf.getvalue().strip() == '{"type":"assistant","message":{}}'

    def test_rendered_unknown_event_prints_nothing(self) -> None:
        """rendered prints nothing for an event the renderer does not know."""
        out = io.StringIO()
        err = io.StringIO()
        _print(
            {"type": "raw_line", "line": "x"},
            output_format="rendered",
            file=out,
            err_file=err,
        )
        assert out.getvalue() == ""
        assert err.getvalue() == ""

    def test_text_tool_use_non_dict_args(self) -> None:
        """text prints an empty argument list when args is not a dict."""
        buf = io.StringIO()
        _print(
            {"type": "tool_use_start", "name": "name", "args": "oops"},
            output_format="text",
            file=buf,
        )
        assert buf.getvalue() == "\n── tool: name() ──\n"

    def test_json_raw_ignores_non_raw_line(self) -> None:
        """json-raw format ignores events that are not raw_line."""
        buf = io.StringIO()
        _print(
            {"type": "text_delta", "text": "Hello"},
            output_format="json-raw",
            file=buf,
        )
        assert buf.getvalue() == ""

    def test_rendered_pending_tool_not_printed_on_done(self) -> None:
        """A tool still pending at done is not printed as cancelled."""
        out = io.StringIO()
        err = io.StringIO()
        printer = make_stream_printer("rendered", out, err)
        assert isinstance(printer, RenderedPrinter)
        printer.print({"type": "tool_use_start", "name": "read_file", "args": {}})
        before_done = out.getvalue()
        printer.print({"type": "done", "usage": {}})
        assert out.getvalue() == before_done + "\n"
        assert err.getvalue() == ""

    def test_unknown_format_prints_as_text(self) -> None:
        """An unknown output format falls back to the text printer."""
        buf = io.StringIO()
        printer = make_stream_printer("no-such-format", buf)
        assert isinstance(printer, TextPrinter)
        printer.print({"type": "text_delta", "text": "Hello"})
        assert buf.getvalue() == "Hello"


def _ndjson_block(event: StreamEvent) -> dict[str, object]:
    """Print one event as ndjson and return its single content block."""
    buf = io.StringIO()
    _print(event, output_format="ndjson", file=buf)
    block: dict[str, object] = json.loads(buf.getvalue())["message"]["content"][0]
    return block


class TestClaudeToolEventsInOutputFormats:
    """Claude tool ids and full results in the ndjson, text and rendered formats."""

    @pytest.mark.parametrize(
        ("ids", "expected"),
        [
            pytest.param({"tool_use_id": "toolu_1"}, "toolu_1", id="tool_use_id"),
            pytest.param({"tool_run_id": "run_1"}, "run_1", id="tool_run_id"),
            pytest.param(
                {"tool_use_id": "toolu_1", "tool_run_id": "run_1"},
                "toolu_1",
                id="tool_use_id_wins",
            ),
            pytest.param({}, "", id="no_id"),
        ],
    )
    def test_ndjson_ids(self, ids: dict[str, str], expected: str) -> None:
        """ndjson ids: tool_use_id, else tool_run_id, else ""."""
        start: StreamEvent = {"type": "tool_use_start", "name": "Bash", **ids}
        result: StreamEvent = {"type": "tool_result", "output": "ok", **ids}
        assert _ndjson_block(start)["id"] == expected
        assert _ndjson_block(result)["tool_use_id"] == expected

    @pytest.mark.parametrize(
        ("extra", "expected"),
        [({"is_error": True}, True), ({"is_error": False}, False), ({}, False)],
    )
    def test_ndjson_is_error(self, extra: dict[str, bool], expected: bool) -> None:
        """ndjson tool_result carries is_error (False when absent)."""
        event: StreamEvent = {"type": "tool_result", "output": "x", **extra}
        assert _ndjson_block(event)["is_error"] is expected

    def test_text_prints_long_result_in_full(self) -> None:
        """text prints every line of a long Claude tool result."""
        output = "\n".join(f"line {i}" for i in range(40))
        buf = io.StringIO()
        _print(
            {"type": "tool_result", "tool_use_id": "toolu_1", "output": output},
            output_format="text",
            file=buf,
        )
        assert output in buf.getvalue()
        assert "skipped" not in buf.getvalue()

    def test_rendered_truncates_long_result(self) -> None:
        """rendered still truncates a long Claude tool result."""
        output = "\n".join(f"line {i}" for i in range(40))
        buf = io.StringIO()
        printer = make_stream_printer("rendered", buf, io.StringIO())
        printer.print({"type": "tool_use_start", "name": "Bash", "tool_use_id": "t"})
        printer.print({"type": "tool_result", "tool_use_id": "t", "output": output})
        rendered = buf.getvalue()
        assert "line 39" in rendered
        assert "line 20" not in rendered
        assert "(25 lines skipped)" in rendered
        assert re.search(r"└ done \(40 lines, truncated, \d+ms\)", rendered)
