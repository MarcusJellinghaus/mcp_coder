#!/usr/bin/env python3
"""Tests for the verify command module."""

import json
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from mcp_coder.cli.commands.verify.command import _execute_with_probes
from mcp_coder.cli.commands.verify.formatting import _LABEL_MAP
from mcp_coder.cli.commands.verify.probes import VerifyProbes
from mcp_coder.utils.mcp_verification import ClaudeMCPStatus

from .conftest import _make_args, fake_probes, run_verify

_MCP_JSON = json.dumps({"mcpServers": {"mcp-tools-py": {"command": "mcp-tools-py"}}})


def _claude_ok() -> dict[str, Any]:
    return {
        "cli_found": {"ok": True, "value": "YES"},
        "cli_works": {"ok": True, "value": "YES"},
        "api_integration": {"ok": True, "value": "OK", "error": None},
        "overall_ok": True,
    }


def _claude_broken() -> dict[str, Any]:
    return {
        "cli_found": {"ok": False, "value": "NO"},
        "cli_works": {"ok": False, "value": "NO"},
        "api_integration": {"ok": False, "value": "FAILED", "error": "not found"},
        "overall_ok": False,
    }


def _langchain_ok() -> dict[str, Any]:
    return {
        "backend": {"ok": True, "value": "openai"},
        "model": {"ok": True, "value": "gpt-4"},
        "api_key": {"ok": True, "value": "sk-ab...7x2f", "source": "env var"},
        "langchain_core": {"ok": True, "value": "installed"},
        "backend_package": {"ok": True, "value": "langchain-openai installed"},
        "overall_ok": True,
    }


def _mlflow_not_installed() -> dict[str, Any]:
    return {
        "installed": {"ok": False, "value": "not installed"},
        "overall_ok": True,
    }


def _mcp_ok() -> dict[str, Any]:
    return {
        "servers": {
            "mcp-tools-py": {"ok": True, "value": "5 tools available", "tools": 5},
        },
        "overall_ok": True,
    }


def _connected() -> list[ClaudeMCPStatus]:
    return [ClaudeMCPStatus(name="mcp-tools-py", status_text="Connected", ok=True)]


@pytest.mark.parametrize(
    ("overrides", "expected"),
    [
        ({}, 0),
        (
            {
                "verify_git": MagicMock(
                    return_value={
                        "branch": {"ok": False, "value": "x"},
                        "overall_ok": False,
                    }
                )
            },
            1,
        ),
    ],
    ids=["all-ok", "git-failure"],
)
def test_execute_verify_returns_exit_code_of_printed_rows(
    tmp_path: Path, overrides: dict[str, Any], expected: int
) -> None:
    """The verify run returns the recording builder's exit code."""
    probes = fake_probes(**overrides)

    result = _execute_with_probes(_make_args(project_dir=str(tmp_path)), probes)

    assert result == expected


class TestExecuteVerify:
    """Test the verify command's exit code and output."""

    def test_execute_verify_returns_zero_on_success(self, tmp_path: Path) -> None:
        """Verify returns 0 when overall_ok is True."""
        verify_claude = MagicMock(return_value=_claude_ok())
        probes = fake_probes(
            verify_claude=verify_claude,
            verify_mlflow=MagicMock(return_value=_mlflow_not_installed()),
        )

        result = run_verify(probes, project_dir=str(tmp_path))

        assert result == 0
        verify_claude.assert_called_once()

    def test_execute_verify_returns_one_on_failure(self, tmp_path: Path) -> None:
        """Verify returns 1 when overall_ok is False."""
        verify_claude = MagicMock(return_value=_claude_broken())
        probes = fake_probes(
            verify_claude=verify_claude,
            verify_mlflow=MagicMock(return_value=_mlflow_not_installed()),
        )

        result = run_verify(probes, project_dir=str(tmp_path))

        assert result == 1
        verify_claude.assert_called_once()

    def test_execute_verify_prints_status_lines(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Verify prints formatted status lines."""
        probes = fake_probes(
            verify_claude=MagicMock(return_value=_claude_ok()),
            verify_mlflow=MagicMock(return_value=_mlflow_not_installed()),
        )

        run_verify(probes, project_dir=str(tmp_path))

        output = capsys.readouterr().out
        assert "=== BASIC VERIFICATION ===" in output
        # Check that status entries are printed (symbol is platform-dependent)
        assert "[OK]" in output or "✓" in output


class TestVerifyLabelMap:
    """Tests for label map coverage."""

    def test_mcp_adapter_labels_in_map(self) -> None:
        """Label map contains entries for MCP adapter checks."""
        assert "mcp_adapters" in _LABEL_MAP
        assert "langgraph" in _LABEL_MAP


def _mcp_probes(
    tmp_path: Path,
    *,
    langchain: bool = False,
    claude_mcp: list[ClaudeMCPStatus] | None = None,
) -> VerifyProbes:
    """Fake probes with a real, well-formed ``.mcp.json`` in *tmp_path*.

    Args:
        tmp_path: Project directory; ``.mcp.json`` is written there.
        langchain: Make LangChain the active provider instead of Claude.
        claude_mcp: What ``parse_claude_mcp_list`` returns.
    """
    path = tmp_path / ".mcp.json"
    path.write_text(_MCP_JSON, encoding="utf-8")
    provider = ("langchain", "config.toml") if langchain else ("claude", "default")
    return fake_probes(
        resolve_llm_method=MagicMock(return_value=provider),
        resolve_mcp_config_path=MagicMock(return_value=str(path)),
        verify_claude=MagicMock(return_value=_claude_ok()),
        verify_langchain=MagicMock(return_value=_langchain_ok()),
        find_claude_executable=MagicMock(return_value=None),
        verify_mcp_servers=MagicMock(return_value=_mcp_ok()),
        prepare_llm_environment=MagicMock(return_value={"K": "V"}),
        parse_claude_mcp_list=MagicMock(return_value=claude_mcp),
        verify_mlflow=MagicMock(return_value=_mlflow_not_installed()),
    )


class TestProviderAwareMcpSections:
    """Integration tests for provider-aware MCP section ordering."""

    def test_claude_provider_shows_claude_mcp_section_first(
        self, capsys: pytest.CaptureFixture[str], tmp_path: Path
    ) -> None:
        """'via Claude Code' appears before 'via langchain-mcp-adapters'."""
        probes = _mcp_probes(tmp_path, claude_mcp=_connected())
        run_verify(probes, project_dir=str(tmp_path))
        output = capsys.readouterr().out
        claude_pos = output.index("via Claude Code")
        lc_pos = output.index("via langchain-mcp-adapters")
        assert claude_pos < lc_pos

    def test_langchain_provider_shows_langchain_section_first(
        self, capsys: pytest.CaptureFixture[str], tmp_path: Path
    ) -> None:
        """'via langchain-mcp-adapters' appears before 'via Claude Code'."""
        probes = _mcp_probes(tmp_path, langchain=True, claude_mcp=_connected())
        run_verify(probes, project_dir=str(tmp_path))
        output = capsys.readouterr().out
        lc_pos = output.index("via langchain-mcp-adapters")
        claude_pos = output.index("via Claude Code")
        assert lc_pos < claude_pos

    def test_claude_mcp_section_shows_for_completeness_when_langchain_active(
        self, capsys: pytest.CaptureFixture[str], tmp_path: Path
    ) -> None:
        """Claude MCP section shows 'for completeness' when langchain is active."""
        probes = _mcp_probes(tmp_path, langchain=True, claude_mcp=_connected())
        run_verify(probes, project_dir=str(tmp_path))
        output = capsys.readouterr().out
        # The Claude section should have "for completeness"
        assert "via Claude Code — for completeness" in output

    def test_claude_mcp_failure_when_not_active_does_not_exit_1(
        self, tmp_path: Path
    ) -> None:
        """Exit code 0 when claude MCP fails but langchain is active."""
        failed = [
            ClaudeMCPStatus(
                name="mcp-tools-py", status_text="Failed to start", ok=False
            ),
        ]
        probes = _mcp_probes(tmp_path, langchain=True, claude_mcp=failed)
        exit_code = run_verify(probes, project_dir=str(tmp_path))
        assert exit_code == 0


class TestClaudeMcpParserFailedExitCode:
    """Test that verify exits 1 when the Claude MCP list parser fails."""

    def test_claude_active_mcp_parser_failed_exit_1(self, tmp_path: Path) -> None:
        """Exit 1 when parse_claude_mcp_list returns None and claude is active."""
        probes = _mcp_probes(tmp_path, claude_mcp=None)
        exit_code = run_verify(probes, project_dir=str(tmp_path))
        assert exit_code == 1


def test_package_does_not_export_execute_verify() -> None:
    """The verify package is docstring-only; callers import from ``command``."""
    import mcp_coder.cli.commands.verify as verify_pkg

    assert not hasattr(verify_pkg, "execute_verify")
