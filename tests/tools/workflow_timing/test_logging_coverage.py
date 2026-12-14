"""Tests for the logging-coverage field counts."""

import importlib
from typing import Any

# The tool modules live in tools/workflow_timing (put on sys.path by conftest.py);
# import them by name at runtime, as the scripts do.
_coverage = importlib.import_module("logging_coverage")

step_field_counts = _coverage.step_field_counts


def _step(workflow: str | None, **fields: Any) -> dict[str, Any]:
    row: dict[str, Any] = {
        "run_id": "r",
        "step": 1,
        "session_id": None,
        "workflow": workflow,
        "step_name": None,
        "branch_name": None,
        "stream_file_url": None,
        "started_at": None,
        "ended_at": None,
        "status": None,
        "tags": {},
        "has_duration_metric": False,
    }
    row.update(fields)
    return row


def test_step_field_counts_only_jenkins_workflows() -> None:
    steps = [
        _step(
            "implement",
            step_name="implement_task",
            session_id="s",
            stream_file_url="u",
            started_at="2026-12-13T10:00:00+00:00",
            has_duration_metric=True,
            tags={"workflow": "implement", "ci.build_url": "https://j/1/"},
        ),
        _step("prompt", step_name="x", tags={"ci.build_url": "https://j/2/"}),
        _step(None, step_name="y"),
    ]

    per_wf, fields, n = step_field_counts(steps)

    assert per_wf == {"implement": 1, "prompt": 1, "unknown": 1}
    assert n == 1
    assert fields["step_name set"] == 1
    assert fields["session_id set"] == 1
    assert fields["stream_file_url set"] == 1
    assert fields["duration_ms metric"] == 1
    assert fields["step times set"] == 1
    assert fields["branch_name set"] == 0
    assert fields["tag workflow"] == 1
    assert fields["tag ci.build_url"] == 1
    assert fields["tag repo"] == 0


def test_step_field_counts_empty_tag_not_counted() -> None:
    steps = [_step("fix-ci", tags={"ci.build_url": ""})]

    _per_wf, fields, n = step_field_counts(steps)

    assert n == 1
    assert fields["tag ci.build_url"] == 0
