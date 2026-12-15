"""Exit-code contract of verify: exit 1 exactly when an ``[ERR]`` row prints.

Every scenario runs ``_run_verify`` through ``run_verify``, which asserts the
contract on each call; the tests here also pin *which* section prints the
``[ERR]`` row, one test per situation that fails the run.
"""

import json
from importlib.metadata import PackageNotFoundError
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from mcp_coder.cli.commands.verify.formatting import RecordingSectionBuilder
from mcp_coder.cli.commands.verify.probes import VerifyProbes
from mcp_coder.utils.mcp_verification import ClaudeMCPStatus
from mcp_coder.utils.verify_render import Row

from .conftest import (
    _langchain_fail,
    _langchain_ok,
    _mcp_servers_fail,
    _mcp_servers_ok,
    _minimal_llm_response,
    _mlflow_enabled_broken,
    _mlflow_not_installed,
    _mlflow_ok,
    fake_probes,
    run_verify,
)
from .conftest import run_verify_err_sections as _run

_CLAUDE_MCP = "MCP SERVERS (via Claude Code)"
_LC_MCP = "MCP SERVERS (via langchain-mcp-adapters)"
_MCP_JSON = json.dumps({"mcpServers": {"mcp-tools-py": {"command": "mcp-tools-py"}}})


def _probes(
    tmp_path: Path,
    *,
    langchain: bool = False,
    mcp_json: str = _MCP_JSON,
    **overrides: Any,
) -> VerifyProbes:
    """Fake probes with a real ``.mcp.json`` in *tmp_path*; every section passes.

    Args:
        tmp_path: Project directory; ``.mcp.json`` is written there.
        langchain: Make LangChain the active provider instead of Claude.
        mcp_json: Content of ``.mcp.json``.
        **overrides: Probe fields replacing the defaults.
    """
    path = tmp_path / ".mcp.json"
    path.write_text(mcp_json, encoding="utf-8")
    provider = ("langchain", "config.toml") if langchain else ("claude", "default")
    defaults: dict[str, Any] = {
        "resolve_llm_method": MagicMock(return_value=provider),
        "resolve_mcp_config_path": MagicMock(return_value=str(path)),
        "parse_claude_mcp_list": MagicMock(
            return_value=[
                ClaudeMCPStatus(name="mcp-tools-py", status_text="Connected", ok=True)
            ]
        ),
        "verify_mcp_servers": MagicMock(return_value=_mcp_servers_ok()),
        "verify_mlflow": MagicMock(return_value=_mlflow_not_installed()),
    }
    return fake_probes(**{**defaults, **overrides})


def _claude_broken() -> dict[str, Any]:
    return {
        "cli_found": {"ok": False, "value": "NO"},
        "cli_works": {"ok": False, "value": "NO"},
        "api_integration": {"ok": False, "value": "FAILED", "error": "not found"},
        "overall_ok": False,
    }


def _mlflow_disabled() -> dict[str, Any]:
    return {
        "installed": {"ok": True, "value": "version 2.10.0"},
        "enabled": {"ok": False, "value": "disabled"},
        "overall_ok": True,
    }


def _system_message(status: str, tools: list[str]) -> dict[str, Any]:
    """Init event of a Claude run with one MCP server in *status*."""
    response = _minimal_llm_response()
    response["raw_response"] = {
        "system": {"mcp_servers": [{"name": "ws", "status": status}], "tools": tools}
    }
    return response


def _failed_claude_mcp() -> MagicMock:
    return MagicMock(
        return_value=[
            ClaudeMCPStatus(name="mcp-tools-py", status_text="Failed", ok=False)
        ]
    )


class TestRecordingSectionBuilder:
    """The builder's exit code reflects the markers of the rows it was given."""

    def test_err_row_sets_exit_1(self) -> None:
        out = RecordingSectionBuilder()
        out.add(Row("x", "[ERR]", "broken"))
        assert out.exit_code == 1

    @pytest.mark.parametrize(
        "line", [Row("x", "[WARN]", "w"), Row("x", "[OK]", "ok"), "  [ERR] in text"]
    )
    def test_other_lines_keep_exit_0(self, line: Row | str) -> None:
        out = RecordingSectionBuilder()
        out.add(line)
        assert out.exit_code == 0

    def test_section_rows_pass_through_add(self) -> None:
        out = RecordingSectionBuilder()
        out.section("S", [Row("a", "[OK]", "ok"), Row("b", "[ERR]", "broken")])
        assert out.exit_code == 1


class TestAllPass:
    def test_clean_run_exits_0(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert _run(_probes(tmp_path), tmp_path, capsys) == (0, set())

    def test_clean_langchain_run_exits_0(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        probes = _probes(tmp_path, langchain=True)
        assert _run(probes, tmp_path, capsys) == (0, set())


class TestFailuresExit1:
    """Each situation prints [ERR] in exactly one section and exits 1."""

    def test_config_error(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        config = {
            "entries": [{"label": "Parse error", "status": "error", "value": "bad"}],
            "has_error": True,
        }
        probes = _probes(tmp_path, verify_config=MagicMock(return_value=config))
        assert _run(probes, tmp_path, capsys) == (1, {"CONFIG"})

    def test_malformed_mcp_json(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        probes = _probes(tmp_path, mcp_json="{not json")
        assert _run(probes, tmp_path, capsys) == (1, {"MCP CONFIG"})

    def test_configured_prompt_missing(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        (tmp_path / "pyproject.toml").write_text(
            '[tool.mcp-coder.prompts]\nproject-prompt = "docs/missing.md"\n',
            encoding="utf-8",
        )
        assert _run(_probes(tmp_path), tmp_path, capsys) == (1, {"PROMPTS"})

    def test_file_access_invalid_rules(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        workspace = {
            "rules_file": {"ok": False, "value": "invalid", "severity": "error"},
            "overall_ok": False,
        }
        probes = _probes(tmp_path, verify_file_access=MagicMock(return_value=workspace))
        assert _run(probes, tmp_path, capsys) == (1, {"FILE ACCESS"})

    def test_jenkins_server_failure(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        server = {"server": {"ok": False, "value": "unreachable"}, "overall_ok": False}
        probes = _probes(tmp_path, verify_jenkins=MagicMock(return_value=(server, {})))
        assert _run(probes, tmp_path, capsys) == (1, {"JENKINS"})

    def test_jenkins_job_failure(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        server = {"server": {"ok": True, "value": "reachable"}, "overall_ok": True}
        jobs = {"repo": {"ok": False, "value": "no permission"}, "overall_ok": False}
        probes = _probes(
            tmp_path, verify_jenkins=MagicMock(return_value=(server, jobs))
        )
        assert _run(probes, tmp_path, capsys) == (1, {"JENKINS JOBS"})

    def test_claude_active_claude_broken(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        probes = _probes(
            tmp_path, verify_claude=MagicMock(return_value=_claude_broken())
        )
        assert _run(probes, tmp_path, capsys) == (1, {"BASIC VERIFICATION"})

    def test_langchain_active_langchain_broken(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        probes = _probes(
            tmp_path,
            langchain=True,
            verify_langchain=MagicMock(return_value=_langchain_fail()),
        )
        assert _run(probes, tmp_path, capsys) == (1, {"LLM PROVIDER DETAILS"})

    def test_langchain_core_missing(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Not counted by overall_ok, but its [ERR] row now fails the run."""
        result = _langchain_ok()
        result["langchain_core"] = {"ok": False, "value": "not installed"}
        probes = _probes(
            tmp_path, langchain=True, verify_langchain=MagicMock(return_value=result)
        )
        assert _run(probes, tmp_path, capsys) == (1, {"LLM PROVIDER DETAILS"})

    def test_langchain_active_mcp_servers_fail(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        probes = _probes(
            tmp_path,
            langchain=True,
            verify_mcp_servers=MagicMock(return_value=_mcp_servers_fail()),
        )
        assert _run(probes, tmp_path, capsys) == (1, {_LC_MCP})

    def test_claude_active_claude_mcp_server_fails(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        probes = _probes(tmp_path, parse_claude_mcp_list=_failed_claude_mcp())
        assert _run(probes, tmp_path, capsys) == (1, {_CLAUDE_MCP})

    def test_claude_active_claude_mcp_list_unreadable(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        probes = _probes(tmp_path, parse_claude_mcp_list=MagicMock(return_value=None))
        assert _run(probes, tmp_path, capsys) == (1, {_CLAUDE_MCP})

    def test_test_prompt_failed(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        probes = _probes(
            tmp_path, prompt_llm=MagicMock(side_effect=RuntimeError("boom"))
        )
        assert _run(probes, tmp_path, capsys) == (1, {"LLM TEST"})

    @pytest.mark.parametrize(("status", "tools"), [("failed", []), ("connected", [])])
    def test_tools_exposed_failed(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
        status: str,
        tools: list[str],
    ) -> None:
        """A fatal server or connected-but-0-tools fails the run (Claude)."""
        response = _system_message(status, tools)
        probes = _probes(tmp_path, prompt_llm=MagicMock(return_value=response))
        assert _run(probes, tmp_path, capsys) == (1, {"LLM TEST"})

    def test_mlflow_enabled_and_broken(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        probes = _probes(
            tmp_path, verify_mlflow=MagicMock(return_value=_mlflow_enabled_broken())
        )
        assert _run(probes, tmp_path, capsys) == (1, {"MLFLOW"})


class TestProjectExit1:
    """A PROJECT [ERR] row exits 1; runs the real PROJECT section."""

    def test_project_err_row(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        (tmp_path / "pyproject.toml").write_text(
            "[tool.mcp-coder.implement]\nformat_code = true\n", encoding="utf-8"
        )
        assert _run(_probes(tmp_path), tmp_path, capsys) == (1, {"PROJECT"})


class TestExitNeutral:
    """Situations that print at most [WARN] rows and exit 0."""

    def test_mlflow_not_installed(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert _run(_probes(tmp_path), tmp_path, capsys) == (0, set())

    def test_mlflow_disabled(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        probes = _probes(
            tmp_path, verify_mlflow=MagicMock(return_value=_mlflow_disabled())
        )
        assert _run(probes, tmp_path, capsys) == (0, set())

    def test_mlflow_enabled_and_healthy(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        probes = _probes(tmp_path, verify_mlflow=MagicMock(return_value=_mlflow_ok()))
        assert _run(probes, tmp_path, capsys) == (0, set())

    def test_lc_mcp_for_completeness_failure(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        probes = _probes(
            tmp_path, verify_mcp_servers=MagicMock(return_value=_mcp_servers_fail())
        )
        assert _run(probes, tmp_path, capsys) == (0, set())

    def test_claude_mcp_for_completeness_failure(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        probes = _probes(
            tmp_path, langchain=True, parse_claude_mcp_list=_failed_claude_mcp()
        )
        assert _run(probes, tmp_path, capsys) == (0, set())

    def test_claude_mcp_list_unreadable_while_langchain_active(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        probes = _probes(
            tmp_path,
            langchain=True,
            parse_claude_mcp_list=MagicMock(return_value=None),
        )
        assert _run(probes, tmp_path, capsys) == (0, set())

    def test_environment_package_missing(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        probes = _probes(
            tmp_path, package_version=MagicMock(side_effect=PackageNotFoundError)
        )
        assert _run(probes, tmp_path, capsys) == (0, set())

    def test_available_models_failing(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        result = _langchain_ok()
        result["available_models"] = {"ok": False, "value": "could not list"}
        probes = _probes(
            tmp_path, langchain=True, verify_langchain=MagicMock(return_value=result)
        )
        assert _run(probes, tmp_path, capsys) == (0, set())

    def test_claude_broken_while_langchain_active(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        verify_claude = MagicMock(return_value=_claude_broken())
        probes = _probes(tmp_path, langchain=True, verify_claude=verify_claude)
        assert _run(probes, tmp_path, capsys) == (0, set())
        verify_claude.assert_not_called()

    def test_tools_pending_warns_only(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        response = _system_message("pending", [])
        probes = _probes(tmp_path, prompt_llm=MagicMock(return_value=response))
        assert _run(probes, tmp_path, capsys) == (0, set())

    def test_tools_row_absent_while_langchain_active(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        response = _system_message("failed", [])
        probes = _probes(
            tmp_path, langchain=True, prompt_llm=MagicMock(return_value=response)
        )
        assert _run(probes, tmp_path, capsys) == (0, set())

    def test_jenkins_unconfigured(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        probes = _probes(tmp_path, verify_jenkins=MagicMock(return_value=({}, {})))
        code = run_verify(probes, project_dir=str(tmp_path))
        output = capsys.readouterr().out
        assert code == 0
        assert "=== JENKINS" not in output
