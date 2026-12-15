"""Tests for verify CLI orchestrator section wiring (config, git, github, claude)."""

import json
import logging
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from mcp_coder.cli.commands.verify.mcp import _DropUnexpandedWarnings
from mcp_coder.cli.commands.verify.probes import VerifyProbes
from mcp_coder.utils.mcp_verification import ClaudeMCPStatus

from .conftest import (
    _claude_ok,
    _github_ok_default,
    _langchain_fail,
    _langchain_ok,
    _mcp_servers_ok,
    _minimal_llm_response,
    _mlflow_not_installed,
    fake_probes,
    run_verify,
)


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
        "verify_github": MagicMock(return_value=_github_ok_default()),
    }
    return fake_probes(**{**defaults, **overrides})


class TestMcpConfigValidityRow:
    """Tests for the always-on MCP CONFIG validity row + hard-fail short-circuit."""

    @staticmethod
    def _write(tmp_path: Path, content: str) -> str:
        mcp_json = tmp_path / ".mcp.json"
        mcp_json.write_text(content, encoding="utf-8")
        return str(mcp_json)

    def _run(
        self,
        tmp_path: Path,
        content: str,
        capsys: pytest.CaptureFixture[str],
    ) -> tuple[int, str]:
        """Run verify against a real temp ``.mcp.json``; return (exit, output).

        The real parse runs against ``content``; the downstream MCP probes are
        fakes so the OK/WARN paths render cleanly (and, on hard-fail, are
        provably not reached).
        """
        mcp_json = self._write(tmp_path, content)
        probes = _claude_probes(
            verify_github=MagicMock(return_value=_github_ok_default()),
            parse_claude_mcp_list=MagicMock(
                return_value=[
                    ClaudeMCPStatus(
                        name="mcp-tools-py", status_text="Connected", ok=True
                    ),
                ]
            ),
            resolve_mcp_config_path=MagicMock(return_value=mcp_json),
            verify_mcp_servers=MagicMock(return_value=_mcp_servers_ok()),
        )
        result = run_verify(probes, project_dir=str(tmp_path), mcp_config=mcp_json)
        return result, capsys.readouterr().out

    @staticmethod
    def _header_index(lines: list[str], prefix: str) -> int:
        return next(i for i, line in enumerate(lines) if line.startswith(prefix))

    def test_valid_config_ok_row_before_mcp_servers(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """A valid config renders a ``[OK]`` row that precedes the MCP SERVERS section."""
        content = json.dumps({"mcpServers": {"srv": {"command": "x"}}})
        result, output = self._run(tmp_path, content, capsys)
        lines = output.splitlines()

        config_row = next(line for line in lines if ".mcp.json" in line)
        assert "[OK]" in config_row
        assert "well-formed" in config_row

        # The validity header prints before the MCP SERVERS health-check section.
        config_hdr = self._header_index(lines, "=== MCP CONFIG =")
        servers_hdr = self._header_index(lines, "=== MCP SERVERS")
        assert config_hdr < servers_hdr
        assert result == 0

    def test_malformed_config_err_row_exit_1(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """A malformed config surfaces a ``[ERR]`` row (not swallowed) and exit 1."""
        result, output = self._run(tmp_path, "{not json", capsys)
        config_row = next(line for line in output.splitlines() if ".mcp.json" in line)
        assert "[ERR]" in config_row
        assert "invalid JSON" in config_row
        assert result == 1

    def test_empty_config_warn_row_exit_0(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """An empty ``mcpServers`` renders a ``[WARN]`` row and keeps exit 0."""
        content = json.dumps({"mcpServers": {}})
        result, output = self._run(tmp_path, content, capsys)
        config_row = next(line for line in output.splitlines() if ".mcp.json" in line)
        assert "[WARN]" in config_row
        assert result == 0

    def test_malformed_config_short_circuits_downstream(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """A malformed config prints the ERR row but skips all downstream MCP checks."""
        mcp_json = self._write(tmp_path, "{not json")
        probes = _claude_probes(
            verify_github=MagicMock(return_value=_github_ok_default()),
            resolve_mcp_config_path=MagicMock(return_value=mcp_json),
        )

        result = run_verify(probes, project_dir=str(tmp_path), mcp_config=mcp_json)
        output = capsys.readouterr().out

        # The single upstream diagnostic is printed...
        config_row = next(line for line in output.splitlines() if ".mcp.json" in line)
        assert "[ERR]" in config_row

        # ...and every downstream MCP check is short-circuited.
        assert isinstance(probes.parse_claude_mcp_list, MagicMock)
        assert isinstance(probes.verify_mcp_servers, MagicMock)
        assert isinstance(probes.mcp_edit_smoke, MagicMock)
        assert isinstance(probes.prompt_llm, MagicMock)
        probes.parse_claude_mcp_list.assert_not_called()
        probes.verify_mcp_servers.assert_not_called()
        probes.mcp_edit_smoke.assert_not_called()
        probes.prompt_llm.assert_not_called()
        assert "MCP SERVERS" not in output
        assert "Test prompt" not in output
        assert "=== LLM TEST" not in output
        assert result == 1


class TestDropUnexpandedFilter:
    """Tests for the ``_DropUnexpandedWarnings`` logging filter."""

    def test_drops_unexpanded_message(self) -> None:
        f = _DropUnexpandedWarnings()
        rec = logging.LogRecord(
            "x",
            logging.WARNING,
            "",
            0,
            "env['PYTHONPATH'] contains unexpanded variable reference: 'X'",
            None,
            None,
        )
        assert f.filter(rec) is False

    def test_passes_other_messages(self) -> None:
        f = _DropUnexpandedWarnings()
        rec = logging.LogRecord(
            "x", logging.WARNING, "", 0, "normal warning", None, None
        )
        assert f.filter(rec) is True


class TestConditionalClaudeDisplay:
    """Tests for conditional Claude display based on active provider."""

    def test_langchain_active_cli_found_shows_oneliner(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When langchain active and CLI binary exists, show brief one-liner."""
        probes = _langchain_probes(
            find_claude_executable=MagicMock(return_value="/usr/bin/claude")
        )

        run_verify(probes, project_dir=str(tmp_path))
        output = capsys.readouterr().out

        assert "Claude CLI: available at /usr/bin/claude (not active)" in output
        assert "BASIC VERIFICATION" not in output

    def test_langchain_active_cli_not_found_skips_claude_section(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When langchain active and CLI not found, no BASIC VERIFICATION section."""
        run_verify(_langchain_probes(), project_dir=str(tmp_path))
        output = capsys.readouterr().out

        assert "BASIC VERIFICATION" not in output
        assert "Claude CLI:" not in output

    def test_claude_active_shows_full_section(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When claude active, show full BASIC VERIFICATION section as before."""
        probes = _claude_probes(
            verify_github=MagicMock(return_value=_github_ok_default())
        )

        run_verify(probes, project_dir=str(tmp_path))
        output = capsys.readouterr().out

        assert "BASIC VERIFICATION" in output


class TestInstallSummaryBlock:
    """Tests for install summary block display."""

    def test_summary_block_shown_for_missing_packages(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When langchain packages missing, INSTALL INSTRUCTIONS block appears."""
        lc_result = _langchain_fail()
        lc_result["backend_package"] = {
            "ok": False,
            "value": "langchain-openai not installed",
            "install_hint": "pip install langchain-openai",
        }
        probes = _langchain_probes(verify_langchain=MagicMock(return_value=lc_result))

        run_verify(probes, project_dir=str(tmp_path))
        output = capsys.readouterr().out

        assert "INSTALL INSTRUCTIONS" in output
        assert "pip install langchain-openai" in output

    def test_no_summary_block_when_all_installed(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When all packages installed, no INSTALL INSTRUCTIONS block."""
        run_verify(_langchain_probes(), project_dir=str(tmp_path))
        output = capsys.readouterr().out

        assert "INSTALL INSTRUCTIONS" not in output


def _github_ok() -> dict[str, Any]:
    """Return a GitHub verification result with overall_ok=True."""
    return {
        "token_configured": {"ok": True, "value": "ghp_***", "severity": "error"},
        "authenticated_user": {"ok": True, "value": "octocat", "severity": "error"},
        "repo_url": {"ok": True, "value": "owner/repo", "severity": "error"},
        "repo_accessible": {"ok": True, "value": "accessible", "severity": "error"},
        "branch_protection": {
            "ok": True,
            "value": "enabled",
            "severity": "warning",
        },
        "overall_ok": True,
    }


def _github_fail() -> dict[str, Any]:
    """Return a GitHub verification result with overall_ok=False."""
    return {
        "token_configured": {
            "ok": False,
            "value": "not set",
            "severity": "error",
            "install_hint": "pip install PyGithub",
        },
        "overall_ok": False,
    }


class TestVerifyGitHubOrchestration:
    """Tests for GitHub section wiring in execute_verify (Step 3)."""

    def test_github_section_displayed_after_project(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """GITHUB section appears after PROJECT and before LLM PROVIDER."""
        probes = _claude_probes(verify_github=MagicMock(return_value=_github_ok()))

        run_verify(probes, project_dir=str(tmp_path))
        output = capsys.readouterr().out

        assert "=== GITHUB" in output
        project_pos = output.index("PROJECT")
        github_pos = output.index("=== GITHUB")
        llm_pos = output.index("LLM PROVIDER")
        assert project_pos < github_pos < llm_pos

    def test_verify_github_called_with_project_dir(self, tmp_path: Path) -> None:
        """verify_github is called with the resolved project_dir Path."""
        mock_github = MagicMock(return_value=_github_ok())
        probes = _claude_probes(verify_github=mock_github)

        run_verify(probes, project_dir=str(tmp_path))

        mock_github.assert_called_once_with(tmp_path)

    def test_github_install_hints_collected(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Install hints from github_result appear in INSTALL INSTRUCTIONS."""
        probes = _claude_probes(verify_github=MagicMock(return_value=_github_fail()))

        run_verify(probes, project_dir=str(tmp_path))
        output = capsys.readouterr().out

        assert "INSTALL INSTRUCTIONS" in output
        assert "PyGithub" in output

    def test_github_failure_causes_exit_1(self, tmp_path: Path) -> None:
        """When verify_github returns overall_ok=False, exit code is 1."""
        probes = _claude_probes(verify_github=MagicMock(return_value=_github_fail()))

        result = run_verify(probes, project_dir=str(tmp_path))

        assert result == 1


class TestGitWiring:
    """Tests pinning the Git section's wiring into execute_verify."""

    def test_git_section_appears_between_project_and_github(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """GIT section is rendered between PROJECT and GITHUB (Decision #2)."""
        probes = fake_probes()

        run_verify(probes, project_dir=str(tmp_path))
        output = capsys.readouterr().out

        # The test prompt goes to the fake, never to a real Claude call.
        assert isinstance(probes.prompt_llm, MagicMock)
        probes.prompt_llm.assert_called()
        assert (
            output.find("=== PROJECT")
            < output.find("=== GIT")
            < output.find("=== GITHUB")
        )

    def test_verify_git_called_with_actually_sign_true(self, tmp_path: Path) -> None:
        """Decision #3: Tier 3 always runs (actually_sign=True, no flag)."""
        mock_verify_git = MagicMock(return_value={"overall_ok": True})
        probes = fake_probes(verify_git=mock_verify_git)

        run_verify(probes, project_dir=str(tmp_path))

        assert isinstance(probes.prompt_llm, MagicMock)
        mock_verify_git.assert_called_once()
        assert mock_verify_git.call_args.kwargs["actually_sign"] is True
