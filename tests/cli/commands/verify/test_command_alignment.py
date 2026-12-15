"""Per-section alignment tests for verify output.

Invariant: within one ``=== `` section, every marker-bearing row shares the
marker column and the value column, at every indent (2, 4 and 6). No widths
are hard-coded — each section's columns come from its own first row.

Layer 1 — ``TestPerFormatterAlignment``: per-formatter checks on stub inputs.
Fast; no ``execute_verify`` mocking burden.

Layer 2 — ``TestExecuteVerifyAlignmentSmoke``: one end-to-end run of
``_run_verify`` on fake probes with the real PROJECT section, checked section
by section. MCP CONFIG WARNINGS is no longer special: it is just another
section under the same invariant.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from importlib.metadata import PackageNotFoundError
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from mcp_coder.cli.commands.verify.environment import (
    _ENVIRONMENT_PACKAGES,
    _print_environment_section,
)
from mcp_coder.cli.commands.verify.formatting import _format_section
from mcp_coder.cli.commands.verify.mcp import (
    _format_claude_mcp_section,
    _format_mcp_section,
)
from mcp_coder.cli.commands.verify.project import _print_project_section
from mcp_coder.install.setup_state import diagnose_setup
from mcp_coder.utils.mcp_verification import ClaudeMCPStatus
from mcp_coder.utils.toolkit import VerifyItem
from mcp_coder.utils.verify_render import SectionBuilder

from ..conftest import _render
from .conftest import (
    _assert_section_aligned,
    _assert_sections_aligned,
    _mcp_servers_ok,
    _mlflow_not_installed,
    fake_probes,
    run_verify,
)

_MCP_JSON = json.dumps({"mcpServers": {"mcp-tools-py": {"command": "mcp-tools-py"}}})


def _symbols() -> dict[str, str]:
    return {"success": "[OK]", "failure": "[ERR]", "warning": "[WARN]"}


def _toolkit_items(_lang: str, _project_dir: Any, action: str) -> list[VerifyItem]:
    """Toolkit verify items: a formatter and ruff under ``format``, none elsewhere."""
    if action == "format":
        return [VerifyItem("formatter", "ok"), VerifyItem("ruff", "ok")]
    return []


class TestPerFormatterAlignment:
    """Layer 1 — assert per-section column invariants on individual formatters."""

    @pytest.mark.parametrize(
        "result",
        [
            pytest.param(
                {
                    "cli_found": {"ok": True, "value": "YES"},
                    "cli_works": {"ok": False, "value": "NO", "error": "missing"},
                    "api_integration": {
                        "ok": None,
                        "value": "skipped",
                        "error": None,
                    },
                    "overall_ok": False,
                },
                id="mixed_markers_top_level",
            ),
            pytest.param(
                {
                    "mcp_coder": {"ok": True, "value": "job found"},
                    "a-very-long-repository-name-x": {
                        "ok": False,
                        "value": "job missing",
                    },
                    "overall_ok": False,
                },
                id="jenkins_jobs_long_repo_name",
            ),
        ],
    )
    def test_format_section(self, result: dict[str, Any]) -> None:
        output = _render(_format_section(result, _symbols()))
        assert _assert_section_aligned(output) > 0

    @pytest.mark.parametrize("list_mcp_tools", [False, True])
    def test_format_mcp_section(self, list_mcp_tools: bool) -> None:
        mcp_results: dict[str, Any] = {
            "servers": {
                "ok-server": {
                    "ok": True,
                    "value": "2 tools available",
                    "tool_names": [
                        ("alpha", "Alpha tool"),
                        ("beta", "Beta tool"),
                    ],
                },
                "broken-server": {
                    "ok": False,
                    "value": "connection refused",
                },
            },
            "overall_ok": False,
        }
        _title, lines = _format_mcp_section(
            mcp_results, _symbols(), list_mcp_tools=list_mcp_tools
        )
        assert _assert_section_aligned(_render(lines)) > 0

    def test_format_claude_mcp_section(self) -> None:
        statuses = [
            ClaudeMCPStatus(name="mcp-tools-py", status_text="Connected", ok=True),
            ClaudeMCPStatus(
                name="broken-server", status_text="Failed to start", ok=False
            ),
        ]
        _title, lines = _format_claude_mcp_section(statuses, _symbols())
        assert _assert_section_aligned(_render(lines)) > 0

    def test_print_environment_section(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        missing = _ENVIRONMENT_PACKAGES[0]

        def _version(pkg: str) -> str:
            if pkg == missing:
                raise PackageNotFoundError(pkg)
            return "1.0.0"

        _print_environment_section(SectionBuilder(), package_version=_version)
        captured = capsys.readouterr().out
        assert "[WARN]" in captured
        assert "[ERR]" not in captured
        _assert_sections_aligned(captured)

    @pytest.mark.parametrize("has_pyproject", [True, False])
    def test_print_project_section(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
        has_pyproject: bool,
        toolkit_with_ruff: Callable[..., list[VerifyItem]],
    ) -> None:
        if has_pyproject:
            (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
        _print_project_section(
            tmp_path,
            _symbols(),
            SectionBuilder(),
            verify_toolkit=toolkit_with_ruff,
            diagnose_setup=diagnose_setup,
        )
        captured = capsys.readouterr().out
        _assert_sections_aligned(captured)
        if has_pyproject:
            assert any(
                line.startswith("      ruff ") for line in captured.splitlines()
            ), captured


class TestExecuteVerifyAlignmentSmoke:
    """Layer 2 — end-to-end smoke test through ``_run_verify``."""

    @pytest.mark.usefixtures("toolkit_with_ruff")
    def test_all_tabular_rows_aligned(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        (tmp_path / "pyproject.toml").write_text("[tool.black]\n", encoding="utf-8")
        mcp_json = tmp_path / ".mcp.json"
        mcp_json.write_text(_MCP_JSON, encoding="utf-8")
        probes = fake_probes(
            verify_mlflow=MagicMock(return_value=_mlflow_not_installed()),
            verify_mcp_servers=MagicMock(return_value=_mcp_servers_ok()),
            prepare_llm_environment=MagicMock(return_value={"K": "V"}),
            parse_claude_mcp_list=MagicMock(
                return_value=[
                    ClaudeMCPStatus(
                        name="mcp-tools-py", status_text="Connected", ok=True
                    )
                ]
            ),
            resolve_mcp_config_path=MagicMock(return_value=str(mcp_json)),
            verify_toolkit=MagicMock(side_effect=_toolkit_items),
        )
        run_verify(probes, project_dir=str(tmp_path), list_mcp_tools=False)
        output = capsys.readouterr().out

        _assert_sections_aligned(output)
        assert "=== LLM TEST" in output
        assert "      ruff " in output
