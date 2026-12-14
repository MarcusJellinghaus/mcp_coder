"""Tests for the self-time timeline functions of ``build_timeline.py``."""

import importlib
import json
from datetime import UTC, datetime, timedelta
from typing import Any

# The tool modules live in tools/workflow_timing (put on sys.path by conftest.py);
# import them by name at runtime, as the scripts do.
build_timeline = importlib.import_module("build_timeline")
_sources = importlib.import_module("_sources")

PhaseSpan = _sources.PhaseSpan
covered_seconds = build_timeline.covered_seconds
uncovered = build_timeline.uncovered
phase_rows = build_timeline.phase_rows
timeline_rows = build_timeline.timeline_rows
select_phases = build_timeline.select_phases
jsonl_logs = build_timeline.jsonl_logs
is_mcp_server_log = build_timeline.is_mcp_server_log
_fmt = build_timeline._fmt  # pylint: disable=protected-access


def _phase(name: str, start: float, end: float, step: str | None = None) -> Any:
    return PhaseSpan(name, start, end, "ok", "implement", step)


def test_covered_seconds_merges_overlaps_and_clips() -> None:
    intervals = [(0.0, 10.0), (5.0, 15.0), (20.0, 30.0), (40.0, 50.0)]

    assert covered_seconds(intervals, 0.0, 100.0) == 35.0
    assert covered_seconds(intervals, 8.0, 25.0) == 12.0
    assert covered_seconds([], 0.0, 10.0) == 0.0


def test_uncovered_returns_holes_in_order() -> None:
    intervals = [(20.0, 30.0), (5.0, 10.0), (8.0, 12.0)]

    assert uncovered(intervals, 0.0, 40.0) == [(0.0, 5.0), (12.0, 20.0), (30.0, 40.0)]
    assert uncovered([], 0.0, 40.0) == [(0.0, 40.0)]
    assert not uncovered([(0.0, 50.0)], 10.0, 40.0)


def test_phase_rows_self_time_and_depth() -> None:
    outer = _phase("outer", 0.0, 100.0)
    child = _phase("child", 10.0, 30.0)

    rows = phase_rows([outer, child], [(40.0, 70.0)])

    assert rows == [(outer, 0, 50.0), (child, 1, 20.0)]


def test_phase_rows_fallback_start_within_tolerance_is_contained() -> None:
    outer = _phase("outer", 10.0, 100.0)
    child = _phase("child", 9.95, 20.0)

    rows = phase_rows([child, outer], [])

    assert rows[0][1] == 1
    assert rows[1][1] == 0
    assert abs(rows[1][2] - 80.0) < 1e-9


def test_phase_rows_self_time_never_negative() -> None:
    phase = _phase("ci_wait", 10.0, 20.0)

    assert phase_rows([phase], [(0.0, 30.0)]) == [(phase, 0, 0.0)]


def test_phase_rows_sequential_equal_phases_are_not_nested() -> None:
    first = _phase("commit", 0.0, 10.0)
    second = _phase("push", 10.0, 20.0)
    same = _phase("push", 10.0, 20.0)

    rows = phase_rows([first, second, same], [])

    assert [depth for _, depth, _ in rows] == [0, 0, 0]
    assert [self_s for _, _, self_s in rows] == [10.0, 10.0, 10.0]


def test_phase_rows_phase_starting_just_after_another_is_not_its_child() -> None:
    rebase = _phase("rebase", 100.00, 105.00)
    formatter_config = _phase("formatter_config", 105.02, 105.05)

    rows = phase_rows([rebase, formatter_config], [])

    assert [depth for _, depth, _ in rows] == [0, 0]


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


_T0 = datetime(2026, 12, 8, 10, tzinfo=UTC)


def _record(message: str, offset_s: float) -> str:
    """One phase record of a detailed log file, ``offset_s`` after ``_T0``."""
    return json.dumps(
        {
            "asctime": "2026-12-08 11:00:00,000",
            "levelname": "INFO",
            "name": "mcp_coder.workflow_utils.phase_log",
            "message": message,
            "timestamp": (_T0 + timedelta(seconds=offset_s)).isoformat(),
        }
    )


_CONSOLE = "\n".join(
    [
        "2026-12-08 11:00:00,000 - mcp_coder.workflow_utils.phase_log - INFO - "
        "phase=rebase event=start workflow=implement",
        "2026-12-08 11:00:04,000 - mcp_coder.workflow_utils.phase_log - INFO - "
        "phase=rebase event=end status=ok duration_s=4.0 workflow=implement",
    ]
)


def test_select_phases_pairs_within_each_file() -> None:
    file_a = "\n".join(
        [
            _record("phase=ci_wait event=start workflow=implement", 0),
            _record(
                "phase=ci_wait event=end status=ok duration_s=10.0 workflow=implement",
                10,
            ),
        ]
    )
    file_b = _record("phase=ci_wait event=start workflow=implement", 5)

    phases, source = select_phases([file_a, file_b], "")

    t0 = _T0.timestamp()
    assert [(p.start, p.end, p.status) for p in phases] == [
        (t0, t0 + 10, "ok"),
        (t0 + 5, t0 + 5, "unfinished"),
    ]
    assert source.startswith("2 ")


def test_select_phases_files_take_priority_over_console() -> None:
    file_a = _record("phase=label event=start workflow=implement", 0)

    phases, source = select_phases([file_a], _CONSOLE)

    assert [p.name for p in phases] == ["label"]
    assert source != "console"


def test_select_phases_without_files_uses_console() -> None:
    phases, source = select_phases([], _CONSOLE)

    assert [p.name for p in phases] == ["rebase"]
    assert source == "console"


_PATHS = [
    "repo/logs/mcp_coder_implement_20261214T101500Z_4242.jsonl",
    "repo/logs/mcp_tools_py_20261214.log",
    "repo/logs/claude-sessions/x.ndjson",
]


def test_jsonl_logs_selects_mcp_coder_files() -> None:
    assert jsonl_logs(_PATHS) == [_PATHS[0]]


def test_is_mcp_server_log_excludes_mcp_coder_files() -> None:
    assert [is_mcp_server_log(p) for p in _PATHS] == [False, True, False]
