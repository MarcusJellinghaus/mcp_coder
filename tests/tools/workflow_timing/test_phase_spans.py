"""Tests for ``phase_spans``: pairing log_phase lines of a Jenkins console."""

import importlib
from datetime import datetime

# The tool modules live in tools/workflow_timing (put on sys.path by conftest.py);
# import them by name at runtime, as the scripts do.
_sources = importlib.import_module("_sources")

phase_spans = _sources.phase_spans
PhaseSpan = _sources.PhaseSpan

_LOGGER = "mcp_coder.workflow_utils.phase_log - INFO - "
_WF = "workflow=review-implementation"

CONSOLE = "\n".join(
    [
        "Started by user AutoRunner",
        "[2026-12-08T10:00:00.000Z] 2026-12-08 11:00:00,000 - "
        + _LOGGER
        + f"phase=review_round event=start {_WF} step=1",
        "2026-12-08 11:00:01,000 - "
        + _LOGGER
        + f"phase=branch_status event=start {_WF}",
        "plain output from a subprocess",
        "[2026-12-08T10:00:03.500Z] 2026-12-08 11:00:03,500 - "
        + _LOGGER
        + f"phase=branch_status event=end status=ok duration_s=2.5 {_WF}",
        "2026-12-08 11:00:04,000 - mcp_coder.x - WARNING - something happened",
        '{"asctime": "2026-12-08 11:00:04,500", "message": "Starting pytest check"}',
        "2026-12-08 11:00:05,000 - " + _LOGGER + f"phase=commit event=start {_WF}",
        "2026-12-08 11:00:06,000 - "
        + _LOGGER
        + f"phase=commit event=end status=error duration_s=1.0 {_WF}",
        "2026-12-08 11:00:10,000 - "
        + _LOGGER
        + f"phase=review_round event=end status=ok duration_s=10.0 {_WF} step=1",
        "2026-12-08 11:00:11,000 - "
        + _LOGGER
        + "phase=ci_wait event=start workflow=implement",
        "2026-12-08 11:00:12,000 - "
        + _LOGGER
        + "phase=ci_wait event=start workflow=implement",
        "2026-12-08 11:00:13,000 - "
        + _LOGGER
        + "phase=ci_wait event=end status=ok duration_s=1.0 workflow=implement",
        "2026-12-08 11:00:20,000 - "
        + _LOGGER
        + "phase=ci_wait event=end status=exit duration_s=9.0 workflow=implement",
        "2026-12-08 11:00:25,000 - "
        + _LOGGER
        + "phase=push event=end status=ok duration_s=2.5 workflow=implement",
        "2026-12-08 11:00:26,000 - "
        + _LOGGER
        + "phase=finalisation event=start workflow=implement",
        "2026-12-08 11:00:27,000 - "
        + _LOGGER
        + "phase=label event=start workflow=implement",
        "2026-12-08 11:00:28,000 - "
        + _LOGGER
        + "phase=label event=end status=ok duration_s=2.0 workflow=implement",
        "2026-12-08 11:00:29,000 - mcp_coder.x - INFO - not a phase line",
    ]
)


def _ts(clock: str) -> float:
    """Epoch seconds of ``2026-12-08 <clock>``, parsed as the parser does."""
    return datetime.strptime(f"2026-12-08 {clock}", "%Y-%m-%d %H:%M:%S,%f").timestamp()


def test_phase_spans_pairs_lines_in_start_order() -> None:
    spans = phase_spans(CONSOLE)

    assert spans == [
        PhaseSpan(
            "review_round",
            _ts("11:00:00,000"),
            _ts("11:00:10,000"),
            "ok",
            "review-implementation",
            "1",
        ),
        PhaseSpan(
            "branch_status",
            _ts("11:00:01,000"),
            _ts("11:00:03,500"),
            "ok",
            "review-implementation",
            None,
        ),
        PhaseSpan(
            "commit",
            _ts("11:00:05,000"),
            _ts("11:00:06,000"),
            "error",
            "review-implementation",
            None,
        ),
        PhaseSpan(
            "ci_wait",
            _ts("11:00:11,000"),
            _ts("11:00:20,000"),
            "exit",
            "implement",
            None,
        ),
        PhaseSpan(
            "ci_wait",
            _ts("11:00:12,000"),
            _ts("11:00:13,000"),
            "ok",
            "implement",
            None,
        ),
        PhaseSpan(
            "push",
            _ts("11:00:22,500"),
            _ts("11:00:25,000"),
            "ok",
            "implement",
            None,
        ),
        PhaseSpan(
            "finalisation",
            _ts("11:00:26,000"),
            _ts("11:00:28,000"),
            "unfinished",
            "implement",
            None,
        ),
        PhaseSpan(
            "label",
            _ts("11:00:27,000"),
            _ts("11:00:28,000"),
            "ok",
            "implement",
            None,
        ),
    ]


def test_phase_spans_end_without_start_uses_duration() -> None:
    line = (
        "2026-12-08 11:00:25,000 - "
        + _LOGGER
        + "phase=push event=end status=ok duration_s=2.5 workflow=implement"
    )

    (span,) = phase_spans(line)

    assert span.start == _ts("11:00:25,000") - 2.5
    assert span.end == _ts("11:00:25,000")


def test_phase_spans_ties_put_longer_span_first() -> None:
    lines = "\n".join(
        [
            "2026-12-08 11:00:00,000 - "
            + _LOGGER
            + "phase=inner event=start workflow=unknown",
            "2026-12-08 11:00:01,000 - "
            + _LOGGER
            + "phase=inner event=end status=ok duration_s=1.0 workflow=unknown",
            "2026-12-08 11:00:05,000 - "
            + _LOGGER
            + "phase=outer event=end status=ok duration_s=5.0 workflow=unknown",
        ]
    )

    assert [p.name for p in phase_spans(lines)] == ["outer", "inner"]


def test_phase_spans_empty_text() -> None:
    assert not phase_spans("")
