"""Tests for the pytest split per step of ``analyze_llm_timing.py``."""

import csv
import importlib
from pathlib import Path
from typing import Any

import pytest

# The tool modules live in tools/workflow_timing (put on sys.path by conftest.py);
# import them by name at runtime, as the scripts do.
analyze_llm_timing = importlib.import_module("analyze_llm_timing")

_TURN_COLUMNS = ["session_id", "workflow", "step", "issue", "start", "wall_s"]
_TOOL_COLUMNS = [
    "session_id",
    "workflow",
    "step",
    "tool",
    "bucket",
    "duration_s",
    "queued_s",
    "is_error",
    "args",
    "test_paths",
    "pytest_kind",
]


def _write(path: Path, columns: list[str], rows: list[dict[str, Any]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def _tool(session: str, bucket: str, seconds: float, kind: str) -> dict[str, Any]:
    is_pytest = bucket == "pytest"
    return {
        "session_id": session,
        "workflow": "implement",
        "step": "implement_step",
        "tool": f"mcp__t__{bucket}",
        "bucket": bucket,
        "duration_s": seconds,
        "queued_s": 0,
        "is_error": False,
        "args": f"call of {seconds} s",
        "test_paths": (kind == "targeted") if is_pytest else "",
        "pytest_kind": kind,
    }


def _write_csvs(base: Path) -> None:
    """Two implement-step turns with three pytest calls and one read."""
    turns = [
        {
            "session_id": session,
            "workflow": "implement",
            "step": "implement_step",
            "issue": "1234",
            "start": f"2026-12-01T10:{minute:02d}:00",
            "wall_s": 600,
            "t:tool:pytest": 100,
        }
        for session, minute in (("s1", 0), ("s2", 20))
    ]
    tools = [
        _tool("s1", "pytest", 60, "unit_suite"),
        _tool("s2", "pytest", 120, "unit_suite"),
        _tool("s2", "pytest", 10, "targeted"),
        _tool("s1", "read", 1, ""),
    ]
    _write(base / "llm_timing_turns.csv", _TURN_COLUMNS + ["t:tool:pytest"], turns)
    _write(base / "llm_timing_tools.csv", _TOOL_COLUMNS, tools)


def test_pytest_split_per_step(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _write_csvs(tmp_path)
    assert analyze_llm_timing.main(["--input", str(tmp_path), "--slowest", "0"]) == 0

    out = capsys.readouterr().out
    assert "## pytest split per step" in out
    split = out.split("## pytest split per step", 1)[1].splitlines()
    rows = [line.split() for line in split if "implement/implement_step" in line]
    by_kind = {row[1]: row[1:] for row in rows}

    assert by_kind["unit_suite"] == ["unit_suite", "2", "3.0", "90.0", "1.00"]
    assert by_kind["targeted"][-1] == "0.50"
    assert set(by_kind) == {"unit_suite", "targeted"}
