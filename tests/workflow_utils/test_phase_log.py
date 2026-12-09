"""Tests for the ``log_phase`` context manager / decorator."""

import logging
import re
from collections.abc import Callable

import pytest

from mcp_coder.llm.run_context import set_workflow
from mcp_coder.workflow_utils.phase_log import log_phase

PhaseLines = Callable[[], list[dict[str, str]]]


def test_success_logs_start_and_end(phase_lines: PhaseLines) -> None:
    """A clean exit logs a start and an ``ok`` end line with the workflow."""
    set_workflow("implement")

    with log_phase("commit"):
        pass

    start, end = phase_lines()
    assert start == {"phase": "commit", "event": "start", "workflow": "implement"}
    assert end["phase"] == "commit"
    assert end["event"] == "end"
    assert end["status"] == "ok"
    assert re.fullmatch(r"\d+\.\d", end["duration_s"])
    assert end["workflow"] == "implement"
    assert "step" not in end
    assert set(end) == {"phase", "event", "status", "duration_s", "workflow"}


def test_step_on_both_lines(phase_lines: PhaseLines) -> None:
    """``step`` is appended to the start and the end line."""
    set_workflow("implement")

    with log_phase("task", step=3):
        pass

    start, end = phase_lines()
    assert start["step"] == "3"
    assert end["step"] == "3"


def test_exception_logs_error_and_propagates(phase_lines: PhaseLines) -> None:
    """An exception gives ``status=error`` and the same object propagates."""
    error = ValueError("boom")

    with pytest.raises(ValueError) as exc_info:
        with log_phase("push"):
            raise error

    assert exc_info.value is error
    _, end = phase_lines()
    assert end["status"] == "error"


def test_fail_marks_error_without_exception(phase_lines: PhaseLines) -> None:
    """``phase.fail()`` gives ``status=error`` and raises nothing."""
    with log_phase("prerequisites") as phase:
        phase.fail()

    assert phase.failed is True
    _, end = phase_lines()
    assert end["status"] == "error"


def test_decorator_keeps_return_value_and_logs_per_call(
    phase_lines: PhaseLines,
) -> None:
    """A decorated function keeps its return value and logs once per call."""

    @log_phase("formatter")
    def run() -> bool:
        return False

    assert run() is False
    assert run() is False

    lines = phase_lines()
    assert [(line["phase"], line["event"]) for line in lines] == [
        ("formatter", "start"),
        ("formatter", "end"),
        ("formatter", "start"),
        ("formatter", "end"),
    ]
    assert lines[1]["status"] == "ok"
    assert lines[3]["status"] == "ok"


@pytest.mark.parametrize("exc_type", [SystemExit, KeyboardInterrupt])
def test_exit_status_and_reraise(
    phase_lines: PhaseLines, exc_type: type[BaseException]
) -> None:
    """``SystemExit`` and ``KeyboardInterrupt`` give ``status=exit``."""
    with pytest.raises(exc_type):
        with log_phase("ci_wait"):
            raise exc_type(1)

    _, end = phase_lines()
    assert end["status"] == "exit"


def test_nesting_order_and_no_step_inheritance(phase_lines: PhaseLines) -> None:
    """Nested phases log in stack order; the inner one has no ``step``."""
    with log_phase("outer", step=2):
        with log_phase("inner"):
            pass

    lines = phase_lines()
    assert [(line["phase"], line["event"]) for line in lines] == [
        ("outer", "start"),
        ("inner", "start"),
        ("inner", "end"),
        ("outer", "end"),
    ]
    assert lines[0]["step"] == "2"
    assert lines[3]["step"] == "2"
    assert "step" not in lines[1]
    assert "step" not in lines[2]


def test_return_inside_with_logs_end(phase_lines: PhaseLines) -> None:
    """A ``return`` inside the block still logs an ``ok`` end line."""

    def helper() -> int:
        with log_phase("branch"):
            return 7

    assert helper() == 7
    _, end = phase_lines()
    assert end["event"] == "end"
    assert end["status"] == "ok"


def test_unknown_workflow(phase_lines: PhaseLines) -> None:
    """Without a workflow set, both lines carry ``workflow=unknown``."""
    with log_phase("label"):
        pass

    assert [line["workflow"] for line in phase_lines()] == ["unknown", "unknown"]


def test_all_lines_info(
    phase_lines: PhaseLines, caplog: pytest.LogCaptureFixture
) -> None:
    """Every phase line is INFO, also for ``status=error``."""
    with log_phase("ok_phase"):
        pass
    with pytest.raises(RuntimeError):
        with log_phase("error_phase"):
            raise RuntimeError("x")
    with log_phase("failed_phase") as phase:
        phase.fail()

    records = [r for r in caplog.records if r.getMessage().startswith("phase=")]
    assert len(records) == 6
    assert all(r.levelno == logging.INFO for r in records)
    assert [line["status"] for line in phase_lines() if line["event"] == "end"] == [
        "ok",
        "error",
        "error",
    ]
