"""Tests for the steps of the fix_conflict workflow."""

import logging
from collections.abc import Callable
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflow_steps.rebase import (
    BRANCH_MOVED_NEXT_STEP,
    BRANCH_MOVED_REASON,
    LlmRebaseStats,
    RebaseOutcome,
)
from mcp_coder.workflow_utils.runtime import RunContext
from mcp_coder.workflows.fix_conflict.definition import FIX_CONFLICT
from mcp_coder.workflows.fix_conflict.steps import (
    log_end_line,
    log_second_round,
    merge_verdict,
    verdict_abort,
    verdict_for,
)

STEPS = "mcp_coder.workflows.fix_conflict.steps"
PROJECT_DIR = Path("/fake/project")
BRANCH = "123-fix-something"
_OK = RebaseOutcome("ok", "main", "abc1234")
_FAILED = RebaseOutcome("push_failed", "main", "abc1234")
_COULD_NOT_RUN = RebaseOutcome(
    "conflict",
    "main",
    "abc1234",
    ("a.py",),
    llm_detail="Verification checks failed to run: timeout; pre-rebase state restored",
    check_problem="could_not_run",
)
_STILL_FAILING = RebaseOutcome(
    "rebase_failed",
    "main",
    "abc1234",
    llm_detail="2 unfixed regression(s); pre-rebase state restored",
    check_problem="still_failing",
)

PhaseLines = Callable[[], list[dict[str, str]]]


def _run(*, auto_merge: bool = False, start_time: float = 1000.0) -> RunContext:
    return RunContext(
        project_dir=PROJECT_DIR,
        issue_number=None,
        provider="claude",
        mcp_config=None,
        settings_file=None,
        update_issue_labels=True,
        post_issue_comments=True,
        start_time=start_time,
        definition=FIX_CONFLICT,
        auto_merge=auto_merge,
    )


@pytest.mark.parametrize(
    ("state", "outcome", "expected"),
    [
        ("dirty", _OK, "still conflicting"),
        ("dirty", _FAILED, "still conflicting"),
        ("dirty", _COULD_NOT_RUN, "checks could not run, branch reset"),
        ("dirty", _STILL_FAILING, "checks still fail, branch reset"),
        (None, _OK, "no open PR found for branch"),
        ("unknown", _FAILED, "mergeable state unknown, rebase did not complete"),
        ("unknown", _OK, None),
        ("clean", _OK, None),
        ("clean", _FAILED, None),
        ("blocked", _OK, None),
    ],
)
def test_verdict_for(
    state: str | None, outcome: RebaseOutcome, expected: str | None
) -> None:
    assert verdict_for(state, outcome) == expected


@pytest.mark.parametrize(
    ("state", "retry", "verdict", "status"),
    [
        ("dirty", False, "still conflicting", "error"),
        ("dirty", True, "still conflicting", "ok"),
        ("clean", False, None, "ok"),
    ],
)
def test_merge_verdict_phase(
    phase_lines: PhaseLines,
    state: str,
    retry: bool,
    verdict: str | None,
    status: str,
) -> None:
    with patch(f"{STEPS}.poll_mergeable_state", return_value=state) as poll:
        assert merge_verdict(_run(), BRANCH, _OK, retry=retry) == (state, verdict)

    poll.assert_called_once_with(PROJECT_DIR, BRANCH)
    selected = [line for line in phase_lines() if line["phase"] == "merge_verdict"]
    assert [line["event"] for line in selected] == ["start", "end"]
    assert selected[1]["status"] == status


def test_log_second_round(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(OUTPUT)

    log_second_round(_run())

    assert [(r.levelno, r.getMessage()) for r in caplog.records] == [
        (
            OUTPUT,
            "PR still conflicting after the push; the base branch moved during "
            "the run - starting a second rebase round",
        )
    ]


def test_verdict_abort_ok_outcome() -> None:
    abort = verdict_abort("no open PR found for branch", _OK, BRANCH)

    assert abort.reason == "general"
    assert abort.stage == "Merge-conflict verdict"
    assert abort.message == "no open PR found for branch"
    assert abort.next_step is None
    assert dict(abort.fields) == {
        "Verdict": "no open PR found for branch",
        "Reason": None,
        "Base": "main",
        "Uncommitted files": None,
        "LLM rebase": None,
        "Next step": None,
    }


def test_verdict_abort_conflict_outcome() -> None:
    outcome = RebaseOutcome(
        "conflict", "main", "abc1234", ("a.py", "b.py"), llm_detail="markers remain"
    )

    abort = verdict_abort("still conflicting", outcome, BRANCH)

    assert abort.message == (
        "still conflicting - rebase stopped on conflicts - markers remain"
    )
    assert dict(abort.fields) == {
        "Verdict": "still conflicting",
        "Reason": "rebase stopped on conflicts",
        "Base": "main",
        "Likely conflicting files": "a.py, b.py",
        "LLM rebase": "markers remain",
        "Next step": None,
    }


def test_verdict_abort_could_not_run_outcome() -> None:
    verdict = "checks could not run, branch reset"
    reason = "checks could not run after the LLM rebase"

    abort = verdict_abort(verdict, _COULD_NOT_RUN, BRANCH)

    assert abort.message == f"{verdict} - {reason} - {_COULD_NOT_RUN.llm_detail}"
    assert dict(abort.fields) == {
        "Verdict": verdict,
        "Reason": reason,
        "Base": "main",
        "Likely conflicting files": "a.py",
        "LLM rebase": _COULD_NOT_RUN.llm_detail,
        "Next step": None,
    }
    assert "rebase stopped on conflicts" not in abort.message


def test_verdict_abort_still_failing_outcome() -> None:
    verdict = "checks still fail, branch reset"
    reason = "checks still fail after the LLM's fixes"

    abort = verdict_abort(verdict, _STILL_FAILING, BRANCH)

    assert abort.message == f"{verdict} - {reason} - {_STILL_FAILING.llm_detail}"
    assert dict(abort.fields) == {
        "Verdict": verdict,
        "Reason": reason,
        "Base": "main",
        "Uncommitted files": None,
        "LLM rebase": _STILL_FAILING.llm_detail,
        "Next step": None,
    }
    assert "rebase stopped on conflicts" not in abort.message


def test_verdict_abort_check_problem_without_llm_detail() -> None:
    outcome = RebaseOutcome(
        "rebase_failed", "main", "abc1234", check_problem="still_failing"
    )

    abort = verdict_abort("checks still fail, branch reset", outcome, BRANCH)

    assert abort.message == (
        "checks still fail, branch reset - checks still fail after the LLM's fixes"
    )


def test_verdict_abort_branch_moved_outcome() -> None:
    outcome = RebaseOutcome("branch_moved", "main", "abc1234")

    abort = verdict_abort("still conflicting", outcome, BRANCH)

    assert abort.message == (
        f"still conflicting - origin/{BRANCH} has commits this checkout does not have"
    )
    fields = dict(abort.fields)
    assert fields["Reason"] == BRANCH_MOVED_REASON
    assert fields["Next step"] == BRANCH_MOVED_NEXT_STEP
    assert fields["Uncommitted files"] is None


def _end_line_records(
    caplog: pytest.LogCaptureFixture, outcome: RebaseOutcome, *, auto_merge: bool
) -> list[tuple[int, str]]:
    caplog.set_level(OUTPUT)
    clock = MagicMock()
    clock.time.return_value = 1065.0
    with patch(f"{STEPS}.time", clock):
        log_end_line(_run(auto_merge=auto_merge), outcome, BRANCH)
    return [
        (r.levelno, r.getMessage())
        for r in caplog.records
        if r.getMessage().startswith("Fix conflict:")
    ]


@pytest.mark.parametrize(
    ("auto_merge", "extra"), [(False, ""), (True, ", auto-merge next")]
)
def test_end_line_git_only(
    caplog: pytest.LogCaptureFixture, auto_merge: bool, extra: str
) -> None:
    assert _end_line_records(caplog, _OK, auto_merge=auto_merge) == [
        (OUTPUT, f"Fix conflict: ok - git-only rebase{extra} (1m 5s)")
    ]


@pytest.mark.parametrize(
    ("auto_merge", "extra"), [(False, ""), (True, ", auto-merge next")]
)
def test_end_line_llm(
    caplog: pytest.LogCaptureFixture, auto_merge: bool, extra: str
) -> None:
    outcome = RebaseOutcome(
        "ok", "main", "abc1234", llm_stats=LlmRebaseStats(2, 1, 30.0)
    )
    assert _end_line_records(caplog, outcome, auto_merge=auto_merge) == [
        (
            OUTPUT,
            "Fix conflict: ok - LLM rebase, 2 file(s) resolved, "
            f"1 regression(s) fixed{extra} (1m 5s, checks 30s)",
        )
    ]


@pytest.mark.parametrize(
    ("auto_merge", "extra"), [(False, ""), (True, ", auto-merge next")]
)
def test_end_line_not_ok(
    caplog: pytest.LogCaptureFixture, auto_merge: bool, extra: str
) -> None:
    assert _end_line_records(caplog, _FAILED, auto_merge=auto_merge) == [
        (
            logging.WARNING,
            "Fix conflict: ok - branch not pushed (push failed), "
            f"but GitHub reports no conflict{extra} (1m 5s)",
        )
    ]
