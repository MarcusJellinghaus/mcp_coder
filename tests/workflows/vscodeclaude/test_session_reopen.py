"""Tests for the reopen eligibility helper of closed sessions."""

from dataclasses import replace
from typing import Any

import pytest

from mcp_coder.workflows.vscodeclaude.session_reopen import reopen_refusal
from mcp_coder.workflows.vscodeclaude.types import (
    Decision,
    IssueState,
    SessionAction,
    SessionAssessment,
)
from tests.workflows.vscodeclaude.conftest import make_assessment

_ELIGIBLE = IssueState(
    is_open=True,
    is_stale=False,
    is_blocked=False,
    is_unassigned=False,
    is_eligible=True,
)


def _closed_session(
    *, git_status: str = "Clean", **issue_state: Any
) -> SessionAssessment:
    """An inactive session assessment with the given git status and issue state."""
    assessment = make_assessment("C:/work/issue-42", active=False)
    return replace(
        assessment,
        git_status=git_status,
        issue_state=replace(_ELIGIBLE, **issue_state),
    )


@pytest.mark.parametrize(
    ("assessment", "issue_number", "expected"),
    [
        (
            make_assessment("C:/work/issue-42", active=True),
            42,
            "session is already open",
        ),
        (_closed_session(), 0, "issue unknown"),
        (_closed_session(git_status="Missing"), 42, "folder missing"),
        (_closed_session(unknown=True), 42, "issue facts unknown"),
        (_closed_session(is_open=False, is_eligible=False), 42, "issue closed"),
        (
            _closed_session(
                is_ineligible=True,
                is_eligible=False,
                stale_target="status-05:bot-pickup",
            ),
            42,
            "status status-05:bot-pickup needs no session",
        ),
        (
            _closed_session(is_ineligible=True, is_eligible=False),
            42,
            "status needs no session",
        ),
        (
            _closed_session(is_unassigned=True, is_eligible=False),
            42,
            "unassigned — session will be removed",
        ),
        (
            _closed_session(is_blocked=True, is_eligible=False, blocked_label="wait"),
            42,
            "on hold: label wait",
        ),
        (
            _closed_session(dependency_blocked=True),
            42,
            "on hold: blocked by an open issue",
        ),
        (
            _closed_session(
                is_stale=True, is_eligible=False, stale_target="status-05:bot-pickup"
            ),
            42,
            None,
        ),
        (_closed_session(git_status="Dirty"), 42, None),
        (
            _closed_session(git_status="Dirty", is_open=False, is_eligible=False),
            42,
            "issue closed",
        ),
        (_closed_session(), 42, None),
    ],
    ids=[
        "active",
        "issue_zero",
        "folder_missing",
        "facts_unknown",
        "closed",
        "ineligible_with_status",
        "ineligible_without_status",
        "unassigned",
        "label_hold",
        "native_blocker",
        "stale_eligible_is_reopenable",
        "dirty_eligible_is_reopenable",
        "dirty_closed_is_refused",
        "eligible_clean_is_reopenable",
    ],
)
def test_reopen_refusal(
    assessment: SessionAssessment, issue_number: int, expected: str | None
) -> None:
    """Each refusal cause yields its reason; reopenable sessions yield None."""
    assert reopen_refusal(assessment, issue_number) == expected


@pytest.mark.parametrize(
    "issue_state",
    [{}, {"is_open": False, "is_eligible": False}],
    ids=["eligible", "closed"],
)
def test_reopen_refusal_ignores_decision(issue_state: dict[str, Any]) -> None:
    """A confirming SKIP decision does not change the result."""
    assessment = _closed_session(**issue_state)
    confirming = replace(
        assessment,
        decision=Decision(
            action=SessionAction.SKIP,
            reason="just went inactive, confirming next run",
            destructive=False,
        ),
    )
    assert reopen_refusal(confirming, 42) == reopen_refusal(assessment, 42)
