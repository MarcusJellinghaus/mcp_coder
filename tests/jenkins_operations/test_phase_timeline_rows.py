"""Tests for the timeline functions of ``phase_timeline``."""

import json
from datetime import UTC, datetime, timedelta
from typing import Any

from mcp_coder.jenkins_operations.phase_timeline import (
    PhaseSpan,
    PipelineGaps,
    covered_seconds,
    jsonl_logs,
    phase_rows,
    pipeline_gaps,
    select_phases,
    uncovered,
)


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


def test_pipeline_gaps_phases_inside_build() -> None:
    phases = [_phase("a", 10.0, 30.0), _phase("b", 50.0, 80.0)]

    gaps = pipeline_gaps(phases, [], 0.0, 100.0)

    assert gaps == PipelineGaps((0.0, 10.0), (80.0, 100.0), [(30.0, 50.0)])


def test_pipeline_gaps_phases_at_or_beyond_build_bounds() -> None:
    at_bounds = pipeline_gaps([_phase("a", 0.0, 100.0)], [], 0.0, 100.0)
    beyond = pipeline_gaps([_phase("a", -5.0, 110.0)], [], 0.0, 100.0)

    assert at_bounds == PipelineGaps(None, None, [])
    assert beyond == PipelineGaps(None, None, [])


def test_pipeline_gaps_llm_interval_fills_hole() -> None:
    phases = [_phase("a", 10.0, 30.0), _phase("b", 50.0, 80.0)]

    gaps = pipeline_gaps(phases, [(25.0, 55.0)], 0.0, 100.0)

    assert not gaps.holes


def test_pipeline_gaps_returns_holes_of_any_length() -> None:
    phases = [_phase("a", 10.0, 30.0), _phase("b", 30.5, 80.0)]

    gaps = pipeline_gaps(phases, [], 10.0, 80.0)

    assert gaps.holes == [(30.0, 30.5)]


def test_pipeline_gaps_without_phases() -> None:
    assert pipeline_gaps([], [(0.0, 5.0)], 0.0, 100.0) == PipelineGaps(None, None, [])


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
