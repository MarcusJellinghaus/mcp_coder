"""Tests for the verify_sections helpers: prompt source, ENVIRONMENT and PROJECT sections."""

import sys
from pathlib import Path

import pytest

from mcp_coder.cli.commands.verify_sections import (
    _print_environment_section,
    _print_project_section,
    _prompt_source,
)
from mcp_coder.utils.verify_render import SectionBuilder
from tests.cli.commands.conftest import (
    _LABEL_WIDTH,
    _MARKER_SLOT_WIDTH,
    _assert_value_at_column,
    _expected_value_column,
    _format_row,
)


class TestPromptSource:
    """Tests for the _prompt_source helper."""

    def test_configured_path_returned(self) -> None:
        assert (
            _prompt_source("prompts/system.md", "shipped default")
            == "prompts/system.md"
        )

    def test_none_returns_default_label(self) -> None:
        assert _prompt_source(None, "shipped default") == "(shipped default)"


class TestEnvironmentSection:
    """Tests for the _print_environment_section helper."""

    def test_section_header_present(self, capsys: pytest.CaptureFixture[str]) -> None:
        _print_environment_section(SectionBuilder())
        assert "=== ENVIRONMENT" in capsys.readouterr().out

    def test_python_version_row(self, capsys: pytest.CaptureFixture[str]) -> None:
        _print_environment_section(SectionBuilder())
        out = capsys.readouterr().out
        assert "Python version" in out
        assert f"{sys.version_info.major}.{sys.version_info.minor}" in out

    def test_pythonpath_not_set_when_missing(
        self,
        capsys: pytest.CaptureFixture[str],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.delenv("PYTHONPATH", raising=False)
        _print_environment_section(SectionBuilder())
        assert "(not set)" in capsys.readouterr().out

    def test_missing_package_optional_warn_required_err(
        self,
        capsys: pytest.CaptureFixture[str],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        from importlib.metadata import PackageNotFoundError

        def fake_version(pkg: str) -> str:
            if pkg in ("mcp-tools-py", "mcp-workspace"):
                raise PackageNotFoundError(pkg)
            return "1.2.3"

        monkeypatch.setattr(
            "mcp_coder.cli.commands.verify_sections.version", fake_version
        )
        _print_environment_section(SectionBuilder())
        out = capsys.readouterr().out
        optional = _format_row(
            "mcp-tools-py", "[WARN]", "not installed (optional)", indent=2
        )
        assert optional in out
        assert '-> pip install "mcp-coder[python]"' in out
        assert _format_row("mcp-workspace", "[ERR]", "not installed", indent=2) in out

    def test_virtualenv_none_when_not_in_venv(
        self,
        capsys: pytest.CaptureFixture[str],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setattr(sys, "prefix", "/usr")
        monkeypatch.setattr(sys, "base_prefix", "/usr")
        _print_environment_section(SectionBuilder())
        assert "(none)" in capsys.readouterr().out

    def test_value_column_aligned_across_rows(
        self,
        capsys: pytest.CaptureFixture[str],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Python version row and mcp-coder package row share the same value column."""

        def fake_version(pkg: str) -> str:
            return "1.2.3"

        monkeypatch.setattr(
            "mcp_coder.cli.commands.verify_sections.version", fake_version
        )
        _print_environment_section(SectionBuilder())
        lines = capsys.readouterr().out.splitlines()
        python_line = next(line for line in lines if "Python version" in line)
        mcp_coder_line = next(
            line for line in lines if line.lstrip().startswith("mcp-coder ")
        )
        expected_col = _expected_value_column()
        for line in (python_line, mcp_coder_line):
            _assert_value_at_column(line, expected_col)

    def test_marker_row_aligns_with_no_marker_rows(
        self,
        capsys: pytest.CaptureFixture[str],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """The [ERR] not-installed row aligns with no-marker rows at the same column."""
        from importlib.metadata import PackageNotFoundError

        def fake_version(pkg: str) -> str:
            if pkg == "mcp-workspace":
                raise PackageNotFoundError(pkg)
            return "1.2.3"

        monkeypatch.setattr(
            "mcp_coder.cli.commands.verify_sections.version", fake_version
        )
        _print_environment_section(SectionBuilder())
        lines = capsys.readouterr().out.splitlines()
        python_line = next(line for line in lines if "Python version" in line)
        err_line = next(line for line in lines if "mcp-workspace" in line)
        expected_col = _expected_value_column()
        for line in (python_line, err_line):
            _assert_value_at_column(line, expected_col)

    def test_installed_package_row_pinned_exact_string(self) -> None:
        """Derive expected post-migration string from constants and pin it."""
        expected = (
            f"  {'mcp-coder'.ljust(_LABEL_WIDTH)} {''.ljust(_MARKER_SLOT_WIDTH)} 1.2.3"
        )
        assert _format_row("mcp-coder", "", "1.2.3", indent=2) == expected


class TestProjectSection:
    """Tests for the _print_project_section helper."""

    def test_project_section_python_both_enabled(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """format_code = true shows [OK] enabled; no check_type_hints row."""
        pyproject = tmp_path / "pyproject.toml"
        pyproject.write_text(
            "[tool.mcp-coder]\nformat_code = true\n",
            encoding="utf-8",
        )
        symbols = {"success": "[OK]", "failure": "[ERR]", "warning": "[WARN]"}
        _print_project_section(tmp_path, symbols, SectionBuilder())
        out = capsys.readouterr().out
        assert "=== PROJECT" in out
        assert _format_row("Project config", "[OK]", "pyproject.toml", indent=2) in out
        assert (
            _format_row("format_code", "[OK]", "enabled (pyproject.toml)", indent=2)
            in out
        )
        assert "Language" not in out
        assert "[Python]" not in out
        assert "check_type_hints" not in out

    def test_project_section_python_defaults(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """No mcp-coder keys: format_code is enabled by default."""
        pyproject = tmp_path / "pyproject.toml"
        pyproject.write_text("[project]\nname = 'demo'\n", encoding="utf-8")
        symbols = {"success": "[OK]", "failure": "[ERR]", "warning": "[WARN]"}
        _print_project_section(tmp_path, symbols, SectionBuilder())
        out = capsys.readouterr().out
        assert _format_row("Project config", "[OK]", "pyproject.toml", indent=2) in out
        assert _format_row("format_code", "[OK]", "enabled (default)", indent=2) in out
        assert "Language" not in out
        assert "[Python]" not in out
        assert "check_type_hints" not in out
        assert "not configured" not in out

    def test_project_section_leftover_type_hints_key(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """A leftover check_type_hints = true is reported as retired."""
        pyproject = tmp_path / "pyproject.toml"
        pyproject.write_text(
            "[tool.mcp-coder.implement]\ncheck_type_hints = true\n",
            encoding="utf-8",
        )
        symbols = {"success": "[OK]", "failure": "[ERR]", "warning": "[WARN]"}
        _print_project_section(tmp_path, symbols, SectionBuilder())
        out = capsys.readouterr().out
        line = next(line for line in out.splitlines() if "check_type_hints" in line)
        assert "[WARN]" in line
        assert "retired; remove it" in line

    def test_project_section_no_config_files(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """No config file: Project config is [WARN] none, exit-neutral."""
        symbols = {"success": "[OK]", "failure": "[ERR]", "warning": "[WARN]"}
        ok = _print_project_section(tmp_path, symbols, SectionBuilder())
        out = capsys.readouterr().out
        assert _format_row("Project config", "[WARN]", "none", indent=2) in out
        assert ok is True
        assert "Language" not in out
        assert "[Python]" not in out

    def test_format_code_aligns_with_check_type_hints(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """format_code and check_type_hints values land at the same column."""
        pyproject = tmp_path / "pyproject.toml"
        pyproject.write_text(
            "[tool.mcp-coder.implement]\ncheck_type_hints = true\n", encoding="utf-8"
        )
        symbols = {"success": "[OK]", "failure": "[ERR]", "warning": "[WARN]"}
        _print_project_section(tmp_path, symbols, SectionBuilder())
        lines = capsys.readouterr().out.splitlines()
        format_code_line = next(line for line in lines if "format_code" in line)
        check_type_hints_line = next(
            line for line in lines if "check_type_hints" in line
        )
        expected_col = _expected_value_column()
        for line in (format_code_line, check_type_hints_line):
            _assert_value_at_column(line, expected_col)
