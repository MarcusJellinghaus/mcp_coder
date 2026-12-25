"""Tests for hub.core.assess.next_action: old sessions meeting a failure status."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest

from mcp_coder.hub.core.assess.base import RowDraft
from mcp_coder.hub.core.assess.session_action import (
    NEW_PROBLEM_CLOSE,
    NEW_PROBLEM_TYPE,
    OLD_SESSION_BLOCKS,
    OLD_SESSION_BLOCKS_REASON,
    SUPERSEDED_OFF_WHY,
    _closed_stale_action,
)
from mcp_coder.hub.core.assess.turn import TURN_CELL, TURN_ME
from mcp_coder.hub.core.model import Attention, Fact, PartKey, RowView
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.sources.issue_cache import LAUNCH_PREVIEW, LaunchPreview
from mcp_coder.workflows.vscodeclaude.types import LivenessRule, SessionAssessment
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


UNVERIFIED = "unverified git status (Error), non-empty"


def _closed_stale(
    git: str = "Clean",
    *,
    rule: LivenessRule = LivenessRule.NO_MATCH,
    reason: str = "",
) -> SessionAssessment:
    """Return a closed session of an open issue whose status moved on."""
    return _assessment(stale=True, eligible=False, git=git, rule=rule, reason=reason)


def test_closed_no_window_reads_old_session_blocks() -> None:
    row = _old_row(_closed_stale(rule=LivenessRule.NO_WINDOW), labels=(S04,))
    assert row.next_action == OLD_SESSION_BLOCKS
    assert row.cells.get(TURN_CELL) == TURN_ME
    assert row.attention == Attention.YELLOW
    assert OLD_SESSION_BLOCKS_REASON in row.attention_reasons
    assert OLD_SESSION_BLOCKS in row.why


@pytest.mark.parametrize(
    ("git", "reason"),
    [
        ("Error", UNVERIFIED),
        ("No Git", "unverified git status (No Git), non-empty"),
    ],
    ids=["error", "no-git"],
)
def test_closed_unverified_git_reads_session_skipped(git: str, reason: str) -> None:
    row = _old_row(_closed_stale(git, reason=reason), labels=(S04,))
    assert row.next_action == f"session skipped: {reason}"
    assert row.cells.get(TURN_CELL) == TURN_ME
    assert row.attention == Attention.YELLOW
    assert "session skipped" in row.attention_reasons


@pytest.mark.parametrize(
    ("assessment", "settings", "text"),
    [
        (
            _closed_stale(rule=LivenessRule.NO_WINDOW),
            OFF,
            "double-click Session to reopen",
        ),
        (_closed_stale("Dirty", reason="dirty"), ON, "double-click Session to reopen"),
        (_closed_stale(), ON, "folder removed after 5 min closed"),
        (_assessment(rule=LivenessRule.NO_WINDOW), ON, "reopens automatically"),
    ],
    ids=["launch-off", "dirty", "clean-no-match", "eligible"],
)
def test_closed_other_cases_keep_their_text(
    assessment: SessionAssessment, settings: Settings, text: str
) -> None:
    row = _old_row(assessment, labels=(S04,), settings=settings)
    assert row.next_action == text


@pytest.mark.parametrize(
    ("assessment", "on", "reopenable"),
    [
        (_closed_stale(rule=LivenessRule.NO_WINDOW), False, True),
        (_closed_stale(rule=LivenessRule.NO_WINDOW), True, False),
        (
            _assessment(
                stale=True, eligible=False, is_open=False, rule=LivenessRule.NO_WINDOW
            ),
            True,
            True,
        ),
        (_assessment(eligible=False, rule=LivenessRule.NO_WINDOW), True, True),
        (
            _assessment(
                stale=True, eligible=False, unknown=True, rule=LivenessRule.NO_WINDOW
            ),
            True,
            True,
        ),
        (_closed_stale(), True, True),
    ],
    ids=["off", "not-reopenable", "closed", "not-stale", "unknown", "clean-no-match"],
)
def test_closed_stale_action_none(
    assessment: SessionAssessment, on: bool, reopenable: bool
) -> None:
    draft = RowDraft()
    assert _closed_stale_action(assessment, on, reopenable, draft) is None
    assert draft.attention == Attention.NONE
    assert not draft.why


def test_closed_stale_action_no_window() -> None:
    draft = RowDraft()
    result = _closed_stale_action(
        _closed_stale(rule=LivenessRule.NO_WINDOW), True, True, draft
    )
    assert result == (OLD_SESSION_BLOCKS, TURN_ME)
    assert draft.attention == Attention.YELLOW
    assert draft.attention_reasons == [OLD_SESSION_BLOCKS_REASON]
    assert draft.why == [OLD_SESSION_BLOCKS]


@pytest.mark.parametrize("git", ["Error", "No Git"])
def test_closed_stale_action_unverified_git(git: str) -> None:
    draft = RowDraft()
    result = _closed_stale_action(
        _closed_stale(git, reason=UNVERIFIED), True, True, draft
    )
    assert result == (f"session skipped: {UNVERIFIED}", TURN_ME)
    assert draft.attention == Attention.YELLOW
    assert draft.attention_reasons == ["session skipped"]
