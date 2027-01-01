"""The tool scripts start as real processes.

In-process tests cannot catch a script that fails to put ``tools/`` on
``sys.path``: ``tests/tools/conftest.py`` has already added it.
"""

import sys
from pathlib import Path

import pytest

from mcp_coder.utils.subprocess_runner import CommandOptions, execute_subprocess

_REPO = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize(
    ("script", "flags"),
    [
        # -S hides site-packages: these scripts must run without a working venv.
        ("tools/github_traffic/unlogged_spend.py", ["-S"]),
        ("tools/github_traffic/hub_log_report.py", ["-S"]),
        ("tools/github_traffic/live_spenders.py", []),
        ("tools/mlflow/get_latest_mlflow_db_entries.py", []),
        ("tools/mlflow/search_mlflow_artifacts.py", []),
        ("tools/mlflow/inspect_mlflow_run.py", []),
        ("tools/mlflow/extract_mlflow_tool_calls.py", []),
        ("tools/mlflow/extract_permission_events.py", []),
        ("tools/workflow_timing/extract_llm_timing.py", []),
        ("tools/workflow_timing/llm_time_report.py", []),
        ("tools/workflow_timing/build_timeline.py", []),
    ],
)
def test_script_starts(script: str, flags: list[str]) -> None:
    """``--help`` succeeds, so every import of the script resolves."""
    result = execute_subprocess(
        [sys.executable, *flags, str(_REPO / script), "--help"],
        # pytest's ``pythonpath`` does not reach a subprocess.
        CommandOptions(env={"PYTHONPATH": str(_REPO / "src")}, timeout_seconds=60),
    )

    assert result.return_code == 0, result.stderr
