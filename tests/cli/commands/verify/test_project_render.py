"""Tests for verify section helpers rendered through one SectionBuilder."""

from pathlib import Path

import pytest

from mcp_coder.cli.commands.verify.project import _print_project_section
from mcp_coder.install.setup_state import diagnose_setup
from mcp_coder.utils.toolkit import VerifyItem
from mcp_coder.utils.verify_render import STATUS_SYMBOLS, SectionBuilder

from .conftest import (
    _assert_section_aligned,
    _assert_value_at_column,
    _expected_value_column,
)

_DEFAULT_COL = _expected_value_column()  # 32


class TestSectionHelpersThroughBuilder:
    """``verify.project`` helpers render through one builder per section."""

    def test_project_section_nested_rows_share_value_column(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        (tmp_path / "pyproject.toml").write_text("[tool.black]\n", encoding="utf-8")
        with SectionBuilder() as out:
            _print_project_section(
                tmp_path,
                STATUS_SYMBOLS,
                out,
                verify_toolkit=lambda _l, _p, a: (
                    [VerifyItem("ruff", "ok")] if a == "format" else []
                ),
                diagnose_setup=diagnose_setup,
            )
        output = capsys.readouterr().out
        lines = output.splitlines()
        assert "  [Python]" not in lines
        assert _assert_section_aligned(output) >= 5
        for prefix in ("  Project config ", "  format_code ", "      ruff "):
            line = next(line for line in lines if line.startswith(prefix))
            _assert_value_at_column(line, _DEFAULT_COL)
