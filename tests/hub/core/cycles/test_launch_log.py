"""Tests for hub.core.cycles.launch_log: line format and change-only ``skipped``."""

from __future__ import annotations

import logging
from datetime import UTC, datetime

import pytest

from mcp_coder.hub.core.cycles.launch_log import LOGGER_NAME, LaunchLog, format_outcome
from mcp_coder.workflows.vscodeclaude.types import LaunchOutcome, LaunchOutcomeKind

AT = datetime(2026, 1, 1, tzinfo=UTC)


def _o(
    kind: LaunchOutcomeKind,
    reason: str = "",
    issue: int | None = 7,
    repo: str = "owner/repo",
) -> LaunchOutcome:
    return LaunchOutcome(repo, issue, kind, reason, AT)


def _lines(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [
        r.getMessage()
        for r in caplog.records
        if r.name == LOGGER_NAME and r.levelno == logging.INFO
    ]


def _capture(caplog: pytest.LogCaptureFixture) -> pytest.LogCaptureFixture:
    caplog.set_level(logging.INFO, logger=LOGGER_NAME)
    return caplog


@pytest.mark.parametrize(
    "kind",
    ["started", "restarted", "deleted", "would_delete", "removed_missing", "skipped"],
)
def test_format_outcome_every_kind(kind: LaunchOutcomeKind) -> None:
    assert format_outcome(_o(kind, "why")) == f"owner/repo#7 {kind}: why"


def test_format_outcome_without_issue_has_no_number() -> None:
    assert (
        format_outcome(_o("skipped", "at capacity (3/3)", issue=None))
        == "owner/repo skipped: at capacity (3/3)"
    )


def test_format_outcome_empty_reason_has_no_colon() -> None:
    assert format_outcome(_o("started")) == "owner/repo#7 started"


def test_non_skipped_outcomes_log_every_call(
    caplog: pytest.LogCaptureFixture,
) -> None:
    logs = _capture(caplog)
    log = LaunchLog()
    outcomes = [_o("started"), _o("deleted", issue=8), _o("restarted", "stale", 9)]

    log.emit(outcomes)
    log.emit(outcomes)

    expected = [
        "owner/repo#7 started",
        "owner/repo#8 deleted",
        "owner/repo#9 restarted: stale",
    ]
    assert _lines(logs) == expected * 2


def test_skipped_logs_once_for_identical_calls(
    caplog: pytest.LogCaptureFixture,
) -> None:
    logs = _capture(caplog)
    log = LaunchLog()

    log.emit([_o("skipped", "HOLD")])
    log.emit([_o("skipped", "HOLD")])

    assert _lines(logs) == ["owner/repo#7 skipped: HOLD"]


def test_skipped_logs_again_when_reason_changes(
    caplog: pytest.LogCaptureFixture,
) -> None:
    logs = _capture(caplog)
    log = LaunchLog()

    log.emit([_o("skipped", "HOLD")])
    log.emit([_o("skipped", "cleanup SKIP")])

    assert _lines(logs) == [
        "owner/repo#7 skipped: HOLD",
        "owner/repo#7 skipped: cleanup SKIP",
    ]


def test_capacity_count_change_does_not_relog(
    caplog: pytest.LogCaptureFixture,
) -> None:
    logs = _capture(caplog)
    log = LaunchLog()

    log.emit([_o("skipped", "at capacity (3/3)", issue=None)])
    log.emit([_o("skipped", "at capacity (4/4)", issue=None)])

    assert _lines(logs) == ["owner/repo skipped: at capacity (3/3)"]


def test_skipped_that_disappears_and_returns_logs_again(
    caplog: pytest.LogCaptureFixture,
) -> None:
    logs = _capture(caplog)
    log = LaunchLog()

    log.emit([_o("skipped", "HOLD")])
    log.emit([])
    log.emit([_o("skipped", "HOLD")])

    assert _lines(logs) == ["owner/repo#7 skipped: HOLD"] * 2


def test_instances_do_not_share_memory(caplog: pytest.LogCaptureFixture) -> None:
    logs = _capture(caplog)
    LaunchLog().emit([_o("skipped", "HOLD")])
    LaunchLog().emit([_o("skipped", "HOLD")])

    assert _lines(logs) == ["owner/repo#7 skipped: HOLD"] * 2
