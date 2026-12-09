"""Shared test fixtures for CLI commands tests."""

import argparse
import re
from collections.abc import Generator, Sequence
from contextlib import contextmanager
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.utils.mcp_verification import ClaudeMCPStatus
from mcp_coder.utils.toolkit import VerifyItem
from mcp_coder.utils.verify_render import (
    STATUS_SYMBOLS,
    Line,
    Row,
    SectionBuilder,
    render_rows,
)

# The layout of mcp-coder-utils' renderer: minimum label width 22, marker slot
# 6, so the value column of a default-width section is 32.
_LABEL_WIDTH = 22
_MARKER_SLOT_WIDTH = 6

_SMOKE_ROW = Row("MCP edit smoke test", "[OK]", "edit verified")


def _format_row(label: str, marker: str, value: str, *, indent: int = 2) -> str:
    """One row rendered on its own, as the renderer prints it."""
    return render_rows([Row(label, marker, value, indent)])[0]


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


def _render(lines: Sequence[Line]) -> str:
    """Render a section's lines to text (test helper)."""
    return "\n".join(render_rows(lines))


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


@pytest.fixture
def mock_labels_config() -> dict[str, Any]:
    """Fixture providing standard mock labels configuration.

    This fixture reduces duplication across coordinator tests by providing
    a consistent mock label configuration structure.

    Returns:
        Dict with 'workflow_labels' and 'ignore_labels' keys matching
        the structure from config/labels.json
    """
    return {
        "workflow_labels": [
            {
                "name": "status-02:awaiting-planning",
                "category": "bot_pickup",
                "internal_id": "awaiting_planning",
            },
            {
                "name": "status-03:planning",
                "category": "bot_busy",
                "internal_id": "planning",
            },
            {
                "name": "status-05:plan-ready",
                "category": "bot_pickup",
                "internal_id": "plan_ready",
            },
            {
                "name": "status-06:implementing",
                "category": "bot_busy",
                "internal_id": "implementing",
            },
            {
                "name": "status-08:ready-pr",
                "category": "bot_pickup",
                "internal_id": "ready_pr",
            },
            {
                "name": "status-09:pr-creating",
                "category": "bot_busy",
                "internal_id": "pr_creating",
            },
        ],
        "ignore_labels": [
            {
                "name": "Overview",
                "color": "d4c5f9",
                "description": "Groups other issues; not processed by mcp-coder.",
            }
        ],
    }


@pytest.fixture(autouse=True)
def _mock_resolve_claude_settings_path() -> Generator[None, None, None]:
    """Auto-mock resolve_claude_settings_path to return None across CLI command modules.

    Prevents tests from auto-detecting the real project's .claude/settings.local.json
    when args.settings is None. Tests can override by patching the function explicitly.
    """
    modules = [
        "mcp_coder.cli.commands.check_branch_status",
        "mcp_coder.cli.commands.create_plan",
        "mcp_coder.cli.commands.create_pr",
        "mcp_coder.cli.commands.icoder",
        "mcp_coder.cli.commands.implement",
        "mcp_coder.cli.commands.prompt",
        "mcp_coder.cli.commands.verify",
    ]
    from contextlib import ExitStack

    with ExitStack() as stack:
        for mod in modules:
            stack.enter_context(
                patch(f"{mod}.resolve_claude_settings_path", return_value=None)
            )
        yield


@pytest.fixture(autouse=True)
def _mock_enable_crash_logging() -> Generator[None, None, None]:
    """Auto-mock enable_crash_logging across the workflow command modules.

    Keeps tests from writing empty crash logs to the real filesystem and from
    repointing the pytest worker's faulthandler. Tests can override by patching
    the function explicitly.
    """
    modules = [
        "mcp_coder.cli.commands.create_plan",
        "mcp_coder.cli.commands.create_pr",
        "mcp_coder.cli.commands.fix_ci",
        "mcp_coder.cli.commands.fix_conflict",
        "mcp_coder.cli.commands.implement",
        "mcp_coder.cli.commands.review",
    ]
    from contextlib import ExitStack

    with ExitStack() as stack:
        for mod in modules:
            stack.enter_context(patch(f"{mod}.enable_crash_logging"))
        yield


@pytest.fixture(autouse=True)
def _clear_retired_env_vars(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep CONFIG width independent of the developer's environment."""
    monkeypatch.delenv("MCP_CODER_LLM_LANGCHAIN_ENDPOINT", raising=False)


@pytest.fixture(autouse=True)
def _mock_verify_config() -> Generator[MagicMock, None, None]:
    """Auto-mock verify_config to return a default OK result.

    Tests that need a specific config result can override by patching
    verify_config explicitly inside the test body.
    """
    default = {
        "entries": [{"label": "Config file", "status": "ok", "value": "ok"}],
        "has_error": False,
    }
    with patch(
        "mcp_coder.cli.commands.verify.verify_config", return_value=default
    ) as mock:
        yield mock


@pytest.fixture(autouse=True)
def _mock_verify_github() -> Generator[MagicMock, None, None]:
    """Auto-mock verify_github to return a default OK result.

    Tests that need a specific GitHub result can override by patching
    verify_github explicitly inside the test body.
    """
    default = {
        "token_configured": {"ok": True, "value": "configured"},
        "overall_ok": True,
    }
    with patch(
        "mcp_coder.cli.commands.verify.verify_github", return_value=default
    ) as mock:
        yield mock


@pytest.fixture(autouse=True)
def _neutral_jenkins_verify() -> Generator[None, None, None]:
    """Keep execute_verify hermetic: no live Jenkins probes in CLI command tests.

    execute_verify reads the real ~/.mcp_coder/config.toml, so on a machine with
    [jenkins] configured the JENKINS sections would issue live HTTP. Patching the
    import site in verify.py returns the "unconfigured" tuple, which renders no
    section and stays exit-code neutral. test_verify_jenkins.py imports from
    mcp_coder.cli.commands.verify_jenkins directly and is unaffected.
    """
    with patch(f"{_VERIFY}.verify_jenkins", return_value=({}, {})):
        yield


@pytest.fixture(autouse=True)
def _mock_verify_git() -> Generator[MagicMock, None, None]:
    """Auto-mock verify_git to return a default OK result.

    Tests that need a specific git result can override by patching
    verify_git explicitly inside the test body.
    """
    default = {"overall_ok": True}
    with patch(
        "mcp_coder.cli.commands.verify.verify_git", return_value=default
    ) as mock:
        yield mock


@pytest.fixture(autouse=True)
def _mock_print_project_section() -> Generator[MagicMock, None, None]:
    """Auto-mock the PROJECT section: prints its header, returns True.

    execute_verify would otherwise resolve the formatter from whatever
    project_dir the test runs in. Tests that need a failing PROJECT section
    can override by patching _print_project_section explicitly. Tests calling
    it directly import from verify_sections and are unaffected.
    """

    def _header(
        _project_dir: Any, _symbols: Any, out: SectionBuilder, claude_env: Any = None
    ) -> bool:
        del claude_env
        out.section("PROJECT", [])
        return True

    with patch(
        "mcp_coder.cli.commands.verify._print_project_section",
        side_effect=_header,
    ) as mock:
        yield mock


@pytest.fixture(autouse=True)
def _mock_verify_file_access() -> Generator[MagicMock, None, None]:
    """Keep execute_verify off the repo's own .mcp-file-access."""
    default = {
        "rules_file": {
            "ok": True,
            "value": "absent - gitignore only",
            "severity": "error",
        },
        "overall_ok": True,
    }
    with patch(
        "mcp_coder.cli.commands.verify_file_access_section.verify_file_access",
        return_value=default,
    ) as mock:
        yield mock


@pytest.fixture(autouse=True)
def _mock_lookup_reference_projects() -> Generator[MagicMock, None, None]:
    """Keep execute_verify off the real .mcp.json and reference repos (no GitPython)."""
    with patch(
        "mcp_coder.cli.commands.verify_file_access_section._lookup_reference_projects",
        return_value=([], []),
    ) as mock:
        yield mock


@pytest.fixture(autouse=True)
def _mock_smoke_test_prompt_llm() -> Generator[MagicMock, None, None]:
    """Keep the MCP edit smoke test inside execute_verify off the real LLM."""
    with patch(
        "mcp_coder.cli.commands.verify_mcp_edit_smoke.prompt_llm",
        return_value={"text": "done"},
    ) as mock:
        yield mock


@pytest.fixture
def toolkit_with_ruff() -> Generator[None, None, None]:
    """Stub the toolkit so a non-formatter item (ruff) renders under ``format``."""
    from mcp_tools_py.toolkit import PythonToolkit

    with (
        patch(
            "mcp_coder.utils.toolkit_runner._toolkit_class",
            lambda _name: PythonToolkit,
        ),
        patch(
            "mcp_coder.cli.commands.verify_toolkit_rows.verify_toolkit",
            lambda _l, _p, a: (
                [VerifyItem("formatter", "ok"), VerifyItem("ruff", "ok")]
                if a == "format"
                else []
            ),
        ),
    ):
        yield


@pytest.fixture(autouse=True)
def _mock_github_security_rows() -> Generator[MagicMock, None, None]:
    """Auto-mock github_security_rows to an all-ok default (keeps CLI tests hermetic)."""
    default = {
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
    with patch(
        "mcp_coder.cli.commands.verify.github_security_rows",
        return_value=default,
    ) as mock:
        yield mock


@contextmanager
def _make_verify_mocks() -> Generator[dict[str, MagicMock], None, None]:
    """Patch the additional execute_verify mock surface for alignment smoke tests.

    Composes with the autouse ``_mock_verify_config`` and ``_mock_verify_github``
    fixtures (does NOT re-patch them). Mocks ``_validate_mcp_config`` to
    ``(True, "well-formed", [])`` so the MCP CONFIG validity row renders as a
    plain ``[OK]`` and the dynamic-width MCP CONFIG WARNINGS section (fed by the
    returned ``warnings`` list) is excluded from output; that per-section
    invariant is asserted in step_4.md tests. Exists in conftest so the
    alignment smoke test can drive ``execute_verify`` once.
    """
    _verify = "mcp_coder.cli.commands.verify"
    _lc_verify = "mcp_coder.llm.providers.langchain.verification"

    minimal_llm_response: dict[str, Any] = {
        "version": "1.0",
        "timestamp": "2026-01-01T00:00:00",
        "text": "OK",
        "session_id": None,
        "provider": "claude",
        "raw_response": {},
    }
    claude_ok: dict[str, Any] = {
        "cli_found": {"ok": True, "value": "YES"},
        "cli_works": {"ok": True, "value": "YES"},
        "api_integration": {"ok": True, "value": "OK", "error": None},
        "overall_ok": True,
    }
    mlflow_not_installed: dict[str, Any] = {
        "installed": {"ok": False, "value": "not installed"},
        "overall_ok": True,
    }
    mcp_servers_ok: dict[str, Any] = {
        "servers": {
            "mcp-tools-py": {
                "ok": True,
                "value": "3 tools",
                "tool_names": [
                    ("read_file", "Read"),
                    ("save_file", "Save"),
                    ("edit_file", "Edit"),
                ],
            }
        },
        "overall_ok": True,
    }
    claude_mcp_statuses = [
        ClaudeMCPStatus(name="mcp-tools-py", status_text="Connected", ok=True),
    ]
    smoke_row = _SMOKE_ROW

    with (
        patch(
            f"{_verify}.resolve_llm_method", return_value=("claude", "default")
        ) as resolve_llm,
        patch(f"{_verify}.verify_claude", return_value=claude_ok) as verify_claude_mock,
        patch(
            f"{_verify}.verify_mlflow", return_value=mlflow_not_installed
        ) as verify_mlflow_mock,
        patch(
            f"{_lc_verify}.verify_mcp_servers", return_value=mcp_servers_ok
        ) as verify_mcp_servers_mock,
        patch(
            f"{_verify}.prepare_llm_environment", return_value={"K": "V"}
        ) as prepare_env_mock,
        patch(
            f"{_verify}.parse_claude_mcp_list", return_value=claude_mcp_statuses
        ) as parse_mcp_mock,
        patch(
            f"{_verify}.prompt_llm", return_value=minimal_llm_response
        ) as prompt_mock,
        patch(
            f"{_verify}._run_mcp_edit_smoke_test", return_value=smoke_row
        ) as smoke_mock,
        patch(
            f"{_verify}._validate_mcp_config",
            return_value=(True, "well-formed", []),
        ) as validate_mcp_config_mock,
        patch(f"{_verify}.log_to_mlflow", create=True) as log_mlflow_mock,
        patch(
            f"{_verify}.resolve_mcp_config_path", return_value="/fake/.mcp.json"
        ) as resolve_mcp_mock,
        patch(
            f"{_verify}.find_claude_executable", return_value=None
        ) as find_claude_mock,
    ):
        yield {
            "resolve_llm_method": resolve_llm,
            "verify_claude": verify_claude_mock,
            "verify_mlflow": verify_mlflow_mock,
            "verify_mcp_servers": verify_mcp_servers_mock,
            "prepare_llm_environment": prepare_env_mock,
            "parse_claude_mcp_list": parse_mcp_mock,
            "prompt_llm": prompt_mock,
            "_run_mcp_edit_smoke_test": smoke_mock,
            "_validate_mcp_config": validate_mcp_config_mock,
            "log_to_mlflow": log_mlflow_mock,
            "resolve_mcp_config_path": resolve_mcp_mock,
            "find_claude_executable": find_claude_mock,
        }


# Patch target for lazily-imported langchain verification functions
_LC_VERIFY = "mcp_coder.llm.providers.langchain.verification"
_VERIFY = "mcp_coder.cli.commands.verify"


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
