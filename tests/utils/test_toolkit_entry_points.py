"""Smoke test: the real toolkit registry loads and runs mcp-tools-py.

Runs the unpatched path — ``mcp_coder.toolkits`` entry point → load →
describe → run — against the installed packages. The shape of the findings
is not asserted here; that belongs to the toolkit contract test upstream.
"""

from pathlib import Path

import pytest

from mcp_coder.utils.toolkit_runner import load_toolkit, run_request

pytestmark = [pytest.mark.toolkit_integration, pytest.mark.real_toolkit_config]


def test_mcp_tools_py_loads_and_runs_through_entry_point(tmp_path: Path) -> None:
    """mcp-tools-py loads by entry point and reports the failing test."""
    (tmp_path / "pyproject.toml").write_text(
        '[tool.mcp-coder.toolkit]\ntoolkit = "mcp-tools-py"\n', encoding="utf-8"
    )
    tests_dir = tmp_path / "tests"
    tests_dir.mkdir()
    (tests_dir / "test_sample.py").write_text(
        "def test_pass():\n    assert True\n\n\ndef test_fail():\n    assert False\n",
        encoding="utf-8",
    )

    loaded = load_toolkit(tmp_path)
    assert loaded.name == "mcp-tools-py"

    result = run_request(loaded, tmp_path, "test@quick")
    assert result.status == "findings", result.summary
    assert result.findings
