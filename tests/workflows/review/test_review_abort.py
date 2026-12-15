"""Tests for ``handoff.review_abort``, rendered through the workflow runtime.

``review_abort`` builds the :class:`WorkflowAbort` of a review failure; the
runtime turns it into the ``## ❌ <Lane> Failed`` comment and the banner.
``details``, when given, replaces the reason's default Error sentence.
"""

import logging
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from mcp_coder.llm.interface import LLMAuthError
from mcp_coder.workflow_steps.commit import BRANCH_MOVED_NEXT_STEP
from mcp_coder.workflow_utils import failure_handling
from mcp_coder.workflow_utils.failure_handling import WorkflowFailure
from mcp_coder.workflow_utils.runtime import RunContext, run_workflow
from mcp_coder.workflows.review import handoff
from mcp_coder.workflows.review.config import (
    REVIEW_IMPLEMENTATION,
    REVIEW_PLAN,
    ReviewConfig,
)
from mcp_coder.workflows.review.definition import review_definition
from mcp_coder.workflows.review.verdict import Verdict
from tests.logged_out_capture import AUTH_HINT, AUTH_MESSAGE


def _report(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    reason: str = "general",
    config: ReviewConfig = REVIEW_PLAN,
    **kwargs: object,
) -> tuple[str, WorkflowFailure]:
    """Raise ``review_abort(...)`` under ``run_workflow``; return comment + failure."""
    monkeypatch.delenv("BUILD_URL", raising=False)
    monkeypatch.setattr(
        "mcp_coder.workflow_utils.runtime.time",
        SimpleNamespace(time=lambda: 175.0),
    )
    net = MagicMock(name="handle_workflow_failure")
    monkeypatch.setattr(failure_handling, "handle_workflow_failure", net)
    run = RunContext(
        project_dir=tmp_path,
        issue_number=None,
        provider="claude",
        mcp_config=None,
        settings_file=None,
        update_issue_labels=False,
        post_issue_comments=False,
        start_time=100.0,
        definition=review_definition(config),
    )

    def script(_run: RunContext) -> None:
        raise handoff.review_abort(config, reason, **kwargs)  # type: ignore[arg-type]

    assert run_workflow(run, script) == 1
    net.assert_called_once()
    failure, comment = net.call_args.args[0], net.call_args.args[1]
    assert isinstance(failure, WorkflowFailure)
    assert isinstance(comment, str)
    return comment, failure


def test_abort_renders_structured_comment(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """An in-loop abort renders the Failed heading and bold-label fields."""
    body, _ = _report(
        monkeypatch,
        tmp_path,
        "ci",
        REVIEW_IMPLEMENTATION,
        round_number=3,
        verdict=Verdict(decision="tasks", tasks=["x"]),
    )

    assert body.splitlines() == [
        "## ❌ Implementation Review Failed",
        "**Category:** CI failed",
        "**Stage:** Implementation Review, round 3",
        "**Error:** CI is still red after the review",
        "**Branch:** feat @ abc1234",
        "**Verdict:** tasks",
        "**Elapsed:** 1m 15s",
    ]


def test_abort_details_replace_the_reason_sentence(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """``details`` given -> it is the Error; the reason sentence is not used."""
    body, _ = _report(
        monkeypatch, tmp_path, "tasks", round_number=2, details="open tasks remain"
    )

    lines = body.splitlines()
    assert lines[0] == "## ❌ Plan Review Failed"
    assert "**Error:** open tasks remain" in lines
    assert "**Category:** Open tasks" in lines


def test_abort_without_details_uses_the_reason_sentence(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """``details`` omitted (or ``None``) -> the reason's default sentence."""
    with_kw, _ = _report(monkeypatch, tmp_path, "timeout", details=None)
    without_kw, _ = _report(monkeypatch, tmp_path, "timeout")

    assert with_kw == without_kw
    assert "**Error:** An LLM call timed out" in with_kw.splitlines()


def test_abort_pre_loop_stage_is_the_lane_name(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """``round_number=None`` (pre-loop gates) -> Stage carries no round."""
    body, _ = _report(monkeypatch, tmp_path, details="bad formatter")

    lines = body.splitlines()
    assert "**Stage:** Plan Review" in lines
    assert not any(line.startswith("**Verdict:**") for line in lines)


def test_abort_unknown_reason_falls_back_to_general(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """An unknown reason key renders the ``general`` Category and sentence."""
    body, failure = _report(monkeypatch, tmp_path, "no-such-reason")

    lines = body.splitlines()
    assert "**Category:** General" in lines
    assert (
        "**Error:** The review stopped on an unrecoverable error; check the job log"
        in lines
    )
    assert failure.category == "plan_review_failed"


def test_abort_auth_reason_renders_auth_category(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """``auth`` -> Category ``Auth``; the Error carries the login hint once."""
    body, _ = _report(monkeypatch, tmp_path, "auth", exc=LLMAuthError(AUTH_MESSAGE))

    lines = body.splitlines()
    assert "**Category:** Auth" in lines
    error_line = next(line for line in lines if line.startswith("**Error:**"))
    assert error_line.count(AUTH_HINT) == 1


def test_abort_banner(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The banner names the lane and reason, with stage ``Review``."""
    _, failure = _report(monkeypatch, tmp_path)

    assert failure.stage == "Review"
    assert failure.message == "review-plan review failed: general"
    assert failure.category == "plan_review_failed"
    assert failure.next_step is None


def test_abort_branch_moved_next_step_only_in_comment(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """``branch_moved`` -> the comment has the recovery; the banner has none."""
    body, failure = _report(
        monkeypatch, tmp_path, "branch_moved", REVIEW_IMPLEMENTATION, round_number=1
    )

    assert (
        f"**Next step:** {BRANCH_MOVED_NEXT_STEP} Then set `status-17:code-review-bot`."
    ) in body.splitlines()
    assert failure.next_step is None
    assert failure.category == "code_review_ci"


def test_abort_with_exc_logs_traceback_once(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """``exc`` -> summary appended to the message; traceback logged once."""
    exc = RuntimeError("disk on fire")
    summary = failure_handling.exception_summary(exc)
    caplog.set_level(logging.ERROR, logger=handoff.logger.name)

    _, failure = _report(monkeypatch, tmp_path, exc=exc)

    assert failure.message == f"review-plan review failed: general: {summary}"
    traced = [
        r
        for r in caplog.records
        if r.name == handoff.logger.name and r.exc_info is not None
    ]
    assert len(traced) == 1
