"""Tests for ``phase_spans``: pairing log_phase lines of a Jenkins console."""

import json
from datetime import UTC, datetime, timedelta
from typing import Any

from mcp_coder.jenkins_operations.phase_timeline import (
    PhaseSpan,
    console_offset,
    phase_spans,
)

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


def test_phase_spans_console_line_without_event_is_ignored() -> None:
    lines = "\n".join(
        [
            "2026-12-08 11:00:00,000 - "
            + _LOGGER
            + "phase=finalisation event=start workflow=implement",
            "2026-12-08 11:00:02,000 - "
            + _LOGGER
            + "phase=label event=end status=ok duration_s=1.0 workflow=implement",
            "2026-12-08 11:00:09,000 - " + _LOGGER + "phase=x workflow=implement",
        ]
    )

    spans = phase_spans(lines)

    unfinished = next(p for p in spans if p.status == "unfinished")
    assert unfinished.end == _ts("11:00:02,000")
    assert [p.name for p in spans] == ["finalisation", "label"]


_PHASE_LOGGER = "mcp_coder.workflow_utils.phase_log"


def _record(message: str, name: str = _PHASE_LOGGER, **extra: Any) -> str:
    """One JSON log record as the detailed log file writes it."""
    rec: dict[str, Any] = {
        "asctime": "2026-12-08 11:00:00,000",
        "levelname": "INFO",
        "name": name,
        "message": message,
    }
    rec.update(extra)
    return json.dumps(rec)


def test_phase_spans_pairs_json_records() -> None:
    lines = "\n".join(
        [
            _record(
                f"phase=commit event=start {_WF}",
                timestamp="2026-12-08T10:00:00+00:00",
            ),
            _record(
                f"phase=commit event=end status=ok duration_s=2.5 {_WF}",
                timestamp="2026-12-08T10:00:02.500000+00:00",
            ),
        ]
    )

    start = datetime(2026, 12, 8, 10, tzinfo=UTC).timestamp()
    assert phase_spans(lines) == [
        PhaseSpan("commit", start, start + 2.5, "ok", "review-implementation", None)
    ]


def test_phase_spans_ignores_non_phase_json_records() -> None:
    end = f"phase=commit event=end status=ok duration_s=1.0 {_WF}"
    lines = "\n".join(
        [
            _record(end, name="mcp_coder.other", timestamp="2026-12-08T10:00:00+00:00"),
            _record("commit done", timestamp="2026-12-08T10:00:00+00:00"),
            _record(end),
            _record(end, timestamp="not-a-time"),
            _record(end, timestamp="2026-12-08T10:00:00"),
            '{"name": "' + _PHASE_LOGGER + '", "message": "phase=commit event=end',
        ]
    )

    assert not phase_spans(lines)


def _stamped(utc: str, local: str) -> str:
    """A console line with a Timestamper ISO prefix and an asctime."""
    return f"[{utc}Z] {local} - mcp_coder.x - INFO - hello"


def test_console_offset_cet() -> None:
    text = _stamped("2026-12-08T10:00:00.000", "2026-12-08 11:00:00,000")

    assert console_offset(text) == timedelta(hours=1)


def test_console_offset_rounds_skew_to_quarter_hour() -> None:
    text = _stamped("2026-12-08T10:00:02.900", "2026-12-08 11:00:00,000")

    assert console_offset(text) == timedelta(hours=1)


def test_console_offset_negative_zone() -> None:
    text = _stamped("2026-12-08T15:00:00.000", "2026-12-08 10:00:00,000")

    assert console_offset(text) == timedelta(hours=-5)


def test_console_offset_half_hour_zone() -> None:
    text = _stamped("2026-12-08T10:00:00", "2026-12-08 15:30:00,000")

    assert console_offset(text) == timedelta(hours=5, minutes=30)


def test_console_offset_none_without_iso_prefix() -> None:
    text = "\n".join(
        [
            "2026-12-08 11:00:00,000 - mcp_coder.x - INFO - no prefix",
            "[10:00:00] 2026-12-08 11:00:00,000 - mcp_coder.x - INFO - short prefix",
        ]
    )

    assert console_offset(text) is None
    assert console_offset("") is None


def test_console_offset_first_matching_line_wins() -> None:
    text = "\n".join(
        [
            "Started by user AutoRunner",
            "[10:00:00] 2026-12-08 11:00:00,000 - mcp_coder.x - INFO - short prefix",
            _stamped("2026-12-08T10:00:00.000", "2026-12-08 12:00:00,000"),
            _stamped("2026-12-08T10:00:00.000", "2026-12-08 11:00:00,000"),
        ]
    )

    assert console_offset(text) == timedelta(hours=2)
