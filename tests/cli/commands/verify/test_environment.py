"""Tests for the verify.environment helpers: ENVIRONMENT section."""

import sys
from importlib.metadata import PackageNotFoundError, version

import pytest

from mcp_coder.cli.commands.verify.environment import _print_environment_section
from mcp_coder.utils.verify_render import SectionBuilder
from tests.cli.commands.verify.conftest import (
    _LABEL_WIDTH,
    _MARKER_SLOT_WIDTH,
    _assert_value_at_column,
    _expected_value_column,
    _format_row,
)


class TestEnvironmentSection:
    """Tests for the _print_environment_section helper."""

    def test_section_header_present(self, capsys: pytest.CaptureFixture[str]) -> None:
        _print_environment_section(SectionBuilder(), package_version=version)
        assert "=== ENVIRONMENT" in capsys.readouterr().out

    def test_python_version_row(self, capsys: pytest.CaptureFixture[str]) -> None:
        _print_environment_section(SectionBuilder(), package_version=version)
        out = capsys.readouterr().out
        assert "Python version" in out
        assert f"{sys.version_info.major}.{sys.version_info.minor}" in out

    def test_pythonpath_not_set_when_missing(
        self,
        capsys: pytest.CaptureFixture[str],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.delenv("PYTHONPATH", raising=False)
        _print_environment_section(SectionBuilder(), package_version=version)
        assert "(not set)" in capsys.readouterr().out

    def test_missing_package_optional_and_required_warn(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        def fake_version(pkg: str) -> str:
            if pkg in ("mcp-tools-py", "mcp-workspace"):
                raise PackageNotFoundError(pkg)
            return "1.2.3"

        _print_environment_section(SectionBuilder(), package_version=fake_version)
        out = capsys.readouterr().out
        optional = _format_row(
            "mcp-tools-py", "[WARN]", "not installed (optional)", indent=2
        )
        assert optional in out
        assert '-> pip install "mcp-coder[python]"' in out
        required = _format_row("mcp-workspace", "[WARN]", "not installed", indent=2)
        assert required in out
        assert "[ERR]" not in out

    def test_virtualenv_none_when_not_in_venv(
        self,
        capsys: pytest.CaptureFixture[str],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setattr(sys, "prefix", "/usr")
        monkeypatch.setattr(sys, "base_prefix", "/usr")
        _print_environment_section(SectionBuilder(), package_version=version)
        assert "(none)" in capsys.readouterr().out

    def test_value_column_aligned_across_rows(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Python version row and mcp-coder package row share the same value column."""

        def fake_version(pkg: str) -> str:
            return "1.2.3"

        _print_environment_section(SectionBuilder(), package_version=fake_version)
        lines = capsys.readouterr().out.splitlines()
        python_line = next(line for line in lines if "Python version" in line)
        mcp_coder_line = next(
            line for line in lines if line.lstrip().startswith("mcp-coder ")
        )
        expected_col = _expected_value_column()
        for line in (python_line, mcp_coder_line):
            _assert_value_at_column(line, expected_col)

    def test_marker_row_aligns_with_no_marker_rows(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """The [ERR] not-installed row aligns with no-marker rows at the same column."""

        def fake_version(pkg: str) -> str:
            if pkg == "mcp-workspace":
                raise PackageNotFoundError(pkg)
            return "1.2.3"

        _print_environment_section(SectionBuilder(), package_version=fake_version)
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
