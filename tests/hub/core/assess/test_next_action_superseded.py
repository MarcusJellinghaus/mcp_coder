"""Tests for hub.core.assess.next_action: out-of-date active sessions."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace

import pytest

from mcp_coder.hub.core.assess.kept_merged import KEPT_RANK
from mcp_coder.hub.core.assess.session_action import SUPERSEDED_OFF_WHY
from mcp_coder.hub.core.assess.turn import TURN_CELL, TURN_ME
from mcp_coder.hub.core.columns.basic import STATUS_COLUMN
from mcp_coder.hub.core.memory import RowMemory
from mcp_coder.hub.core.model import AssessContext, Attention, RowFacts
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.sources.sessions import SESSIONS
from mcp_coder.workflows.vscodeclaude.types import SessionAction, SessionAssessment
from tests.hub.builders import make_issue, make_row_facts
from tests.hub.core.assess.next_action_rows import (
    KEY,
    OFF,
    ON,
    S04,
    S99,
    _assessment,
    _ctx,
    _facts,
    _part,
    _row,
    _sessions,
)

CLOSED_ACTIVE = _assessment(active=True, is_open=False, eligible=False)
"""An active session of a closed issue: open in VS Code, clean folder."""


def _closed_facts(
    labels: Sequence[str] = (S99,),
    assessment: SessionAssessment = CLOSED_ACTIVE,
) -> RowFacts:
    """Return a closed issue's facts with one live session."""
    issue = make_issue(1, labels=labels, state="closed", assignees=("me",))
    return make_row_facts(issue, parts={SESSIONS.name: _sessions(_part(assessment))})


def _settings_ctx(settings: Settings = ON) -> AssessContext:
    return _ctx(settings=settings)


def test_merged_label_clean_on() -> None:
    row = _row(_closed_facts(), _settings_ctx())
    assert row.next_action == "merged — close VS Code; folder is then removed"
    assert row.cells.get(TURN_CELL) == TURN_ME
    assert row.attention is Attention.NONE
    assert row.attention_reasons == ()
    assert row.priority[:2] == KEPT_RANK
    assert SUPERSEDED_OFF_WHY not in row.why


def test_remembered_pr_is_merged() -> None:
    ctx = replace(_settings_ctx(), memory={KEY: RowMemory(last_pr_number=5)})
    row = _row(_closed_facts((S04,)), ctx)
    assert row.next_action == "merged — close VS Code; folder is then removed"


def test_closed_without_merge_sign() -> None:
    row = _row(_closed_facts((S04,)), _settings_ctx())
    assert row.next_action == "closed — close VS Code; folder is then removed"
    assert row.priority[:2] == KEPT_RANK


def test_dirty_folder_is_kept() -> None:
    dirty = _assessment(active=True, git="Dirty", is_open=False, eligible=False)
    row = _row(_closed_facts(assessment=dirty), _settings_ctx())
    assert row.next_action == "merged — close VS Code; folder kept (local work)"
    assert row.cells.get(TURN_CELL) == TURN_ME


def test_launch_interactive_off() -> None:
    row = _row(_closed_facts(), _settings_ctx(OFF))
    assert row.next_action == "merged — close VS Code"
    assert SUPERSEDED_OFF_WHY in row.why
    assert row.cells.get(TURN_CELL) == TURN_ME


@pytest.mark.parametrize(
    "assessment",
    [
        _assessment(active=True, stale=True),
        _assessment(active=True, is_ineligible=True),
    ],
    ids=["stale", "ineligible"],
)
def test_status_moved_on(assessment: SessionAssessment) -> None:
    row = _row(_facts(sessions=_sessions(_part(assessment))), _settings_ctx())
    assert row.next_action == "status moved on — close VS Code; folder is then removed"
    assert row.cells.get(TURN_CELL) == TURN_ME
    assert row.priority[:2] != KEPT_RANK


def test_open_eligible_continues() -> None:
    active = _assessment(active=True, action=SessionAction.KEEP_ACTIVE)
    row = _row(_facts(sessions=_sessions(_part(active))), _settings_ctx())
    assert row.next_action == "continue in VS Code"
    assert row.cells.get(TURN_CELL) == TURN_ME


def test_unknown_issue_facts_continue() -> None:
    unknown = _assessment(active=True, is_open=False, eligible=False, unknown=True)
    row = _row(_closed_facts(assessment=unknown), _settings_ctx())
    assert row.next_action == "continue in VS Code"
    assert row.priority[:2] != KEPT_RANK


def test_zombie_keeps_its_text() -> None:
    zombie = _assessment(
        active=True,
        git="Missing",
        action=SessionAction.INVESTIGATE_ZOMBIE,
        is_open=False,
        eligible=False,
    )
    row = _row(_closed_facts(assessment=zombie), _settings_ctx())
    assert row.next_action == "close the stray VS Code window"
    assert row.attention is Attention.RED


def test_two_sessions_keep_their_text() -> None:
    issue = make_issue(1, labels=(S99,), state="closed", assignees=("me",))
    sessions = _sessions(
        _part(CLOSED_ACTIVE), _part(CLOSED_ACTIVE, folder="C:/w/repo_1b")
    )
    facts = make_row_facts(issue, parts={SESSIONS.name: sessions})
    row = _row(facts, _settings_ctx())
    assert row.next_action == "close the extra sessions"
    assert row.priority[:2] != KEPT_RANK


def test_status_cell_keeps_the_label() -> None:
    row = _row(_closed_facts(), _settings_ctx())
    assert STATUS_COLUMN.text(row) == S99.removeprefix("status-")
