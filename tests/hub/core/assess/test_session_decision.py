"""Tests for the Session tooltip ``Decision:`` line and the delete timing text."""

from __future__ import annotations

from dataclasses import replace

import pytest

from mcp_coder.hub.core.assess.interactive_session import (
    FIVE_MINUTE_RULE,
    decision_lines,
)
from mcp_coder.hub.core.assess.session_action import _removal_text
from mcp_coder.hub.core.assess.turn import TURN_CELL, TURN_DONE
from mcp_coder.hub.core.columns.session import SESSION_COLUMN
from mcp_coder.workflows.vscodeclaude.status import DIRTY_REASON_TEXT
from mcp_coder.workflows.vscodeclaude.types import SessionAssessment
from tests.hub.core.assess.next_action_rows import (
    ON,
    _assessment,
    _ctx,
    _facts,
    _part,
    _row,
    _sessions,
)


def _closed_merged() -> SessionAssessment:
    """A clean closed session of a closed ``status-99`` issue, inactive 60 s."""
    return _assessment(
        is_open=False, eligible=False, is_ineligible=True, inactive_seconds=60
    )


def test_closed_issue_reads_issue_closed_only() -> None:
    assert decision_lines(_closed_merged()) == (
        "Decision: delete — issue closed",
        FIVE_MINUTE_RULE,
    )


def test_ineligible_open_issue_reads_status_moved_on() -> None:
    a = _assessment(eligible=False, is_ineligible=True)
    assert decision_lines(a)[0] == "Decision: delete — status moved on"


def test_stale_open_issue_reads_status_moved_on() -> None:
    a = _assessment(eligible=False, stale=True)
    assert decision_lines(a)[0] == "Decision: delete — status moved on"


def test_unassigned() -> None:
    a = _assessment(eligible=False)
    a = replace(a, issue_state=replace(a.issue_state, is_unassigned=True))
    assert decision_lines(a)[0] == "Decision: delete — unassigned"


def test_label_hold() -> None:
    a = _assessment(eligible=False)
    a = replace(
        a,
        issue_state=replace(a.issue_state, is_blocked=True, blocked_label="wait"),
    )
    assert decision_lines(a)[0] == "Decision: delete — on hold (label: wait)"


def test_dirty_names_the_local_work() -> None:
    a = _assessment(git="Dirty", dirty_reason="unpushed")
    assert decision_lines(a) == (
        f"Decision: keep — local work ({DIRTY_REASON_TEXT['unpushed']})",
    )


def test_missing_folder() -> None:
    assert decision_lines(_assessment(git="Missing")) == (
        "Decision: remove record — folder no longer exists",
    )


def test_active_session() -> None:
    assert decision_lines(_assessment(active=True)) == (
        "Decision: keep — active (title)",
    )


def test_session_tooltip_places_the_decision_before_the_refusal() -> None:
    row = _row(_facts(sessions=_sessions(_part(_closed_merged()))), _ctx())
    assert SESSION_COLUMN.tooltip(row) == "\n".join(
        [
            "Folder: C:/w/repo_1",
            "Git: Clean",
            "VS Code: closed",
            "Decision: delete — issue closed",
            FIVE_MINUTE_RULE,
            "Not reopenable: issue closed",
        ]
    )


@pytest.mark.parametrize(
    ("seconds", "text"),
    [
        (None, "folder removed after 5 min closed"),
        (60, "folder removed within ~7 min"),
        (299, "folder removed within ~4 min"),
        (300, "folder removed on the next run"),
        (900, "folder removed on the next run"),
    ],
)
def test_removal_text(seconds: float | None, text: str) -> None:
    assert _removal_text(seconds) == text


def test_next_action_of_a_closed_clean_session_says_when() -> None:
    row = _row(_facts(sessions=_sessions(_part(_closed_merged()))), _ctx(settings=ON))
    assert row.next_action == "folder removed within ~7 min"
    assert row.cells.get(TURN_CELL) == TURN_DONE
