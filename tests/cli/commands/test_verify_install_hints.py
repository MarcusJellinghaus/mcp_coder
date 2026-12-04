"""Tests for the _collect_install_hints and _install_instructions helpers."""

from typing import Any

from mcp_coder.cli.commands.verify_exit_code import (
    _collect_install_hints,
    _install_instructions,
)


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
