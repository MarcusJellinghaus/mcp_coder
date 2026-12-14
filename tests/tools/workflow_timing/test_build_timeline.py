"""Tests for the self-time timeline functions of ``build_timeline.py``."""

import importlib
from typing import Any

from mcp_coder.jenkins_operations.phase_timeline import PhaseSpan

# The tool modules live in tools/workflow_timing (put on sys.path by conftest.py);
# import them by name at runtime, as the scripts do.
build_timeline = importlib.import_module("build_timeline")

timeline_rows = build_timeline.timeline_rows
is_mcp_server_log = build_timeline.is_mcp_server_log
_fmt = build_timeline._fmt  # pylint: disable=protected-access


def _phase(name: str, start: float, end: float, step: str | None = None) -> Any:
    return PhaseSpan(name, start, end, "ok", "implement", step)


def test_timeline_rows_with_phases() -> None:
    outer = _phase("outer", 10.0, 150.0, step="2")
    child = _phase("child", 20.0, 30.0)
    later = _phase("later", 170.0, 180.0)

    rows, lines = timeline_rows([outer, child, later], [(40.0, 100.0)], 0.0, 200.0, 5.0)

    assert (0.0, 10.0, "pipeline time") in rows
    assert (180.0, 200.0, "pipeline time") in rows
    assert [r for r in rows if r[2] == "unexplained"] == [(150.0, 170.0, "unexplained")]
    assert (10.0, 150.0, f"phase outer step=2 ok self {_fmt(70.0)}") in rows
    assert (20.0, 30.0, f"  phase child ok self {_fmt(10.0)}") in rows
    assert (170.0, 180.0, f"phase later ok self {_fmt(10.0)}") in rows
    assert len(lines) == 1
    summary = lines[0]
    for value in (200.0, 10.0, 90.0, 60.0, 20.0):
        assert _fmt(value) in summary
    assert summary.startswith(f"build {_fmt(200.0)} = ")


def test_timeline_rows_without_phases_shows_notice_and_llm_gaps() -> None:
    rows, lines = timeline_rows([], [(40.0, 100.0)], 0.0, 200.0, 5.0)

    assert rows == [
        (0.0, 40.0, "outside LLM (mcp-coder, git, GitHub, CI)"),
        (100.0, 200.0, "outside LLM (mcp-coder, git, GitHub, CI)"),
    ]
    assert lines[0] == (
        "No phase lines in the archived mcp_coder_*.jsonl logs or the console"
        " (the console needs INFO log level)"
    )
    assert lines[-1].startswith(f"build {_fmt(200.0)} = ")


_PATHS = [
    "repo/logs/mcp_coder_implement_20261214T101500Z_4242.jsonl",
    "repo/logs/mcp_tools_py_20261214.log",
    "repo/logs/claude-sessions/x.ndjson",
]


def test_is_mcp_server_log_excludes_mcp_coder_files() -> None:
    assert [is_mcp_server_log(p) for p in _PATHS] == [False, True, False]
