"""Shared test fixtures for the verify command tests."""

import argparse
import re
from collections.abc import Callable, Generator, Sequence
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.cli.commands.verify.command import _run_verify
from mcp_coder.cli.commands.verify.formatting import RecordingSectionBuilder
from mcp_coder.cli.commands.verify.probes import VerifyProbes
from mcp_coder.utils.repo_config import RepoSectionNotFoundError
from mcp_coder.utils.toolkit import VerifyItem
from mcp_coder.utils.verify_render import STATUS_SYMBOLS, Line, Row, render_rows

# The layout of mcp-coder-utils' renderer: minimum label width 22, marker slot
# 6, so the value column of a default-width section is 32.
_LABEL_WIDTH = 22
_MARKER_SLOT_WIDTH = 6

_SMOKE_ROW = Row("MCP edit smoke test", "[OK]", "edit verified")


def _format_row(label: str, marker: str, value: str, *, indent: int = 2) -> str:
    """One row rendered on its own, as the renderer prints it."""
    return render_rows([Row(label, marker, value, indent)])[0]


def _render(lines: Sequence[Line]) -> str:
    """Render a section's lines to text."""
    return "\n".join(render_rows(lines))


def _expected_value_column(*, label_width: int = _LABEL_WIDTH) -> int:
    """Return the 0-indexed column where the value SHOULD begin.

    Layout: [indent][label.ljust(label_width - (indent - 2))][space][marker.ljust(_MARKER_SLOT_WIDTH)][space][value]
    The label field shrinks as the indent grows, so the value column is
    the same at every indent. Computed purely from layout constants; does
    NOT inspect any line. Use ``_assert_value_at_column`` to verify a real
    line against this.
    """
    return 2 + label_width + 1 + _MARKER_SLOT_WIDTH + 1


def _assert_value_at_column(line: str, expected_col: int) -> None:
    """Assert ``line`` has whitespace at ``expected_col - 1`` and a non-whitespace at ``expected_col``."""
    assert expected_col >= 1, f"expected_col must be >= 1; got {expected_col}"
    assert expected_col < len(line), (
        f"line shorter than expected value column {expected_col}: {line!r}"
    )
    assert line[expected_col - 1].isspace(), (
        f"prefix overflowed past col {expected_col - 1} (expected space): {line!r}"
    )
    assert not line[expected_col].isspace(), (
        f"value missing at col {expected_col} (expected non-space): {line!r}"
    )


_MARKER_RE = re.compile("|".join(re.escape(s) for s in STATUS_SYMBOLS.values()))


def _assert_section_aligned(text: str) -> int:
    """All marker-bearing rows share marker column and value column; return row count."""
    first: tuple[int, int] | None = None
    count = 0
    for line in text.splitlines():
        m = _MARKER_RE.search(line)
        rest = line[m.end() :] if m else ""
        if m is None or not rest.strip():
            continue  # hints, marker-less rows, freeform
        value_col = len(line) - len(rest.lstrip())
        if first is None:
            first = (m.start(), value_col)
        assert m.start() == first[0], (
            f"marker at col {m.start()}, expected {first[0]}: {line!r}"
        )
        _assert_value_at_column(line, first[1])
        count += 1
    return count


def _assert_sections_aligned(output: str) -> None:
    """Apply ``_assert_section_aligned`` to each '=== ' section of ``output``.

    Asserts at least one row was checked overall.
    """
    chunks: list[list[str]] = [[]]
    for line in output.splitlines():
        if line.startswith("=== "):
            chunks.append([])
        chunks[-1].append(line)
    total = sum(_assert_section_aligned("\n".join(chunk)) for chunk in chunks)
    assert total > 0, f"no marker-bearing rows found in output: {output!r}"


@pytest.fixture(autouse=True)
def _clear_retired_env_vars(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep CONFIG width independent of the developer's environment."""
    monkeypatch.delenv("MCP_CODER_LLM_LANGCHAIN_ENDPOINT", raising=False)


@pytest.fixture
def toolkit_with_ruff() -> Generator[Callable[..., list[VerifyItem]], None, None]:
    """Stub the toolkit class; yield a ``verify_toolkit`` fake.

    The fake makes a non-formatter item (ruff) render under ``format``.
    """
    from mcp_tools_py.toolkit import PythonToolkit

    def _verify(_loaded: Any, _project_dir: Any, action: str) -> list[VerifyItem]:
        if action != "format":
            return []
        return [VerifyItem("formatter", "ok"), VerifyItem("ruff", "ok")]

    with patch(
        "mcp_coder.utils.toolkit_runner._toolkit_class",
        lambda _name: PythonToolkit,
    ):
        yield _verify


def _config_ok() -> dict[str, Any]:
    """An OK ``verify_config`` result."""
    return {
        "entries": [{"label": "Config file", "status": "ok", "value": "ok"}],
        "has_error": False,
    }


def _github_ok() -> dict[str, Any]:
    """An OK ``verify_github`` result."""
    return {
        "token_configured": {"ok": True, "value": "configured"},
        "overall_ok": True,
    }


def _file_access_ok() -> dict[str, Any]:
    """An OK ``verify_file_access`` result: no rules file."""
    return {
        "rules_file": {
            "ok": True,
            "value": "absent - gitignore only",
            "severity": "error",
        },
        "overall_ok": True,
    }


def _github_security_ok() -> dict[str, Any]:
    """An all-ok ``github_security_rows`` result."""
    return {
        "dependabot_config": {
            "ok": True,
            "value": ".github/dependabot.yml (pip: weekly)",
            "severity": "warning",
        },
        "dependabot_alerts": {"ok": True, "value": "enabled", "severity": "warning"},
        "dependabot_security_updates": {
            "ok": True,
            "value": "enabled",
            "severity": "warning",
        },
        "secret_scanning": {"ok": True, "value": "enabled", "severity": "warning"},
        "secret_scanning_push_protection": {
            "ok": True,
            "value": "enabled",
            "severity": "warning",
        },
        "codeql": {
            "ok": True,
            "value": "found in codeql.yml",
            "severity": "warning",
        },
        "code_scanning_alerts": {
            "ok": True,
            "value": "scope present",
            "severity": "warning",
        },
    }


def _make_args(**kwargs: Any) -> argparse.Namespace:
    """Create a Namespace with defaults for execute_verify."""
    defaults: dict[str, Any] = {
        "check_models": False,
        "mcp_config": None,
        "settings": None,
        "llm_method": None,
        "project_dir": None,
    }
    defaults.update(kwargs)
    return argparse.Namespace(**defaults)


class _SpyBuilder(RecordingSectionBuilder):
    """RecordingSectionBuilder that also keeps every Row it was given."""

    def __init__(self) -> None:
        super().__init__()
        self.rows: list[Row] = []

    def add(self, *lines: Line) -> None:
        self.rows.extend(line for line in lines if isinstance(line, Row))
        super().add(*lines)


def fake_probes(**overrides: Any) -> VerifyProbes:
    """Probes that all succeed, each a ``MagicMock``; *overrides* replace fields."""
    defaults: dict[str, Any] = {
        "verify_config": MagicMock(return_value=_config_ok()),
        "verify_git": MagicMock(return_value={"overall_ok": True}),
        "verify_github": MagicMock(return_value=_github_ok()),
        "github_security_rows": MagicMock(return_value=_github_security_ok()),
        "verify_jenkins": MagicMock(return_value=({}, {})),
        "verify_claude": MagicMock(return_value=_claude_ok()),
        "find_claude_executable": MagicMock(return_value=None),
        "parse_claude_mcp_list": MagicMock(return_value=[]),
        "verify_langchain": MagicMock(return_value=_langchain_ok()),
        "verify_mcp_servers": MagicMock(
            return_value={"servers": {}, "overall_ok": True}
        ),
        "load_langchain_config": MagicMock(return_value={}),
        "prompt_llm": MagicMock(return_value=_minimal_llm_response()),
        "mcp_edit_smoke": MagicMock(return_value=_SMOKE_ROW),
        "verify_mlflow": MagicMock(
            return_value={
                "installed": {"ok": True, "value": "version x"},
                "enabled": {"ok": True, "value": "(config.toml)"},
                "overall_ok": True,
            }
        ),
        "verify_toolkit": MagicMock(return_value=[]),
        "diagnose_setup": MagicMock(return_value=([], ("ok", "current", None))),
        "resolve_llm_method": MagicMock(return_value=("claude", "default")),
        "resolve_mcp_config_path": MagicMock(return_value=None),
        "resolve_claude_settings_path": MagicMock(return_value=None),
        "prepare_llm_environment": MagicMock(return_value={}),
        "verify_file_access": MagicMock(return_value=_file_access_ok()),
        "lookup_reference_projects": MagicMock(return_value=([], [])),
        "find_context_claude_md": MagicMock(return_value=[]),
        "package_version": MagicMock(return_value="1.0.0"),
        "issue_conversation": MagicMock(return_value=False),
        "repository_identifier": MagicMock(return_value=None),
        "has_repo_sections": MagicMock(return_value=False),
        "resolve_repo_section": MagicMock(
            side_effect=RepoSectionNotFoundError("no section")
        ),
    }
    return VerifyProbes(**{**defaults, **overrides})


def run_verify(probes: VerifyProbes | None = None, **arg_overrides: Any) -> int:
    """Run ``_run_verify`` once and return its exit code.

    Asserts the contract on every call: the exit code is 1 exactly when a
    printed row carries the failure marker.

    Args:
        probes: Probes to inject; None uses ``fake_probes()``.
        **arg_overrides: Command line arguments overriding ``_make_args``.
    """
    if probes is None:
        probes = fake_probes()
    out = _SpyBuilder()
    with out:
        _run_verify(_make_args(**arg_overrides), out, probes)
    failed = any(row.marker == STATUS_SYMBOLS["failure"] for row in out.rows)
    assert out.exit_code == (1 if failed else 0), out.rows
    return out.exit_code


def err_sections(output: str) -> set[str]:
    """Return the titles of the printed sections that hold an ``[ERR]`` row."""
    sections: set[str] = set()
    title = ""
    for line in output.splitlines():
        if line.startswith("=== "):
            title = line[4:].rstrip("= ")
        elif STATUS_SYMBOLS["failure"] in line:
            sections.add(title)
    return sections


def run_verify_err_sections(
    probes: VerifyProbes, project_dir: Path, capsys: pytest.CaptureFixture[str]
) -> tuple[int, set[str]]:
    """Run verify in *project_dir*; return the exit code and the [ERR] sections."""
    code = run_verify(probes, project_dir=str(project_dir))
    return code, err_sections(capsys.readouterr().out)


def _minimal_llm_response() -> dict[str, Any]:
    """Return a minimal LLMResponseDict-shaped dict for mocking prompt_llm."""
    return {
        "version": "1.0",
        "timestamp": "2026-01-01T00:00:00",
        "text": "OK",
        "session_id": None,
        "provider": "claude",
        "raw_response": {},
    }


def _claude_ok() -> dict[str, Any]:
    return {
        "cli_found": {"ok": True, "value": "YES"},
        "cli_works": {"ok": True, "value": "YES"},
        "api_integration": {"ok": True, "value": "OK", "error": None},
        "overall_ok": True,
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


def _langchain_fail() -> dict[str, Any]:
    return {
        "backend": {"ok": True, "value": "openai"},
        "model": {"ok": True, "value": "gpt-4"},
        "api_key": {"ok": False, "value": None, "source": None},
        "langchain_core": {"ok": True, "value": "installed"},
        "backend_package": {"ok": False, "value": "langchain-openai not installed"},
        "overall_ok": False,
    }


def _mlflow_ok() -> dict[str, Any]:
    return {
        "installed": {"ok": True, "value": "version 2.10.0"},
        "enabled": {"ok": True, "value": "(config.toml)"},
        "tracking_uri": {"ok": True, "value": "http://localhost:5000"},
        "connection": {"ok": True, "value": "tracking server reachable"},
        "experiment": {"ok": True, "value": '"default" (exists)'},
        "artifact_location": {"ok": True, "value": "not configured (using default)"},
        "overall_ok": True,
    }


def _mlflow_not_installed() -> dict[str, Any]:
    return {
        "installed": {"ok": False, "value": "not installed"},
        "overall_ok": True,
    }


def _mlflow_enabled_broken() -> dict[str, Any]:
    return {
        "installed": {"ok": True, "value": "version 2.10.0"},
        "enabled": {"ok": True, "value": "(config.toml)"},
        "tracking_uri": {"ok": False, "value": "http://bad:5000", "error": "invalid"},
        "connection": {"ok": False, "value": "unreachable: connection refused"},
        "experiment": {"ok": False, "value": '"default" (could not check)'},
        "artifact_location": {"ok": True, "value": "not configured (using default)"},
        "overall_ok": False,
    }


def _github_ok_default() -> dict[str, Any]:
    """Neutral GitHub result for tests that don't care about GitHub."""
    return {"overall_ok": True}


def _mcp_servers_ok() -> dict[str, Any]:
    """Return an MCP server health check result with overall_ok=True."""
    return {
        "servers": {
            "mcp-tools-py": {
                "ok": True,
                "value": "3 tools",
                "tool_names": [
                    ("read_file", "Read file contents"),
                    ("save_file", "Write content to a file"),
                    ("edit_file", "Edit a file"),
                ],
            }
        },
        "overall_ok": True,
    }


def _mcp_servers_fail() -> dict[str, Any]:
    """Return an MCP server health check result with overall_ok=False."""
    return {
        "servers": {
            "mcp-tools-py": {
                "ok": False,
                "value": "connection refused",
            }
        },
        "overall_ok": False,
    }
