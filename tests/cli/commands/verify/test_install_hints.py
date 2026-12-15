"""Tests for the INSTALL INSTRUCTIONS section and its helpers."""

from typing import Any

import pytest

from mcp_coder.cli.commands.verify.install_hints import (
    _collect_install_hints,
    _install_instructions,
    print_install_instructions,
)
from mcp_coder.utils.verify_render import SectionBuilder


class TestCollectInstallHints:
    """Tests for _collect_install_hints helper."""

    def test_collects_hints_from_failed_entries(self) -> None:
        """Collects install_hint values from entries with ok=False."""
        result: dict[str, Any] = {
            "pkg_a": {"ok": False, "value": "missing", "install_hint": "pip install a"},
            "pkg_b": {"ok": False, "value": "missing", "install_hint": "pip install b"},
            "overall_ok": False,
        }
        hints = _collect_install_hints(result)
        assert hints == ["pip install a", "pip install b"]

    def test_skips_entries_without_hint(self) -> None:
        """Entries with ok=False but no install_hint key are skipped."""
        result: dict[str, Any] = {
            "pkg_a": {"ok": False, "value": "missing"},
            "overall_ok": False,
        }
        hints = _collect_install_hints(result)
        assert hints == []

    def test_skips_ok_entries(self) -> None:
        """Entries with ok=True are skipped even if install_hint is present."""
        result: dict[str, Any] = {
            "pkg_a": {
                "ok": True,
                "value": "installed",
                "install_hint": "pip install a",
            },
            "overall_ok": True,
        }
        hints = _collect_install_hints(result)
        assert hints == []

    def test_skips_non_dict_entries(self) -> None:
        """Non-dict entries (like overall_ok bool) are skipped."""
        result: dict[str, Any] = {
            "overall_ok": False,
        }
        hints = _collect_install_hints(result)
        assert hints == []


class TestInstallInstructions:
    """Tests for _install_instructions helper."""

    def test_duplicates_collapse_in_first_seen_order(self) -> None:
        """Repeated specs appear once, in the order first seen."""
        hints = [
            'pip install "mcp-coder[langchain-ollama]"',
            'pip install "mcp-coder[langchain-base]"',
            'pip install "mcp-coder[langchain-ollama]"',
            'pip install "mcp-coder[langchain-base]"',
        ]
        assert _install_instructions(hints) == (
            '  pip install "mcp-coder[langchain-ollama]" "mcp-coder[langchain-base]"'
        )

    def test_ignores_non_pip_hints(self) -> None:
        """Hints not starting with 'pip install' are left out."""
        hints = [
            "set GITHUB_TOKEN",
            'pip install "mcp-coder[langchain-base]"',
            "see docs",
        ]
        assert _install_instructions(hints) == (
            '  pip install "mcp-coder[langchain-base]"'
        )

    def test_returns_none_for_no_hints(self) -> None:
        """An empty hint list yields no line."""
        assert _install_instructions([]) is None

    def test_returns_none_for_only_non_pip_hints(self) -> None:
        """Only non-pip hints yield no line."""
        assert _install_instructions(["set GITHUB_TOKEN", "see docs"]) is None


class TestPrintInstallInstructions:
    """Tests for print_install_instructions."""

    def test_joins_hints_of_all_results_in_order(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Hints from every result land on one pip line, in result order."""
        results: list[dict[str, Any]] = [
            {"a": {"ok": False, "install_hint": "pip install a"}},
            {"b": {"ok": False, "install_hint": "pip install b"}},
        ]
        with SectionBuilder() as out:
            print_install_instructions(results, out)
        output = capsys.readouterr().out
        assert "=== INSTALL INSTRUCTIONS" in output
        assert "  pip install a b" in output

    def test_no_hints_prints_nothing(self, capsys: pytest.CaptureFixture[str]) -> None:
        """No pip hint in any result: no section."""
        with SectionBuilder() as out:
            print_install_instructions([{"overall_ok": True}], out)
        assert capsys.readouterr().out == ""
