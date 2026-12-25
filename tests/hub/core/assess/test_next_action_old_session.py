"""Tests for hub.core.assess.next_action: old sessions meeting a failure status."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest

from mcp_coder.hub.core.assess.next_action import (
    NEW_PROBLEM_CLOSE,
    NEW_PROBLEM_TYPE,
    SUPERSEDED_OFF_WHY,
    TURN_CELL,
    TURN_ME,
)
from mcp_coder.hub.core.model import Attention, Fact, PartKey, RowView
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.sources.issue_cache import LAUNCH_PREVIEW, LaunchPreview
from mcp_coder.workflows.vscodeclaude.types import SessionAssessment
from tests.hub.builders import NOW
from tests.hub.core.assess.next_action_rows import (
    KEY,
    OFF,
    ON,
    S04,
    S99F,
    SUMMARY_OK,
    _assessment,
    _ctx,
    _facts,
    _part,
    _row,
    _sessions,
)

STALE = _assessment(active=True, stale=True)
"""An open session of a stale issue: clean folder, no blocker."""

CLOSE_TEXT = NEW_PROBLEM_CLOSE.format(n=1)
TYPE_TEXT = NEW_PROBLEM_TYPE.format(n=1)


def _old_row(
    assessment: SessionAssessment = STALE,
    *,
    labels: tuple[str, ...] = (S99F,),
    settings: Settings = ON,
    global_facts: dict[PartKey[Any], Fact[Any]] | None = None,
    assignees: tuple[str, ...] = ("me",),
) -> RowView:
    facts = _facts(labels, assignees=assignees, sessions=_sessions(_part(assessment)))
    return _row(facts, _ctx(settings=settings, global_facts=global_facts))


def _status_only_attention() -> tuple[Attention, tuple[str, ...]]:
    """Return the attention of the same failure row without any session."""
    row = _row(_facts((S99F,)), _ctx(settings=ON))
    return row.attention, row.attention_reasons


def test_texts_name_the_command() -> None:
    assert CLOSE_TEXT == (
        "new problem — close VS Code for a new session, "
        "or type /check_branch_status 1 in this one"
    )
    assert TYPE_TEXT == "new problem — type /check_branch_status 1 in the session"


def test_stale_clean_on_reads_close_text() -> None:
    row = _old_row()
    assert row.next_action == CLOSE_TEXT
    assert row.cells.get(TURN_CELL) == TURN_ME
    assert CLOSE_TEXT in row.why
    assert SUPERSEDED_OFF_WHY not in row.why
    assert (row.attention, row.attention_reasons) == _status_only_attention()


def test_empty_folder_reads_close_text() -> None:
    base = _assessment(active=True, stale=True, git="No Git")
    empty = replace(base, signals=replace(base.signals, directory_empty=True))
    assert _old_row(empty).next_action == CLOSE_TEXT


@pytest.mark.parametrize(
    "assessment",
    [
        _assessment(active=True, stale=True, git="Dirty"),
        _assessment(active=True, stale=True, git="Error"),
        _assessment(active=True, stale=True, dependency_blocked=True),
        _assessment(active=True, is_ineligible=True),
    ],
    ids=["dirty", "git-error", "native-blocker", "ineligible"],
)
def test_failing_condition_reads_type_text(assessment: SessionAssessment) -> None:
    row = _old_row(assessment)
    assert row.next_action == TYPE_TEXT
    assert row.cells.get(TURN_CELL) == TURN_ME
    assert TYPE_TEXT in row.why


def test_launch_interactive_off_reads_type_text() -> None:
    row = _old_row(settings=OFF)
    assert row.next_action == TYPE_TEXT
    assert SUPERSEDED_OFF_WHY not in row.why


def test_missing_branch_reads_type_text() -> None:
    preview = LaunchPreview(needs_branch=frozenset({KEY}))
    facts = {**SUMMARY_OK, LAUNCH_PREVIEW: Fact(preview, NOW)}
    assert _old_row(global_facts=facts).next_action == TYPE_TEXT


def test_other_issue_missing_branch_keeps_close_text() -> None:
    preview = LaunchPreview(needs_branch=frozenset({(KEY[0], 2)}))
    facts = {**SUMMARY_OK, LAUNCH_PREVIEW: Fact(preview, NOW)}
    assert _old_row(global_facts=facts).next_action == CLOSE_TEXT


def test_not_assigned_to_me_continues() -> None:
    active = _assessment(active=True)
    row = _old_row(active, assignees=("other",))
    assert row.next_action == "continue in VS Code"


def test_stale_non_failure_status_moved_on() -> None:
    row = _old_row(labels=(S04,))
    assert row.next_action == "status moved on — close VS Code; folder is then removed"
