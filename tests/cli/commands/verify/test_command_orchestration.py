"""Tests for the verify CLI orchestrator (Step 5 & 6)."""

import datetime
import json
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from mcp_coder.cli.commands.verify.probes import VerifyProbes

from .conftest import (
    _claude_ok,
    _langchain_fail,
    _langchain_ok,
    _mcp_servers_ok,
    _minimal_llm_response,
    _mlflow_enabled_broken,
    _mlflow_not_installed,
    _mlflow_ok,
    fake_probes,
    run_verify,
)

_MCP_JSON = json.dumps({"mcpServers": {"mcp-tools-py": {"command": "mcp-tools-py"}}})


def _claude_probes(**overrides: Any) -> VerifyProbes:
    """Fake probes with Claude active, Claude OK and MLflow not installed."""
    defaults: dict[str, Any] = {
        "resolve_llm_method": MagicMock(return_value=("claude", "default")),
        "verify_claude": MagicMock(return_value=_claude_ok()),
        "verify_mlflow": MagicMock(return_value=_mlflow_not_installed()),
        "prompt_llm": MagicMock(return_value=_minimal_llm_response()),
    }
    return fake_probes(**{**defaults, **overrides})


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


def _write_mcp_json(tmp_path: Path) -> str:
    """Write a well-formed ``.mcp.json`` into *tmp_path*; return its path."""
    path = tmp_path / ".mcp.json"
    path.write_text(_MCP_JSON, encoding="utf-8")
    return str(path)


class TestVerifyOrchestration:
    """Tests for the verify CLI orchestrator."""

    def test_all_sections_printed(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """LLM PROVIDER and MLFLOW sections appear; no BASIC VERIFICATION when langchain."""
        probes = _langchain_probes(verify_mlflow=MagicMock(return_value=_mlflow_ok()))

        run_verify(probes, project_dir=str(tmp_path))
        output = capsys.readouterr().out

        assert "BASIC VERIFICATION" not in output
        assert "LLM PROVIDER" in output
        assert "MLFLOW" in output

    def test_exit_0_when_active_provider_works(self, tmp_path: Path) -> None:
        """Exit 0 when active provider (claude) succeeds."""
        result = run_verify(_claude_probes(), project_dir=str(tmp_path))

        assert result == 0

    def test_exit_1_when_active_provider_fails(self, tmp_path: Path) -> None:
        """Exit 1 when active provider (langchain) fails."""
        probes = _langchain_probes(
            verify_langchain=MagicMock(return_value=_langchain_fail())
        )

        result = run_verify(probes, project_dir=str(tmp_path))

        assert result == 1

    def test_exit_1_when_mlflow_enabled_but_misconfigured(self, tmp_path: Path) -> None:
        """Exit 1 when MLflow is enabled and has errors."""
        probes = _claude_probes(
            verify_mlflow=MagicMock(return_value=_mlflow_enabled_broken())
        )

        result = run_verify(probes, project_dir=str(tmp_path))

        assert result == 1

    def test_exit_0_when_mlflow_not_installed(self, tmp_path: Path) -> None:
        """Exit 0 when MLflow not installed (informational)."""
        result = run_verify(_claude_probes(), project_dir=str(tmp_path))

        assert result == 0

    def test_claude_informational_when_langchain_active(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Claude one-liner shown when langchain active and CLI found."""
        probes = _langchain_probes(
            find_claude_executable=MagicMock(return_value="/usr/bin/claude")
        )

        result = run_verify(probes, project_dir=str(tmp_path))

        assert result == 0
        output = capsys.readouterr().out
        assert "Claude CLI: available at /usr/bin/claude" in output
        assert "BASIC VERIFICATION" not in output

    def test_check_models_passed_to_langchain(self, tmp_path: Path) -> None:
        """--check-models flag forwarded to verify_langchain."""
        verify_langchain = MagicMock(return_value=_langchain_ok())
        probes = _langchain_probes(verify_langchain=verify_langchain)

        run_verify(probes, project_dir=str(tmp_path), check_models=True)

        verify_langchain.assert_called_once_with(
            check_models=True, mcp_config_path=None
        )

    def test_langchain_not_called_when_claude_active(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """verify_langchain is not called when provider is claude."""
        verify_langchain = MagicMock(return_value=_langchain_ok())
        probes = _claude_probes(verify_langchain=verify_langchain)

        run_verify(probes, project_dir=str(tmp_path))

        verify_langchain.assert_not_called()
        output = capsys.readouterr().out
        assert "uses Claude CLI" in output

    def test_test_prompt_displayed_in_output(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Test prompt result line appears in LLM PROVIDER section."""
        run_verify(_claude_probes(), project_dir=str(tmp_path))
        output = capsys.readouterr().out

        assert "Test prompt" in output
        assert "responded OK" in output

    def test_test_prompt_failure_does_not_raise(self, tmp_path: Path) -> None:
        """execute_verify() continues when prompt_llm raises."""
        probes = _claude_probes(prompt_llm=MagicMock(side_effect=Exception("timeout")))

        result = run_verify(probes, project_dir=str(tmp_path))

        assert isinstance(result, int)

    def test_since_timestamp_passed_to_verify_mlflow(self, tmp_path: Path) -> None:
        """verify_mlflow() is called with since= (a UTC datetime)."""
        mock_mlflow = MagicMock(return_value=_mlflow_not_installed())
        probes = _claude_probes(verify_mlflow=mock_mlflow)

        run_verify(probes, project_dir=str(tmp_path))

        mock_mlflow.assert_called_once()
        call_kwargs = mock_mlflow.call_args
        since_arg = call_kwargs.kwargs.get("since") or call_kwargs[1].get("since")
        assert isinstance(since_arg, datetime.datetime)
        assert since_arg.tzinfo is not None  # UTC-aware

    def test_prompt_llm_receives_mcp_config_and_project_dir(
        self, tmp_path: Path
    ) -> None:
        """prompt_llm is called with mcp_config, project_dir and inject_prompts."""
        mcp_path = _write_mcp_json(tmp_path)
        mock_prompt_llm = MagicMock(return_value=_minimal_llm_response())
        probes = _langchain_probes(
            prompt_llm=mock_prompt_llm,
            resolve_mcp_config_path=MagicMock(return_value=mcp_path),
            verify_mcp_servers=MagicMock(
                return_value={
                    "servers": {
                        "mcp-tools-py": {"ok": True, "value": "5 tools", "tools": 5}
                    },
                    "overall_ok": True,
                }
            ),
            verify_config=MagicMock(return_value={"entries": [], "has_error": False}),
        )

        run_verify(probes, mcp_config=".mcp.json", project_dir=str(tmp_path))

        # Find the test prompt call ("Reply with OK")
        test_prompt_calls = [
            c for c in mock_prompt_llm.call_args_list if c[0][0] == "Reply with OK"
        ]
        assert len(test_prompt_calls) == 1
        call_kwargs = test_prompt_calls[0][1]
        assert call_kwargs["mcp_config"] == mcp_path
        assert Path(call_kwargs["project_dir"]) == tmp_path.resolve()
        # The LLM check deliberately sends the merged system + project prompt.
        assert call_kwargs["inject_prompts"] is True

    def test_list_mcp_tools_flag_passed_to_format(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """--list-mcp-tools renders each tool on its own indented line."""
        mcp_path = _write_mcp_json(tmp_path)
        servers = _mcp_servers_ok()
        tool_names = servers["servers"]["mcp-tools-py"]["tool_names"]

        def tool_lines(output: str) -> list[str]:
            """The lines that hold one tool name and its description."""
            return [
                line
                for line in output.splitlines()
                for name, desc in tool_names
                if line.startswith(f"    {name} ") and line.endswith(desc)
            ]

        def probes() -> VerifyProbes:
            return _langchain_probes(
                resolve_mcp_config_path=MagicMock(return_value=mcp_path),
                verify_mcp_servers=MagicMock(return_value=servers),
            )

        run_verify(
            probes(),
            project_dir=str(tmp_path),
            list_mcp_tools=True,
            mcp_config=".mcp.json",
        )
        assert len(tool_lines(capsys.readouterr().out)) == len(tool_names)

        # Control: without the flag the tools stay on the server row.
        run_verify(probes(), project_dir=str(tmp_path), mcp_config=".mcp.json")
        assert tool_lines(capsys.readouterr().out) == []

    def test_github_section_renders_diagnostics(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """api_base_url row and token_fingerprint suffix appear in rendered output."""
        github_with_diagnostics: dict[str, Any] = {
            "api_base_url": {"ok": True, "value": "https://api.example.ghe.com"},
            "token_configured": {
                "ok": True,
                "value": "configured (scopes: repo)",
                "token_source": "config",
                "token_fingerprint": "ghp_...a3f9",
            },
            "overall_ok": True,
        }
        probes = _claude_probes(
            verify_github=MagicMock(return_value=github_with_diagnostics)
        )

        run_verify(probes, project_dir=str(tmp_path))
        output = capsys.readouterr().out
        url_row = next(line for line in output.splitlines() if "API base URL" in line)
        assert url_row.split()[-1] == "https://api.example.ghe.com"
        assert "ghp_...a3f9" in output

    def test_github_section_renders_permission_probes(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """[Permissions] subsection reaches end-to-end rendered output."""
        github_with_permissions: dict[str, Any] = {
            "perm_contents_read": {"ok": True, "value": "granted"},
            "perm_administration_read": {"ok": True, "value": "granted"},
            "perm_pull_requests_read": {"ok": True, "value": "granted"},
            "perm_issues_read": {"ok": True, "value": "granted"},
            "perm_workflows_read": {
                "ok": False,
                "value": "denied",
                "error": "https://docs.github.com/...#workflows",
                "severity": "warning",
            },
            "perm_statuses_read": {"ok": True, "value": "granted"},
            "overall_ok": True,
        }
        probes = _claude_probes(
            verify_github=MagicMock(return_value=github_with_permissions)
        )

        run_verify(probes, project_dir=str(tmp_path))
        output = capsys.readouterr().out
        assert "[Permissions]" in output
        assert "Actions: Read" in output


class TestVerifyTestPromptFailure:
    """Tests for improved test prompt failure output (Step 5A)."""

    def test_connection_error_shows_category(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """ConnectionResetError shows classified category, not raw traceback."""
        probes = _claude_probes(
            prompt_llm=MagicMock(
                side_effect=ConnectionResetError("Connection reset by peer")
            )
        )

        run_verify(probes, project_dir=str(tmp_path))
        output = capsys.readouterr().out

        assert "FAILED" in output
        assert "connection-reset" in output
        # Should NOT contain the raw exception message
        assert "Connection reset by peer" not in output

    def test_non_connection_error_shows_type_and_message(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Non-connection errors show type(exc).__name__: str(exc) directly."""
        probes = _claude_probes(prompt_llm=MagicMock(side_effect=RuntimeError("oops")))

        run_verify(probes, project_dir=str(tmp_path))
        output = capsys.readouterr().out

        assert "FAILED" in output
        assert "RuntimeError: oops" in output

    def test_failure_shows_debug_hint(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Failure output includes --debug hint."""
        probes = _claude_probes(prompt_llm=MagicMock(side_effect=RuntimeError("fail")))

        run_verify(probes, project_dir=str(tmp_path))
        output = capsys.readouterr().out

        assert "Run with --debug for detailed diagnostics." in output

    def test_oserror_shows_category(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """OSError with WinError 10054 uses classify_connection_error."""
        exc = OSError(10054, "An existing connection was forcibly closed")
        probes = _claude_probes(prompt_llm=MagicMock(side_effect=exc))

        run_verify(probes, project_dir=str(tmp_path))
        output = capsys.readouterr().out

        assert "FAILED" in output
        assert "connection-reset" in output
