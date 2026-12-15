"""Phase lines of the review workflows (review-implementation and review-plan).

``context``, ``open_tasks_gate``, ``review_round`` (per round), and inside a
round ``branch_status``, ``after_steps``, ``ci_proven_gate`` and
``round_log_flush``. The ``env`` fixture patches ``core.commit_changes`` and
``core.push_changes``, so the shared ``commit`` / ``push`` lines are not
asserted here.
"""

from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from mcp_coder.checks.branch_status import CIStatus
from mcp_coder.workflow_steps.commit import PushRejectedError
from mcp_coder.workflow_utils.task_tracker import TaskTrackerSectionNotFoundError
from mcp_coder.workflows.review import after_steps, gates
from mcp_coder.workflows.review.after_steps import _after_steps
from mcp_coder.workflows.review.config import REVIEW_IMPLEMENTATION, REVIEW_PLAN
from mcp_coder.workflows.review.gates import (
    check_ci_proven_gate,
    check_open_tasks_gate,
)
from tests.workflows.review.conftest import (
    _DISMISS,
    _TASKS,
    _resp,
    _reviewer,
    _run,
    _status,
)

PhaseLines = Callable[[], list[dict[str, str]]]


def _of(lines: list[dict[str, str]], phase: str) -> list[dict[str, str]]:
    """Return the lines of one phase, in log order."""
    return [line for line in lines if line["phase"] == phase]


def _index(lines: list[dict[str, str]], phase: str, event: str) -> int:
    """Return the position of the first ``phase`` line with ``event``."""
    return next(
        i
        for i, line in enumerate(lines)
        if line["phase"] == phase and line["event"] == event
    )


def _assert_pairs(
    lines: list[dict[str, str]], phase: str, count: int = 1
) -> list[dict[str, str]]:
    """Assert ``count`` start/end pairs of ``phase``, in alternating order."""
    own = _of(lines, phase)
    assert [line["event"] for line in own] == ["start", "end"] * count
    return own


def test_impl_dismiss_logs_round_and_nested_phases(
    env: SimpleNamespace, tmp_path: Path, phase_lines: PhaseLines
) -> None:
    """A round-1 dismiss logs the pre-loop phases and the round's nested ones."""
    env.prompt_llm.side_effect = [_reviewer(), _resp(_DISMISS)]

    assert _run(tmp_path) == 0

    lines = phase_lines()
    _assert_pairs(lines, "context")
    _assert_pairs(lines, "open_tasks_gate")
    rounds = _assert_pairs(lines, "review_round")
    assert [line["step"] for line in rounds] == ["1", "1"]
    assert rounds[1]["status"] == "ok"

    round_start = _index(lines, "review_round", "start")
    round_end = _index(lines, "review_round", "end")
    assert _index(lines, "context", "end") < round_start
    assert _index(lines, "open_tasks_gate", "end") < round_start
    for phase in ("branch_status", "after_steps", "ci_proven_gate"):
        _assert_pairs(lines, phase)
        assert round_start < _index(lines, phase, "start")
        assert _index(lines, phase, "end") < round_end
        assert "step" not in _of(lines, phase)[0]
    flushes = [i for i, line in enumerate(lines) if line["phase"] == "round_log_flush"]
    assert flushes
    assert all(round_start < i < round_end for i in flushes)


def test_impl_tasks_then_dismiss_logs_two_rounds(
    env: SimpleNamespace, tmp_path: Path, phase_lines: PhaseLines
) -> None:
    """A ``tasks`` round followed by a dismiss logs rounds with step 1 and 2."""
    env.prompt_llm.side_effect = [
        _reviewer(),  # round 1 fresh reviewer
        _resp(_TASKS),  # round 1 supervisor -> tasks
        _reviewer(session_id="rev-1"),  # round 1 apply-tasks resume
        _reviewer(),  # round 2 fresh reviewer
        _resp(_DISMISS),  # round 2 supervisor -> dismiss
    ]

    assert _run(tmp_path) == 0

    rounds = _assert_pairs(phase_lines(), "review_round", count=2)
    assert [line["step"] for line in rounds] == ["1", "1", "2", "2"]
    assert [line["status"] for line in rounds if line["event"] == "end"] == [
        "ok",
        "ok",
    ]


@pytest.mark.parametrize("failure", ["ci_proven_gate", "reviewer_raises"])
def test_failing_round_logs_error(
    env: SimpleNamespace,
    tmp_path: Path,
    phase_lines: PhaseLines,
    failure: str,
) -> None:
    """A round that ends in ``_fail`` logs its ``review_round`` end as ``error``."""
    if failure == "ci_proven_gate":
        env.gate_collect_branch_status.return_value = _status(ci_status=CIStatus.FAILED)
        env.prompt_llm.side_effect = [_reviewer(), _resp(_DISMISS)]
    else:
        env.prompt_llm.side_effect = RuntimeError("reviewer crashed")

    assert _run(tmp_path) == 1

    rounds = _assert_pairs(phase_lines(), "review_round")
    assert rounds[1]["status"] == "error"
    assert rounds[1]["step"] == "1"


def test_plan_dismiss_logs_no_implementation_phases(
    env: SimpleNamespace, tmp_path: Path, phase_lines: PhaseLines
) -> None:
    """review-plan logs ``context`` and ``review_round`` only, not the impl gates."""
    env.prompt_llm.side_effect = [_reviewer(), _resp(_DISMISS)]

    assert _run(tmp_path, config=REVIEW_PLAN) == 0

    lines = phase_lines()
    _assert_pairs(lines, "context")
    rounds = _assert_pairs(lines, "review_round")
    assert rounds[1]["status"] == "ok"
    for phase in ("open_tasks_gate", "after_steps", "branch_status", "ci_proven_gate"):
        assert not _of(lines, phase)


@pytest.mark.parametrize(
    ("tasks", "status"),
    [
        ([], "ok"),
        (["Task A"], "error"),
        (TaskTrackerSectionNotFoundError("no ## Tasks"), "error"),
    ],
)
def test_open_tasks_gate_status(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    phase_lines: PhaseLines,
    tasks: list[str] | Exception,
    status: str,
) -> None:
    """A blocking ``open_tasks_gate`` ends ``error``; a passing one ``ok``."""
    get_tasks = (
        MagicMock(side_effect=tasks)
        if isinstance(tasks, Exception)
        else MagicMock(return_value=tasks)
    )
    monkeypatch.setattr(gates, "get_incomplete_tasks", get_tasks)

    reason, _ = check_open_tasks_gate(REVIEW_IMPLEMENTATION, tmp_path)

    assert (reason == "tasks") == (status == "error")
    own = _assert_pairs(phase_lines(), "open_tasks_gate")
    assert own[1]["status"] == status


@pytest.mark.parametrize(
    ("ci_status", "reason", "status"),
    [
        (CIStatus.PASSED, None, "ok"),
        (CIStatus.FAILED, "ci", "error"),
        (CIStatus.PENDING, "ci_unknown", "error"),
    ],
)
def test_ci_proven_gate_status(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    phase_lines: PhaseLines,
    ci_status: CIStatus,
    reason: str | None,
    status: str,
) -> None:
    """A blocking ``ci_proven_gate`` ends ``error``; a passing one ``ok``."""
    monkeypatch.setattr(
        gates,
        "collect_branch_status",
        MagicMock(return_value=_status(ci_status=ci_status)),
    )

    assert check_ci_proven_gate(tmp_path)[0] == reason
    own = _assert_pairs(phase_lines(), "ci_proven_gate")
    assert own[1]["status"] == status


@pytest.mark.parametrize(
    ("rebase_ok", "ci", "is_dismiss", "reason", "status"),
    [
        (True, True, True, None, "ok"),
        (True, False, False, "ci", "ok"),
        (True, False, True, "ci", "error"),
        (False, True, True, "rebase", "error"),
        (True, PushRejectedError("moved"), False, "branch_moved", "error"),
        (True, RuntimeError("boom"), False, "general", "error"),
    ],
)
def test_after_steps_status(  # pylint: disable=too-many-arguments
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    phase_lines: PhaseLines,
    rebase_ok: bool,
    ci: bool | Exception,
    is_dismiss: bool,
    reason: str | None,
    status: str,
) -> None:
    """A blocking ``after_steps`` ends ``error``; a mid-loop red CI finding ``ok``."""
    monkeypatch.setattr(
        after_steps,
        "rebase_with_llm_fallback",
        MagicMock(return_value=SimpleNamespace(ok=rebase_ok, reason="conflict")),
    )
    monkeypatch.setattr(
        after_steps, "get_current_branch_name", MagicMock(return_value="feature")
    )
    monkeypatch.setattr(
        after_steps, "get_latest_commit_sha", MagicMock(return_value="abc")
    )
    monkeypatch.setattr(
        after_steps,
        "check_and_fix_ci",
        (
            MagicMock(side_effect=ci)
            if isinstance(ci, Exception)
            else MagicMock(return_value=ci)
        ),
    )

    result = _after_steps(
        REVIEW_IMPLEMENTATION,
        tmp_path,
        "claude",
        None,
        None,
        is_dismiss=is_dismiss,
        round_label="Code review round 1",
    )

    assert result[0] == reason
    own = _assert_pairs(phase_lines(), "after_steps")
    assert own[1]["status"] == status


def test_plan_config_gates_log_nothing(tmp_path: Path, phase_lines: PhaseLines) -> None:
    """The flag-gated helpers return before their phase opens on the plan lane."""
    assert check_open_tasks_gate(REVIEW_PLAN, tmp_path) == (None, None)
    assert _after_steps(
        REVIEW_PLAN,
        tmp_path,
        "claude",
        None,
        None,
        is_dismiss=True,
        round_label="Plan Review round 1",
    ) == (None, None, None)

    assert not phase_lines()
