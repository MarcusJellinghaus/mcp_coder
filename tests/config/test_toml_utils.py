"""Tests for mcp_coder.config.toml_utils."""

import logging
import tomllib
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.config.toml_utils import (
    TomlReadError,
    find_mcp_coder_table_lenient,
    format_toml_error,
    mcp_coder_section,
)

_LOGGER = "mcp_coder.config.toml_utils"


def _write(path: Path, content: str) -> None:
    path.write_text(content, encoding="utf-8")


class TestMcpCoderSection:
    """mcp_coder_section walks tool -> mcp-coder (-> table) with type checks."""

    @pytest.mark.parametrize(
        ("data", "table"),
        [
            ({}, None),
            ({}, "install"),
            ({"tool": {}}, None),
            ({"tool": {"other": 1}}, "install"),
            ({"tool": {"mcp-coder": {}}}, "install"),
            ({"tool": {"mcp-coder": {"extras": "dev"}}}, "install"),
        ],
    )
    def test_missing_level_is_empty(
        self, data: dict[str, Any], table: str | None
    ) -> None:
        assert mcp_coder_section(data, "pyproject.toml", table) == {}

    def test_returns_mcp_coder_table_without_table_arg(self) -> None:
        data = {"tool": {"mcp-coder": {"format_code": False}}}
        assert mcp_coder_section(data, "pyproject.toml") == {"format_code": False}

    def test_returns_valid_table(self) -> None:
        data = {"tool": {"mcp-coder": {"install": {"extras": "dev"}}}}
        assert mcp_coder_section(data, "pyproject.toml", "install") == {"extras": "dev"}

    @pytest.mark.parametrize(
        ("data", "table", "key"),
        [
            ({"tool": 1}, None, "tool"),
            ({"tool": {"mcp-coder": 1}}, None, "mcp-coder"),
            ({"tool": {"mcp-coder": {"install": "x"}}}, "install", "install"),
        ],
    )
    def test_non_table_level_raises_value_error(
        self, data: dict[str, Any], table: str | None, key: str
    ) -> None:
        label = "/some/dir/pyproject.toml"
        with pytest.raises(ValueError) as exc_info:
            mcp_coder_section(data, label, table)
        assert not isinstance(exc_info.value, TomlReadError)
        message = str(exc_info.value)
        assert label in message
        assert f"'{key}'" in message
        assert "expected a table" in message


class TestFindMcpCoderTableLenient:
    """find_mcp_coder_table_lenient returns None and warns instead of raising."""

    def test_no_files_is_none(self, tmp_path: Path) -> None:
        assert find_mcp_coder_table_lenient(tmp_path, "format_code") is None

    def test_key_absent_is_none(self, tmp_path: Path) -> None:
        _write(tmp_path / "pyproject.toml", "[tool.mcp-coder]\nother = 1\n")
        assert find_mcp_coder_table_lenient(tmp_path, "format_code") is None

    def test_pyproject_only(self, tmp_path: Path) -> None:
        _write(tmp_path / "pyproject.toml", "[tool.mcp-coder]\nformat_code = false\n")
        assert find_mcp_coder_table_lenient(tmp_path, "format_code") == (
            "pyproject.toml",
            False,
        )

    def test_mcp_coder_toml_only(self, tmp_path: Path) -> None:
        _write(tmp_path / "mcp-coder.toml", "[tool.mcp-coder]\nformat_code = true\n")
        assert find_mcp_coder_table_lenient(tmp_path, "format_code") == (
            "mcp-coder.toml",
            True,
        )

    def test_both_files_is_none_and_warns(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        _write(tmp_path / "pyproject.toml", "[tool.mcp-coder]\nformat_code = true\n")
        _write(tmp_path / "mcp-coder.toml", "[tool.mcp-coder]\nformat_code = true\n")
        with caplog.at_level(logging.WARNING, logger=_LOGGER):
            assert find_mcp_coder_table_lenient(tmp_path, "format_code") is None
        warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
        assert len(warnings) == 1
        message = warnings[0].getMessage()
        assert "pyproject.toml" in message
        assert "mcp-coder.toml" in message

    def test_malformed_mcp_coder_toml_is_none_and_warns(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        _write(tmp_path / "mcp-coder.toml", "this is not valid toml {{{")
        with caplog.at_level(logging.WARNING, logger=_LOGGER):
            assert find_mcp_coder_table_lenient(tmp_path, "format_code") is None
        warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
        assert len(warnings) == 1
        assert "mcp-coder.toml" in warnings[0].getMessage()

    def test_non_table_tool_is_none_and_warns(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        _write(tmp_path / "pyproject.toml", "tool = 1\n")
        with caplog.at_level(logging.WARNING, logger=_LOGGER):
            assert find_mcp_coder_table_lenient(tmp_path, "format_code") is None
        warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
        assert len(warnings) == 1
        assert "'tool'" in warnings[0].getMessage()


class TestFormatTomlError:
    """Tests for format_toml_error helper function."""

    def test_format_includes_all_error_components(self, tmp_path: Path) -> None:
        """Error message includes file path, line number, content, and pointer."""
        # Setup - create file with error on line 3 to test line number extraction
        config_file = tmp_path / "config.toml"
        config_file.write_text(
            'line1 = "ok"\nline2 = "ok"\nmy_special_key = "unclosed\n',
            encoding="utf-8",
        )

        # Parse to get real TOMLDecodeError
        try:
            with open(config_file, "rb") as f:
                tomllib.load(f)
            pytest.fail("Expected TOMLDecodeError")
        except tomllib.TOMLDecodeError as error:
            # Execute
            result = format_toml_error(config_file, error)

            # Verify all components are present
            assert str(config_file) in result  # file path
            assert 'File "' in result  # file path format
            assert "line 3" in result  # line number
            assert "my_special_key" in result  # line content
            assert "^" in result  # caret pointer

    @pytest.mark.parametrize(
        ("content", "location"),
        [
            ('key = "sk-made-up-secret-123\n', "line 1"),
            ('key = "sk-made-up-secret-123', "at end of document"),
            ('["sk-made-up-secret-123"]\n["sk-made-up-secret-123"]\n', "line 2"),
        ],
    )
    def test_format_without_content(
        self, tmp_path: Path, content: str, location: str
    ) -> None:
        """show_content=False gives the location but no file content or pointer."""
        config_file = tmp_path / "config.toml"
        _write(config_file, content)
        with pytest.raises(tomllib.TOMLDecodeError) as exc_info:
            tomllib.loads(content)

        result = format_toml_error(config_file, exc_info.value, show_content=False)

        assert str(config_file) in result
        assert location in result
        assert "TOML parse error" in result
        assert "sk-made-up-secret-123" not in result
        assert "^" not in result
        assert "line None" not in result

    @pytest.mark.parametrize(
        ("content", "hint"),
        [
            ('path = "C:\\Users\\sk-made-up-secret-123"\n', "Backslashes in paths"),
            ("key = \u201csk-made-up-secret-123\u201d\n", "Curly/smart quotes"),
        ],
    )
    def test_format_without_content_keeps_hints(
        self, tmp_path: Path, content: str, hint: str
    ) -> None:
        """Both hints appear although the offending line is not shown."""
        config_file = tmp_path / "config.toml"
        _write(config_file, content)
        with pytest.raises(tomllib.TOMLDecodeError) as exc_info:
            tomllib.loads(content)

        result = format_toml_error(config_file, exc_info.value, show_content=False)

        assert hint in result
        assert "sk-made-up-secret-123" not in result

    def test_format_handles_file_read_error(self, tmp_path: Path) -> None:
        """Gracefully handles if file cannot be read for context."""
        # Setup - create error but then delete file
        config_file = tmp_path / "config.toml"
        config_file.write_text('key = "unclosed\n', encoding="utf-8")

        try:
            with open(config_file, "rb") as f:
                tomllib.load(f)
            pytest.fail("Expected TOMLDecodeError")
        except tomllib.TOMLDecodeError as error:
            # Delete file so it can't be read for context
            config_file.unlink()

            # Execute - should not raise
            result = format_toml_error(config_file, error)

            # Verify - should still have file path and error message
            assert str(config_file) in result
            assert "TOML parse error" in result

    def test_format_handles_line_out_of_range(self, tmp_path: Path) -> None:
        """Handles when error line number exceeds file lines."""
        # Setup - create error, then modify file to have fewer lines
        config_file = tmp_path / "config.toml"
        config_file.write_text(
            'line1 = "ok"\nline2 = "ok"\nline3 = "unclosed\n', encoding="utf-8"
        )

        try:
            with open(config_file, "rb") as f:
                tomllib.load(f)
            pytest.fail("Expected TOMLDecodeError")
        except tomllib.TOMLDecodeError as error:
            # Reduce file to 1 line so error line (3) is out of range
            config_file.write_text('only_one_line = "ok"\n', encoding="utf-8")

            # Execute - should not raise
            result = format_toml_error(config_file, error)

            # Verify - should have file path and error message
            assert str(config_file) in result
            assert "TOML parse error" in result

    def test_format_hints_at_smart_quotes(self, tmp_path: Path) -> None:
        """Curly quotes on the error line produce the smart-quote hint."""
        # Setup - value delimited by U+201C / U+201D instead of straight quotes
        config_file = tmp_path / "config.toml"
        config_file.write_text(
            "[llm.langchain]\nbase_url = \u201chttps://relay/v1\u201d\n",
            encoding="utf-8",
        )

        try:
            with open(config_file, "rb") as f:
                tomllib.load(f)
            pytest.fail("Expected TOMLDecodeError")
        except tomllib.TOMLDecodeError as error:
            # Execute
            result = format_toml_error(config_file, error)

            # Verify - smart-quote hint present, backslash hint absent
            assert "Curly/smart quotes" in result
            assert "Use straight quotes" in result
            assert "Backslashes in paths" not in result

    def test_format_hints_at_single_smart_quotes(self, tmp_path: Path) -> None:
        """Curly single quotes (U+2018/U+2019) also trigger the hint."""
        # Setup
        config_file = tmp_path / "config.toml"
        config_file.write_text(
            "[llm.langchain]\nmodel = \u2018gpt-4o\u2019\n", encoding="utf-8"
        )

        try:
            with open(config_file, "rb") as f:
                tomllib.load(f)
            pytest.fail("Expected TOMLDecodeError")
        except tomllib.TOMLDecodeError as error:
            # Execute
            result = format_toml_error(config_file, error)

            # Verify
            assert "Curly/smart quotes" in result

    def test_format_backslash_hint_without_smart_quote_hint(
        self, tmp_path: Path
    ) -> None:
        """An unescaped Windows path keeps the backslash hint only."""
        # Setup
        config_file = tmp_path / "config.toml"
        config_file.write_text('path = "C:\\Users\\name"\n', encoding="utf-8")

        try:
            with open(config_file, "rb") as f:
                tomllib.load(f)
            pytest.fail("Expected TOMLDecodeError")
        except tomllib.TOMLDecodeError as error:
            # Execute
            result = format_toml_error(config_file, error)

            # Verify - only the backslash hint
            assert "Backslashes in paths" in result
            assert "Curly/smart quotes" not in result

    def test_format_plain_syntax_error_has_no_hints(self, tmp_path: Path) -> None:
        """A plain syntax error renders neither hint."""
        # Setup - missing '=' between key and value
        config_file = tmp_path / "config.toml"
        config_file.write_text('key "value"\n', encoding="utf-8")

        try:
            with open(config_file, "rb") as f:
                tomllib.load(f)
            pytest.fail("Expected TOMLDecodeError")
        except tomllib.TOMLDecodeError as error:
            # Execute
            result = format_toml_error(config_file, error)

            # Verify
            assert "Curly/smart quotes" not in result
            assert "Backslashes in paths" not in result

    def test_format_smart_quotes_unreadable_file_has_no_hint(
        self, tmp_path: Path
    ) -> None:
        """Unreadable file skips the smart-quote hint without crashing."""
        # Setup
        config_file = tmp_path / "config.toml"
        config_file.write_text(
            "base_url = \u201chttps://relay/v1\u201d\n", encoding="utf-8"
        )

        try:
            with open(config_file, "rb") as f:
                tomllib.load(f)
            pytest.fail("Expected TOMLDecodeError")
        except tomllib.TOMLDecodeError as error:
            # Delete file so the error line can't be read
            config_file.unlink()

            # Execute - should not raise
            result = format_toml_error(config_file, error)

            # Verify - no hint, but the error is still reported
            assert "TOML parse error" in result
            assert "Curly/smart quotes" not in result
