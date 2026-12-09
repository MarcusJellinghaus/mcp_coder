"""Tests for the verify orchestrator's MCP server checks across providers."""

from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.cli.commands.verify import execute_verify
from mcp_coder.cli.commands.verify_formatting import _format_mcp_section
from mcp_coder.utils.mcp_verification import ClaudeMCPStatus

from .conftest import (
    _LC_VERIFY,
    _SMOKE_ROW,
    _VERIFY,
    _claude_ok,
    _github_ok_default,
    _make_args,
    _mcp_servers_fail,
    _mcp_servers_ok,
    _minimal_llm_response,
    _mlflow_not_installed,
)


class TestVerifyMcpAllProviders:
    """Tests for provider-independent MCP verification + ImportError handling."""

    @pytest.fixture(autouse=True)
    def _mock_resolve_mcp(self) -> Any:
        """Default: resolve_mcp_config_path returns None (no MCP config)."""
        with patch(f"{_VERIFY}.resolve_mcp_config_path", return_value=None):
            yield

    @pytest.fixture(autouse=True)
    def _mock_validate_mcp(self) -> Any:
        """Default: treat any resolved (fake) .mcp.json as well-formed.

        These tests exercise downstream MCP health checks with fake config
        paths; mocking the validator prevents the hard-fail short-circuit from
        skipping them. Harmless when resolve returns None (never called).
        """
        with patch(
            f"{_VERIFY}._validate_mcp_config",
            return_value=(True, "well-formed", []),
        ):
            yield

    @pytest.fixture(autouse=True)
    def _mock_github(self) -> Any:
        """Default: verify_github returns neutral ok result."""
        with patch(f"{_VERIFY}.verify_github", return_value=_github_ok_default()):
            yield

    @patch(f"{_VERIFY}.log_to_mlflow", create=True)
    @patch(f"{_VERIFY}.prompt_llm")
    @patch(f"{_VERIFY}.resolve_mcp_config_path", return_value="/fake/.mcp.json")
    @patch(f"{_VERIFY}.verify_mlflow")
    @patch(f"{_VERIFY}.verify_claude")
    @patch(f"{_VERIFY}.resolve_llm_method")
    def test_mcp_config_resolved_for_claude_provider(
        self,
        mock_provider: MagicMock,
        mock_claude: MagicMock,
        mock_mlflow: MagicMock,
        mock_resolve_mcp: MagicMock,
        mock_prompt_llm: MagicMock,
        _mock_log_mlflow: MagicMock,
    ) -> None:
        """resolve_mcp_config_path is called regardless of provider."""
        mock_provider.return_value = ("claude", "default")
        mock_claude.return_value = _claude_ok()
        mock_mlflow.return_value = _mlflow_not_installed()
        mock_prompt_llm.return_value = _minimal_llm_response()

        with patch(f"{_LC_VERIFY}.verify_mcp_servers") as mock_mcp:
            mock_mcp.return_value = _mcp_servers_ok()
            execute_verify(_make_args(mcp_config=".mcp.json"))

        mock_resolve_mcp.assert_called_once()

    @patch(
        f"{_VERIFY}._run_mcp_edit_smoke_test",
        return_value=_SMOKE_ROW,
    )
    @patch(f"{_VERIFY}.parse_claude_mcp_list")
    @patch(f"{_VERIFY}.prepare_llm_environment", return_value={"K": "V"})
    @patch(f"{_VERIFY}.log_to_mlflow", create=True)
    @patch(f"{_VERIFY}.prompt_llm")
    @patch(f"{_VERIFY}.resolve_mcp_config_path", return_value="/fake/.mcp.json")
    @patch(f"{_LC_VERIFY}.verify_mcp_servers")
    @patch(f"{_VERIFY}.verify_mlflow")
    @patch(f"{_VERIFY}.verify_claude")
    @patch(f"{_VERIFY}.resolve_llm_method")
    def test_mcp_servers_checked_for_claude_provider(
        self,
        mock_provider: MagicMock,
        mock_claude: MagicMock,
        mock_mlflow: MagicMock,
        mock_mcp_servers: MagicMock,
        mock_resolve_mcp: MagicMock,
        mock_prompt_llm: MagicMock,
        _mock_log_mlflow: MagicMock,
        _mock_prepare_env: MagicMock,
        _mock_claude_mcp: MagicMock,
        mock_smoke_test: MagicMock,
    ) -> None:
        """verify_mcp_servers is called when provider is claude and MCP config exists."""
        mock_provider.return_value = ("claude", "default")
        mock_claude.return_value = _claude_ok()
        mock_mlflow.return_value = _mlflow_not_installed()
        mock_prompt_llm.return_value = _minimal_llm_response()
        mock_mcp_servers.return_value = _mcp_servers_ok()

        execute_verify(_make_args(mcp_config=".mcp.json"))

        mock_mcp_servers.assert_called_once_with("/fake/.mcp.json", env_vars={"K": "V"})

    @patch(
        f"{_VERIFY}._run_mcp_edit_smoke_test",
        return_value=_SMOKE_ROW,
    )
    @patch(f"{_VERIFY}.parse_claude_mcp_list")
    @patch(f"{_VERIFY}.prepare_llm_environment", return_value={"K": "V"})
    @patch(f"{_VERIFY}.log_to_mlflow", create=True)
    @patch(f"{_VERIFY}.prompt_llm")
    @patch(f"{_VERIFY}.resolve_mcp_config_path", return_value="/fake/.mcp.json")
    @patch(f"{_VERIFY}.verify_mlflow")
    @patch(f"{_VERIFY}.verify_claude")
    @patch(f"{_VERIFY}.resolve_llm_method")
    def test_mcp_import_error_shows_info_message(
        self,
        mock_provider: MagicMock,
        mock_claude: MagicMock,
        mock_mlflow: MagicMock,
        mock_resolve_mcp: MagicMock,
        mock_prompt_llm: MagicMock,
        _mock_log_mlflow: MagicMock,
        mock_env: MagicMock,
        mock_parse: MagicMock,
        mock_smoke_test: MagicMock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """ImportError from verify_mcp_servers prints info message and skips."""
        mock_provider.return_value = ("claude", "default")
        mock_claude.return_value = _claude_ok()
        mock_mlflow.return_value = _mlflow_not_installed()
        mock_prompt_llm.return_value = _minimal_llm_response()
        mock_parse.return_value = [
            ClaudeMCPStatus(name="mcp-tools-py", status_text="Connected", ok=True),
        ]

        with patch(
            f"{_LC_VERIFY}.verify_mcp_servers",
            side_effect=ImportError("No module named 'langchain_mcp_adapters'"),
        ):
            result = execute_verify(_make_args(mcp_config=".mcp.json"))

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

    @patch(
        f"{_VERIFY}._run_mcp_edit_smoke_test",
        return_value=_SMOKE_ROW,
    )
    @patch(f"{_VERIFY}.parse_claude_mcp_list")
    @patch(f"{_VERIFY}.prepare_llm_environment", return_value={"K": "V"})
    @patch(f"{_VERIFY}.log_to_mlflow", create=True)
    @patch(f"{_VERIFY}.prompt_llm")
    @patch(f"{_VERIFY}.resolve_mcp_config_path", return_value="/fake/.mcp.json")
    @patch(f"{_LC_VERIFY}.verify_mcp_servers")
    @patch(f"{_VERIFY}.verify_mlflow")
    @patch(f"{_VERIFY}.verify_claude")
    @patch(f"{_VERIFY}.resolve_llm_method")
    def test_mcp_failure_informational_for_claude(
        self,
        mock_provider: MagicMock,
        mock_claude: MagicMock,
        mock_mlflow: MagicMock,
        mock_mcp_servers: MagicMock,
        mock_resolve_mcp: MagicMock,
        mock_prompt_llm: MagicMock,
        _mock_log_mlflow: MagicMock,
        mock_env: MagicMock,
        mock_parse: MagicMock,
        mock_smoke_test: MagicMock,
    ) -> None:
        """MCP failure does not affect exit code when provider is claude."""
        mock_provider.return_value = ("claude", "default")
        mock_claude.return_value = _claude_ok()
        mock_mlflow.return_value = _mlflow_not_installed()
        mock_prompt_llm.return_value = _minimal_llm_response()
        mock_mcp_servers.return_value = _mcp_servers_fail()
        mock_parse.return_value = [
            ClaudeMCPStatus(name="mcp-tools-py", status_text="Connected", ok=True),
        ]

        result = execute_verify(_make_args(mcp_config=".mcp.json"))

        assert result == 0  # MCP failure is informational for non-langchain

    @patch(f"{_VERIFY}._run_mcp_edit_smoke_test")
    @patch(f"{_VERIFY}.log_to_mlflow", create=True)
    @patch(f"{_VERIFY}.prompt_llm")
    @patch(f"{_VERIFY}.resolve_mcp_config_path", return_value="/fake/.mcp.json")
    @patch(f"{_LC_VERIFY}.verify_mcp_servers")
    @patch(f"{_VERIFY}.verify_mlflow")
    @patch(f"{_VERIFY}.verify_claude")
    @patch(f"{_VERIFY}.resolve_llm_method")
    def test_mcp_edit_smoke_test_runs_for_claude_provider(
        self,
        mock_provider: MagicMock,
        mock_claude: MagicMock,
        mock_mlflow: MagicMock,
        mock_mcp_servers: MagicMock,
        mock_resolve_mcp: MagicMock,
        mock_prompt_llm: MagicMock,
        _mock_log_mlflow: MagicMock,
        mock_smoke_test: MagicMock,
    ) -> None:
        """_run_mcp_edit_smoke_test is called for claude provider when MCP config exists."""
        mock_provider.return_value = ("claude", "default")
        mock_claude.return_value = _claude_ok()
        mock_mlflow.return_value = _mlflow_not_installed()
        mock_prompt_llm.return_value = _minimal_llm_response()
        mock_mcp_servers.return_value = _mcp_servers_ok()
        mock_smoke_test.return_value = _SMOKE_ROW

        execute_verify(_make_args(mcp_config=".mcp.json"))

        mock_smoke_test.assert_called_once()
        call_kwargs = mock_smoke_test.call_args
        assert call_kwargs[0][2] == "/fake/.mcp.json"  # mcp_config arg

    @patch(
        f"{_VERIFY}._run_mcp_edit_smoke_test",
        return_value=_SMOKE_ROW,
    )
    @patch(f"{_VERIFY}.parse_claude_mcp_list", return_value=[])
    @patch(
        f"{_VERIFY}.prepare_llm_environment",
        return_value={
            "MCP_CODER_PROJECT_DIR": "/proj",
            "MCP_CODER_VENV_DIR": "/venv",
            "MCP_CODER_VENV_PATH": "/venv/Scripts",
        },
    )
    @patch(f"{_VERIFY}.log_to_mlflow", create=True)
    @patch(f"{_VERIFY}.prompt_llm")
    @patch(f"{_VERIFY}.resolve_mcp_config_path", return_value="/fake/.mcp.json")
    @patch(f"{_LC_VERIFY}.verify_mcp_servers")
    @patch(f"{_VERIFY}.verify_mlflow")
    @patch(f"{_VERIFY}.verify_claude")
    @patch(f"{_VERIFY}.resolve_llm_method")
    def test_env_vars_passed_to_smoke_test_and_test_prompt(
        self,
        mock_provider: MagicMock,
        mock_claude: MagicMock,
        mock_mlflow: MagicMock,
        mock_mcp_servers: MagicMock,
        mock_resolve_mcp: MagicMock,
        mock_prompt_llm: MagicMock,
        _mock_log_mlflow: MagicMock,
        _mock_prepare_env: MagicMock,
        _mock_claude_mcp: MagicMock,
        mock_smoke_test: MagicMock,
    ) -> None:
        """env_vars from prepare_llm_environment flow to smoke test + test prompt.

        Without these, MCP servers can't expand ${MCP_CODER_VENV_PATH} etc. in
        .mcp.json, mirroring the env that icoder threads through RuntimeInfo.
        """
        mock_provider.return_value = ("claude", "default")
        mock_claude.return_value = _claude_ok()
        mock_mlflow.return_value = _mlflow_not_installed()
        mock_prompt_llm.return_value = _minimal_llm_response()
        mock_mcp_servers.return_value = _mcp_servers_ok()

        execute_verify(_make_args(mcp_config=".mcp.json"))

        expected_env = {
            "MCP_CODER_PROJECT_DIR": "/proj",
            "MCP_CODER_VENV_DIR": "/venv",
            "MCP_CODER_VENV_PATH": "/venv/Scripts",
        }
        # Smoke test received env_vars (kwarg)
        smoke_kwargs = mock_smoke_test.call_args.kwargs
        assert smoke_kwargs.get("env_vars") == expected_env
        # Unified test prompt received env_vars (kwarg)
        prompt_kwargs = mock_prompt_llm.call_args.kwargs
        assert prompt_kwargs.get("env_vars") == expected_env
