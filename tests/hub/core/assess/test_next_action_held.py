"""Tests for the hub texts of sessions whose windows can't be checked.

A held session is never deleted or restarted automatically, so no text may
announce either.
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from mcp_coder.hub.core.assess.interactive_session import (
    FIVE_MINUTE_RULE,
    decision_lines,
)
from mcp_coder.hub.core.assess.session_action import (
    CANT_CHECK_SUPERSEDED_WHY,
    CANT_CHECK_WHY,
    SUPERSEDED_OFF_WHY,
)
from mcp_coder.hub.core.assess.turn import TURN_CELL, TURN_ME
from mcp_coder.hub.core.model import Attention, RowFacts, RowView
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.sources.sessions import SESSIONS
from mcp_coder.workflows.vscodeclaude.types import SessionAssessment
from tests.hub.builders import make_issue, make_row_facts
from tests.hub.core.assess.next_action_rows import (
    OFF,
    ON,
    S99F,
    _assessment,
    _ctx,
    _facts,
    _part,
    _row,
    _sessions,
)


def _held(assessment: SessionAssessment) -> SessionAssessment:
    """Return the assessment with automatic DELETE / RESTART held."""
    return replace(
        assessment,
        signals=replace(assessment.signals, windows_uncheckable=True),
    )


CLOSED_ISSUE = _held(_assessment(is_open=False, eligible=False, is_ineligible=True))
STALE_CLEAN = _held(_assessment(eligible=False, stale=True))
ELIGIBLE_CLOSED = _held(_assessment())
SUPERSEDED_ACTIVE = _held(_assessment(active=True, is_open=False, eligible=False))


def _session_row(
    assessment: SessionAssessment, settings: Settings, *, is_open: bool = True
) -> RowView:
    sessions = _sessions(_part(assessment))
    facts: RowFacts
    if is_open:
        facts = _facts(sessions=sessions)
    else:
        issue = make_issue(1, state="closed", assignees=("me",))
        facts = make_row_facts(issue, parts={SESSIONS.name: sessions})
    return _row(facts, _ctx(settings=settings))


def _assert_held_row(row: RowView) -> None:
    assert row.cells.get(TURN_CELL) == TURN_ME
    assert row.attention is not Attention.YELLOW


@pytest.mark.parametrize("settings", [ON, OFF], ids=["on", "off"])
@pytest.mark.parametrize(
    ("assessment", "is_open", "text"),
    [
        (CLOSED_ISSUE, False, "remove folder (right-click)"),
        (STALE_CLEAN, True, "double-click Session to reopen"),
        (ELIGIBLE_CLOSED, True, "double-click Session to reopen"),
    ],
    ids=["closed_issue", "stale_clean", "eligible_closed"],
)
def test_held_closed_session(
    assessment: SessionAssessment, is_open: bool, text: str, settings: Settings
) -> None:
    row = _session_row(assessment, settings, is_open=is_open)
    assert row.next_action == text
    assert (CANT_CHECK_WHY in row.why) is (settings is ON)
    _assert_held_row(row)


@pytest.mark.parametrize("settings", [ON, OFF], ids=["on", "off"])
def test_held_superseded_active_session(settings: Settings) -> None:
    row = _session_row(SUPERSEDED_ACTIVE, settings, is_open=False)
    assert row.next_action == "closed — close VS Code"
    assert (CANT_CHECK_SUPERSEDED_WHY in row.why) is (settings is ON)
    assert (SUPERSEDED_OFF_WHY in row.why) is (settings is OFF)
    _assert_held_row(row)


def test_held_new_problem_does_not_ask_to_close() -> None:
    assessment = _held(_assessment(active=True, stale=True, eligible=False))
    facts = _facts((S99F,), sessions=_sessions(_part(assessment)))
    row = _row(facts, _ctx(settings=ON))
    assert row.next_action == "new problem — type /check_branch_status 1 in the session"
    assert row.cells.get(TURN_CELL) == TURN_ME


@pytest.mark.parametrize(
    "assessment",
    [CLOSED_ISSUE, STALE_CLEAN, ELIGIBLE_CLOSED],
    ids=["closed_issue", "stale_clean", "eligible_closed"],
)
def test_held_decision_line(assessment: SessionAssessment) -> None:
    lines = decision_lines(assessment)
    assert lines == ("Decision: keep — can't check for an open window",)
    assert FIVE_MINUTE_RULE not in lines
