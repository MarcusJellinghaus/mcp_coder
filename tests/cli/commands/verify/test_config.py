"""Tests for the retired env-var warning rendered in the CONFIG section."""

import pytest

from mcp_coder.cli.commands.verify.config import _print_retired_env_var_warning
from mcp_coder.utils.verify_render import STATUS_SYMBOLS, Row, SectionBuilder

from .conftest import _assert_value_at_column, _expected_value_column


class TestRetiredEnvVarWarning:
    """``_print_retired_env_var_warning`` renders through the CONFIG builder."""

    def test_retired_env_var_row_widens_config_section(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        old = "MCP_CODER_LLM_LANGCHAIN_ENDPOINT"
        monkeypatch.setenv(old, "https://relay.example/v1")
        out = SectionBuilder()
        out.open("CONFIG")
        out.add(Row("Config file", "[OK]", "ok"))
        _print_retired_env_var_warning(STATUS_SYMBOLS, out)
        out.close()
        lines = capsys.readouterr().out.splitlines()
        config_line = next(line for line in lines if "Config file" in line)
        retired_line = next(line for line in lines if old in line)
        col = _expected_value_column(label_width=len(old))
        assert col == 42
        for line in (config_line, retired_line):
            _assert_value_at_column(line, col)
