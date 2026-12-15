"""OUTPUT-level console lines of the review lanes.

Each round logs ``<round label>: <what it does>`` start lines (they open a
Jenkins console section) and a ``<round label> verdict: '<decision>'`` outcome
line that must not match :data:`SECTION_PATTERN`. A run whose final label
update succeeded ends with ``<lane>: dismissed|handed off after …``. The shared ``env`` fixture in
``conftest`` mocks the LLM, git, rebase and CI externals.
"""

import logging
import re
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflows.review import after_steps, core, steps
from mcp_coder.workflows.review.config import REVIEW_IMPLEMENTATION, REVIEW_PLAN
from mcp_coder.workflows.review.severity import _apply_severity_floor
from mcp_coder.workflows.review.verdict import Verdict
from tests.section_pattern import SECTION_PATTERN
from tests.workflows.review.conftest import (
    _DISMISS,
    _TASKS,
    _resp,
    _reviewer,
    _run,
)

_REPORT_LOW = "foo.py:1 — low — a nitpick"
_ESCALATE = '```json\n{"decision": "escalate", "escalate_reason": "needs a human"}\n```'


def _output_lines(caplog: pytest.LogCaptureFixture) -> list[str]:
    """Return the messages logged at exactly OUTPUT, in order."""
    return [r.getMessage() for r in caplog.records if r.levelno == OUTPUT]


def _tasks_then_dismiss(env: SimpleNamespace) -> None:
    """Script round 1 ``tasks`` and round 2 ``dismiss``."""
    env.prompt_llm.side_effect = [
        _reviewer(),  # round 1 fresh reviewer
        _resp(_TASKS),  # round 1 supervisor -> tasks
        _reviewer(session_id="rev-1"),  # round 1 apply-tasks resume
        _reviewer(),  # round 2 fresh reviewer
        _resp(_DISMISS),  # round 2 supervisor -> dismiss
    ]


def test_plan_lane_dismiss_round_lines(
    env: SimpleNamespace, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """Plan lane, run 1: round-labelled lines and no after-steps lines."""
    env.prompt_llm.side_effect = [_reviewer(), _resp(_DISMISS)]
    caplog.set_level(OUTPUT)

    assert _run(tmp_path, config=REVIEW_PLAN) == 0

    lines = _output_lines(caplog)
    assert "Plan review round 1: reviewer starting" in lines
    assert "Plan review round 1: supervisor triage" in lines
    assert "Plan review round 1 verdict: 'dismiss'" in lines
    assert not any(line.endswith(": rebase") for line in lines)
    assert not any(line.endswith(": CI check") for line in lines)
    assert SECTION_PATTERN.search("Plan review round 1: reviewer starting")
    assert not SECTION_PATTERN.search("Plan review round 1 verdict: 'dismiss'")


def test_impl_lane_run_two_lines_carry_run_number(
    env: SimpleNamespace,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Run 2 labels every round line ``Code review 2 round <r>``."""
    monkeypatch.setattr(core, "next_run_number", MagicMock(return_value=2))
    _tasks_then_dismiss(env)
    caplog.set_level(OUTPUT)

    assert _run(tmp_path) == 0

    lines = _output_lines(caplog)
    for expected in (
        "Code review 2 round 1: reviewer starting",
        "Code review 2 round 1: supervisor triage",
        "Code review 2 round 1 verdict: 'tasks'",
        "Code review 2 round 1: applying fixes",
        "Code review 2 round 1: rebase",
        "Code review 2 round 1: CI check",
        "Code review 2 round 2: reviewer starting",
        "Code review 2 round 2 verdict: 'dismiss'",
        "Code review 2 round 2: rebase",
        "Code review 2 round 2: CI check",
    ):
        assert expected in lines
    assert SECTION_PATTERN.search("Code review 2 round 1: applying fixes")
    assert not SECTION_PATTERN.search("Code review 2 round 1 verdict: 'tasks'")
    # The fix commit carries the same label as the round lines.
    assert env.commit_changes.call_args.kwargs["label"] == "Code review 2 round 1"


def test_severity_floor_downgrade_line(caplog: pytest.LogCaptureFixture) -> None:
    """A floor downgrade logs a round-labelled OUTPUT line that opens no section."""
    caplog.set_level(OUTPUT)

    verdict = _apply_severity_floor(
        Verdict(decision="tasks", tasks=["nit"]),
        _REPORT_LOW,
        3,
        REVIEW_IMPLEMENTATION,
        None,
        "Code review round 3",
    )

    assert verdict.decision == "dismiss"
    expected = (
        "Code review round 3 severity floor: downgrading tasks -> dismiss (max=low)"
    )
    assert _output_lines(caplog) == [expected]
    assert not SECTION_PATTERN.search(expected)


def test_after_steps_ci_red_mid_loop_line(
    env: SimpleNamespace, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """A red mid-loop CI result is reported at OUTPUT."""
    env.check_and_fix_ci.return_value = False
    caplog.set_level(OUTPUT)

    reason, _outcome, _detail = after_steps._after_steps(
        REVIEW_IMPLEMENTATION,
        tmp_path,
        "claude",
        None,
        None,
        is_dismiss=False,
        round_label="Code review round 1",
    )

    assert reason == "ci"
    assert (
        "CI is red mid-loop; carrying it forward as a review finding"
        in _output_lines(caplog)
    )


def _end_lines(caplog: pytest.LogCaptureFixture) -> list[str]:
    """Return the OUTPUT end lines (``<lane>: dismissed|handed off …``)."""
    return [
        line
        for line in _output_lines(caplog)
        if re.match(r"(Code|Plan) review: (dismissed|handed off) ", line)
    ]


def test_dismiss_end_line(
    env: SimpleNamespace, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """A dismiss in round 2 logs the end line after the label update."""
    _tasks_then_dismiss(env)
    caplog.set_level(OUTPUT)

    assert _run(tmp_path) == 0

    ends = _end_lines(caplog)
    assert len(ends) == 1
    assert re.fullmatch(r"Code review: dismissed after 2 round\(s\) in \S+", ends[0])
    assert not SECTION_PATTERN.search(ends[0])


def test_escalate_end_line_keeps_handoff_banner(
    env: SimpleNamespace, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """An escalate logs the handed-off end line next to the WARNING banner."""
    env.prompt_llm.side_effect = [_reviewer(), _resp(_ESCALATE)]
    caplog.set_level(OUTPUT)

    assert _run(tmp_path, config=REVIEW_PLAN) == 0

    ends = _end_lines(caplog)
    assert len(ends) == 1
    assert re.fullmatch(
        r"Plan review: handed off after 1 round\(s\) \(needs a human\) in \S+",
        ends[0],
    )
    assert not SECTION_PATTERN.search(ends[0])
    warnings = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    assert "REVIEW HANDED OFF" in warnings


def test_no_end_line_when_final_label_fails(
    env: SimpleNamespace, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """A failed final label update leaves the run without an end line."""
    env.apply_final_label.return_value = 1
    env.prompt_llm.side_effect = [_reviewer(), _resp(_DISMISS)]
    caplog.set_level(OUTPUT)

    assert _run(tmp_path, update_issue_labels=True) == 1

    assert _end_lines(caplog) == []


def test_no_end_line_on_failed_round(
    env: SimpleNamespace, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """A round that aborts logs no end line."""
    env.prompt_llm.side_effect = RuntimeError("boom")
    caplog.set_level(OUTPUT)

    assert _run(tmp_path) == 1

    env.handle_workflow_failure.assert_called_once()
    assert _end_lines(caplog) == []


def test_review_output_line_set(
    env: SimpleNamespace,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The run's OUTPUT lines are exactly the round lines, without duplicates."""
    monkeypatch.setattr(core, "time", SimpleNamespace(time=lambda: 100.0))
    monkeypatch.setattr(steps, "time", SimpleNamespace(time=lambda: 100.0))
    env.check_and_fix_ci.side_effect = [False, True]
    _tasks_then_dismiss(env)
    caplog.set_level(OUTPUT)

    assert _run(tmp_path, update_issue_labels=False) == 0

    lines = _output_lines(caplog)
    assert lines == [
        "Code review round 1: reviewer starting",
        "Code review round 1: supervisor triage",
        "Code review round 1 verdict: 'tasks'",
        "Code review round 1: applying fixes",
        "Code review round 1: rebase",
        "Code review round 1: CI check",
        "CI is red mid-loop; carrying it forward as a review finding",
        "Code review round 2: reviewer starting",
        "Code review round 2: supervisor triage",
        "Code review round 2 verdict: 'dismiss'",
        "Code review round 2: rebase",
        "Code review round 2: CI check",
        "Code review: dismissed after 2 round(s) in 0s",
    ]
    starts = [line for line in lines if SECTION_PATTERN.search(line)]
    assert starts == [
        line
        for line in lines
        if line.startswith("Code review round ") and " verdict: " not in line
    ]
