"""Tests for MCP server health check integration in verify."""

import json
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from mcp_coder.cli.commands.verify.probes import VerifyProbes

from .conftest import (
    _langchain_ok,
    _minimal_llm_response,
    _mlflow_not_installed,
    fake_probes,
    run_verify,
)


def _mcp_ok() -> dict[str, Any]:
    return {
        "servers": {
            "mcp-tools-py": {"ok": True, "value": "5 tools available", "tools": 5},
        },
        "overall_ok": True,
    }


def _langchain_probes(**overrides: Any) -> VerifyProbes:
    """Fake probes with LangChain active, LangChain OK and MLflow not installed."""
    defaults: dict[str, Any] = {
        "resolve_llm_method": MagicMock(return_value=("langchain", "config.toml")),
        "verify_langchain": MagicMock(return_value=_langchain_ok()),
        "find_claude_executable": MagicMock(return_value=None),
        "verify_mlflow": MagicMock(return_value=_mlflow_not_installed()),
        "prompt_llm": MagicMock(return_value=_minimal_llm_response()),
    }
    return fake_probes(**{**defaults, **overrides})


class TestMcpServersInVerify:
    """Tests for MCP server health check integration in verify."""

    def test_mcp_servers_displayed_when_config_present(
        self,
        capsys: pytest.CaptureFixture[str],
        tmp_path: Path,
    ) -> None:
        """MCP SERVERS section shown when mcp_config is present."""
        mcp_json = tmp_path / ".mcp.json"
        mcp_json.write_text(
            json.dumps({"mcpServers": {"mcp-tools-py": {"command": "mcp-tools-py"}}}),
            encoding="utf-8",
        )
        mcp_servers = MagicMock(return_value=_mcp_ok())
        probes = _langchain_probes(
            resolve_mcp_config_path=MagicMock(return_value=str(mcp_json)),
            prepare_llm_environment=MagicMock(return_value={"K": "V"}),
            verify_mcp_servers=mcp_servers,
        )

        run_verify(probes, mcp_config=".mcp.json", project_dir=str(tmp_path))
        output = capsys.readouterr().out

        assert "MCP SERVERS" in output
        assert "mcp-tools-py" in output
        assert "5 tools available" in output
        mcp_servers.assert_called_once_with(str(mcp_json), env_vars={"K": "V"})

    def test_mcp_servers_skipped_when_no_config(
        self,
        capsys: pytest.CaptureFixture[str],
        tmp_path: Path,
    ) -> None:
        """MCP SERVERS section hidden when no MCP config."""
        mcp_servers = MagicMock()
        probes = _langchain_probes(
            resolve_mcp_config_path=MagicMock(return_value=None),
            verify_mcp_servers=mcp_servers,
        )

        run_verify(probes, project_dir=str(tmp_path))
        output = capsys.readouterr().out

        assert "MCP SERVERS" not in output
        mcp_servers.assert_not_called()
