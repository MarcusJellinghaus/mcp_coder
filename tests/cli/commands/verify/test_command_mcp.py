"""Tests for the verify orchestrator's MCP server checks across providers."""

import json
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from mcp_coder.cli.commands.verify.mcp import _format_mcp_section
from mcp_coder.cli.commands.verify.probes import VerifyProbes
from mcp_coder.utils.mcp_verification import ClaudeMCPStatus

from .conftest import (
    _SMOKE_ROW,
    _claude_ok,
    _langchain_ok,
    _mcp_servers_fail,
    _mcp_servers_ok,
    _minimal_llm_response,
    _mlflow_not_installed,
    fake_probes,
    run_verify,
)

_MCP_JSON = json.dumps({"mcpServers": {"mcp-tools-py": {"command": "mcp-tools-py"}}})


def _write_mcp_json(tmp_path: Path) -> str:
    """Write a well-formed ``.mcp.json`` into *tmp_path*; return its path."""
    path = tmp_path / ".mcp.json"
    path.write_text(_MCP_JSON, encoding="utf-8")
    return str(path)


def _claude_probes(mcp_json: str, **overrides: Any) -> VerifyProbes:
    """Fake probes: Claude active and OK, MLflow not installed, *mcp_json* resolved."""
    defaults: dict[str, Any] = {
        "resolve_llm_method": MagicMock(return_value=("claude", "default")),
        "verify_claude": MagicMock(return_value=_claude_ok()),
        "verify_mlflow": MagicMock(return_value=_mlflow_not_installed()),
        "prompt_llm": MagicMock(return_value=_minimal_llm_response()),
        "resolve_mcp_config_path": MagicMock(return_value=mcp_json),
        "verify_mcp_servers": MagicMock(return_value=_mcp_servers_ok()),
    }
    return fake_probes(**{**defaults, **overrides})


class TestVerifyMcpAllProviders:
    """Tests for provider-independent MCP verification + ImportError handling."""

    def test_mcp_config_resolved_for_claude_provider(self, tmp_path: Path) -> None:
        """resolve_mcp_config_path is called regardless of provider."""
        mcp_json = _write_mcp_json(tmp_path)
        resolve_mcp = MagicMock(return_value=mcp_json)
        probes = _claude_probes(mcp_json, resolve_mcp_config_path=resolve_mcp)

        run_verify(probes, project_dir=str(tmp_path), mcp_config=".mcp.json")

        resolve_mcp.assert_called_once()

    def test_mcp_servers_checked_for_claude_provider(self, tmp_path: Path) -> None:
        """verify_mcp_servers is called when provider is claude and MCP config exists."""
        mcp_json = _write_mcp_json(tmp_path)
        mcp_servers = MagicMock(return_value=_mcp_servers_ok())
        probes = _claude_probes(
            mcp_json,
            prepare_llm_environment=MagicMock(return_value={"K": "V"}),
            verify_mcp_servers=mcp_servers,
        )

        run_verify(probes, project_dir=str(tmp_path), mcp_config=".mcp.json")

        mcp_servers.assert_called_once_with(mcp_json, env_vars={"K": "V"})

    def test_mcp_import_error_shows_info_message(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """ImportError from verify_mcp_servers prints info message and skips."""
        probes = _claude_probes(
            _write_mcp_json(tmp_path),
            prepare_llm_environment=MagicMock(return_value={"K": "V"}),
            parse_claude_mcp_list=MagicMock(
                return_value=[
                    ClaudeMCPStatus(
                        name="mcp-tools-py", status_text="Connected", ok=True
                    ),
                ]
            ),
            verify_mcp_servers=MagicMock(
                side_effect=ImportError("No module named 'langchain_mcp_adapters'")
            ),
        )

        result = run_verify(probes, project_dir=str(tmp_path), mcp_config=".mcp.json")

        output = capsys.readouterr().out
        assert "server health check skipped" in output
        assert "langchain-mcp-adapters not installed" in output
        assert 'pip install "mcp-coder[langchain-base]"' in output
        assert result == 0  # informational only for claude

    def test_mcp_section_header_includes_library_name(self) -> None:
        """_format_mcp_section header contains library name."""
        symbols = {"success": "✓", "failure": "✗", "warning": "⚠"}
        mcp_result = _mcp_servers_ok()
        title, _lines = _format_mcp_section(mcp_result, symbols)
        assert "MCP SERVERS (via langchain-mcp-adapters)" in title

    def test_mcp_failure_informational_for_claude(self, tmp_path: Path) -> None:
        """MCP failure does not affect exit code when provider is claude."""
        probes = _claude_probes(
            _write_mcp_json(tmp_path),
            prepare_llm_environment=MagicMock(return_value={"K": "V"}),
            verify_mcp_servers=MagicMock(return_value=_mcp_servers_fail()),
            parse_claude_mcp_list=MagicMock(
                return_value=[
                    ClaudeMCPStatus(
                        name="mcp-tools-py", status_text="Connected", ok=True
                    ),
                ]
            ),
        )

        result = run_verify(probes, project_dir=str(tmp_path), mcp_config=".mcp.json")

        assert result == 0  # MCP failure is informational for non-langchain

    def test_mcp_edit_smoke_test_runs_for_claude_provider(self, tmp_path: Path) -> None:
        """The MCP edit smoke test runs for claude provider when MCP config exists."""
        mcp_json = _write_mcp_json(tmp_path)
        smoke = MagicMock(return_value=_SMOKE_ROW)
        probes = _claude_probes(mcp_json, mcp_edit_smoke=smoke)

        run_verify(probes, project_dir=str(tmp_path), mcp_config=".mcp.json")

        smoke.assert_called_once()
        assert smoke.call_args[0][2] == mcp_json  # mcp_config arg

    def test_mcp_config_row_shows_checked_file_name(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """The MCP CONFIG row is labelled with the resolved file's name."""
        path = tmp_path / ".mcp.linux.json"
        path.write_text(_MCP_JSON, encoding="utf-8")
        probes = _claude_probes(str(path))

        run_verify(probes, project_dir=str(tmp_path), mcp_config=".mcp.linux.json")

        lines = capsys.readouterr().out.splitlines()
        header = next(i for i, line in enumerate(lines) if "MCP CONFIG" in line)
        row = next(line for line in lines[header + 1 :] if ".mcp.linux.json" in line)
        assert "well-formed" in row

    def test_env_vars_passed_to_smoke_test_and_test_prompt(
        self, tmp_path: Path
    ) -> None:
        """env_vars from prepare_llm_environment flow to smoke test + test prompt.

        Without these, MCP servers can't expand ${MCP_CODER_VENV_PATH} etc. in
        .mcp.json, mirroring the env that icoder threads through RuntimeInfo.
        """
        expected_env = {
            "MCP_CODER_PROJECT_DIR": "/proj",
            "MCP_CODER_VENV_DIR": "/venv",
            "MCP_CODER_VENV_PATH": "/venv/Scripts",
        }
        smoke = MagicMock(return_value=_SMOKE_ROW)
        prompt_llm = MagicMock(return_value=_minimal_llm_response())
        probes = _claude_probes(
            _write_mcp_json(tmp_path),
            prepare_llm_environment=MagicMock(return_value=dict(expected_env)),
            mcp_edit_smoke=smoke,
            prompt_llm=prompt_llm,
        )

        run_verify(probes, project_dir=str(tmp_path), mcp_config=".mcp.json")

        # Smoke test received env_vars (kwarg)
        assert smoke.call_args.kwargs.get("env_vars") == expected_env
        # Unified test prompt received env_vars (kwarg)
        assert prompt_llm.call_args.kwargs.get("env_vars") == expected_env


class TestClaudeMcpListUnreadable:
    """``parse_claude_mcp_list`` returning ``None`` and the row that shows it."""

    def _run(
        self,
        tmp_path: Path,
        provider: str,
        content: str,
        capsys: pytest.CaptureFixture[str],
    ) -> tuple[int, str]:
        """Run verify against a real ``.mcp.json``; the parse yields None."""
        mcp_json = tmp_path / ".mcp.json"
        mcp_json.write_text(content, encoding="utf-8")
        probes = fake_probes(
            resolve_llm_method=MagicMock(return_value=(provider, "default")),
            verify_claude=MagicMock(return_value=_claude_ok()),
            verify_langchain=MagicMock(return_value=_langchain_ok()),
            verify_mlflow=MagicMock(return_value=_mlflow_not_installed()),
            parse_claude_mcp_list=MagicMock(return_value=None),
            resolve_mcp_config_path=MagicMock(return_value=str(mcp_json)),
            verify_mcp_servers=MagicMock(return_value=_mcp_servers_ok()),
        )
        result = run_verify(probes, mcp_config=str(mcp_json), project_dir=str(tmp_path))
        return result, capsys.readouterr().out

    _VALID = json.dumps({"mcpServers": {"srv": {"command": "x"}}})

    def test_claude_active_prints_err_row_exit_1(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Claude active: the unreadable list shows as an ``[ERR]`` row; exit 1."""
        result, output = self._run(tmp_path, "claude", self._VALID, capsys)
        lines = output.splitlines()

        header = next(
            i
            for i, line in enumerate(lines)
            if "=== MCP SERVERS (via Claude Code)" in line
        )
        row = next(line for line in lines[header:] if "claude mcp list" in line)
        assert "[ERR]" in row
        assert "could not be read (run with --debug for details)" in row
        assert "for completeness" not in lines[header]
        assert result == 1

    def test_langchain_active_prints_no_row(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """LangChain active: no Claude MCP section; the parse result is exit-neutral."""
        result, output = self._run(tmp_path, "langchain", self._VALID, capsys)

        assert "MCP SERVERS (via Claude Code" not in output
        assert "claude mcp list" not in output
        assert result == 0

    def test_malformed_config_prints_no_row(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """A malformed ``.mcp.json`` skips the parse: only MCP CONFIG's ``[ERR]``."""
        result, output = self._run(tmp_path, "claude", "{not json", capsys)

        config_row = next(line for line in output.splitlines() if ".mcp.json" in line)
        assert "[ERR]" in config_row
        assert "MCP SERVERS (via Claude Code" not in output
        assert "claude mcp list" not in output
        assert result == 1
