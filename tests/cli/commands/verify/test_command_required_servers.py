"""``verify`` reports every required MCP server from ``claude mcp list``.

A required server missing from the output gets an ``[ERR] not listed`` row,
which fails ``verify`` for provider ``claude`` and is informational otherwise.
"""

import json
from collections.abc import Generator
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.cli.commands.verify.probes import VerifyProbes
from mcp_coder.utils.mcp_verification import parse_claude_mcp_list
from mcp_coder.utils.subprocess_runner import CommandResult
from mcp_coder.utils.toolkit import ActionRequest, ActionResult, Toolkit, ToolkitInfo

from .conftest import fake_probes, run_verify

_MCP_LIST_OUTPUT = """\
Checking MCP server health...

mcp-workspace: /venv/bin/mcp-workspace --project-dir . - ✓ Connected
"""

_MCP_JSON = json.dumps({"mcpServers": {"mcp-workspace": {"command": "mcp-workspace"}}})

_TOOLKIT_CONFIG = '[tool.mcp-coder.toolkit]\ntoolkit = "granting"\n'


def _granting_toolkit(servers: list[str]) -> type[Toolkit]:
    """A toolkit class granting one tool of each MCP server in *servers*.

    Declares every action and depth the default bindings request, so the
    PROJECT section has no [ERR] row.
    """

    class _Granting(Toolkit):
        def describe(self) -> ToolkitInfo:
            return ToolkitInfo(
                actions={
                    "check": ["quick", "standard"],
                    "test": ["quick", "standard", "unattended"],
                    "format": ["apply"],
                },
                params_schema={
                    "type": "object",
                    "properties": {},
                    "additionalProperties": False,
                },
                llm_permissions={
                    "check": {"quick": [f"mcp__{name}__tool" for name in servers]}
                },
            )

        def run(self, request: ActionRequest) -> ActionResult:
            return ActionResult("ok", "")

    return _Granting


@pytest.fixture(name="execute")
def _execute() -> Generator[MagicMock, None, None]:
    """``claude mcp list`` prints a fixed output; the real parser reads it."""
    with patch(
        "mcp_coder.utils.mcp_verification.execute_command",
        return_value=CommandResult(
            return_code=0, stdout=_MCP_LIST_OUTPUT, stderr="", timed_out=False
        ),
    ) as execute:
        yield execute


def _probes(tmp_path: Path, **overrides: Any) -> VerifyProbes:
    """Fake probes over a real ``.mcp.json`` and the real ``claude mcp list`` parser."""
    mcp_json = tmp_path / ".mcp.json"
    mcp_json.write_text(_MCP_JSON, encoding="utf-8")
    return fake_probes(
        find_claude_executable=MagicMock(return_value="/usr/bin/claude"),
        parse_claude_mcp_list=MagicMock(side_effect=parse_claude_mcp_list),
        resolve_mcp_config_path=MagicMock(return_value=str(mcp_json)),
        **overrides,
    )


def _run(probes: VerifyProbes, tmp_path: Path, required: list[str]) -> int:
    """Run verify in a project whose toolkit config requires *required*."""
    assert required[0] == "mcp-workspace"
    (tmp_path / "mcp-coder.toml").write_text(_TOOLKIT_CONFIG, encoding="utf-8")
    toolkit = _granting_toolkit(required[1:])
    with patch("mcp_coder.utils.toolkit_runner._toolkit_class", lambda _name: toolkit):
        return run_verify(probes, project_dir=str(tmp_path))


def _claude_rows(output: str) -> list[str]:
    lines = output.splitlines()
    start = next(i for i, line in enumerate(lines) if "via Claude Code" in line)
    return [line for line in lines[start + 1 :] if line.strip()][:3]


@pytest.mark.usefixtures("execute")
def test_all_required_listed_exit_0(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Control: every required server connected → exit 0."""
    assert _run(_probes(tmp_path), tmp_path, ["mcp-workspace"]) == 0
    assert "not listed" not in capsys.readouterr().out


@pytest.mark.usefixtures("execute")
def test_not_listed_fails_for_claude(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A required server absent from ``claude mcp list`` → [ERR] row, exit 1."""
    exit_code = _run(_probes(tmp_path), tmp_path, ["mcp-workspace", "x"])
    output = capsys.readouterr().out

    assert exit_code == 1
    row = next(line for line in _claude_rows(output) if line.strip().startswith("x"))
    assert "[ERR]" in row
    assert "not listed" in row


@pytest.mark.usefixtures("execute")
def test_not_listed_informational_for_langchain(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Under langchain the "not listed" row doesn't affect the exit code."""
    probes = _probes(
        tmp_path,
        resolve_llm_method=MagicMock(return_value=("langchain", "config.toml")),
    )
    exit_code = _run(probes, tmp_path, ["mcp-workspace", "x"])

    assert exit_code == 0
    assert "not listed" in capsys.readouterr().out


def test_parse_receives_resolved_config_and_required_list(
    tmp_path: Path, execute: MagicMock
) -> None:
    """parse_claude_mcp_list gets the required list and mcp_config_resolved."""
    probes = _probes(tmp_path)
    _run(probes, tmp_path, ["mcp-workspace", "x"])

    mcp_json = str(tmp_path / ".mcp.json")
    parse: Any = probes.parse_claude_mcp_list
    args, kwargs = parse.call_args
    assert args[1] == ["mcp-workspace", "x"]
    assert kwargs["mcp_config_path"] == mcp_json
    command = execute.call_args.args[0]
    assert command[command.index("--mcp-config") + 1] == mcp_json
