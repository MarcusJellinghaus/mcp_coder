"""Tests for hub.core.assess.next_action: a session whose folder is gone.

With Launch interactive on, the text follows the launch preview: a new
session is promised only for an issue the preview lists as eligible while a
session slot is free.
"""

from __future__ import annotations

from typing import Any

import pytest

from mcp_coder.hub.core.assess.session_action import (
    GONE_REMOVED,
    GONE_RESTART,
    LINK_BRANCH,
    QUEUED_NO_SLOT,
)
from mcp_coder.hub.core.assess.turn import (
    TURN_BOT_WAIT,
    TURN_CELL,
    TURN_DONE,
    TURN_ME,
)
from mcp_coder.hub.core.cycles.interactive_launch import (
    LAUNCH_CAPACITY,
    LaunchCapacity,
)
from mcp_coder.hub.core.model import Attention, Fact, PartKey
from mcp_coder.hub.core.sources.issue_cache import LAUNCH_PREVIEW, LaunchPreview
from mcp_coder.workflows.vscodeclaude.types import SessionAction, SessionAssessment
from tests.hub.builders import DEFAULT_REPO, NOW, make_issue
from tests.hub.core.assess.next_action_rows import (
    KEY,
    ON,
    S04,
    SUMMARY_OK,
    _assessment,
    _ctx,
    _facts,
    _part,
    _row,
    _sessions,
)

S01 = "status-01:created"


def _gone() -> SessionAssessment:
    """Return a closed session of an eligible issue whose folder no longer exists."""
    return _assessment(git="Missing", action=SessionAction.REMOVE_MISSING)


def _eligible(repo: str = DEFAULT_REPO, number: int = KEY[1]) -> LaunchPreview:
    """Return a preview that lists ``(repo, number)`` as eligible."""
    return LaunchPreview(eligible=((repo, make_issue(number, labels=(S04,))),))


def _global_facts(
    preview: LaunchPreview | None, capacity: LaunchCapacity | None = None
) -> dict[PartKey[Any], Fact[Any]]:
    facts: dict[PartKey[Any], Fact[Any]] = dict(SUMMARY_OK)
    if preview is not None:
        facts[LAUNCH_PREVIEW] = Fact(preview, NOW)
    if capacity is not None:
        facts[LAUNCH_CAPACITY] = Fact(capacity, NOW)
    return facts


CASES = [
    pytest.param(_eligible(), None, GONE_RESTART, TURN_BOT_WAIT, id="eligible"),
    pytest.param(
        _eligible(number=7), None, GONE_REMOVED, TURN_DONE, id="not in preview"
    ),
    pytest.param(
        LaunchPreview(needs_branch=frozenset({KEY})),
        None,
        LINK_BRANCH,
        TURN_ME,
        id="needs branch",
    ),
    pytest.param(None, None, GONE_REMOVED, TURN_DONE, id="no preview"),
    pytest.param(
        _eligible(),
        LaunchCapacity(3, 3),
        QUEUED_NO_SLOT,
        TURN_BOT_WAIT,
        id="no free slot",
    ),
    pytest.param(
        _eligible(),
        LaunchCapacity(2, 3),
        GONE_RESTART,
        TURN_BOT_WAIT,
        id="free slot",
    ),
    pytest.param(
        _eligible(repo=DEFAULT_REPO.upper()),
        None,
        GONE_RESTART,
        TURN_BOT_WAIT,
        id="repo case differs",
    ),
    pytest.param(
        LaunchPreview(needs_branch=frozenset({(DEFAULT_REPO.upper(), KEY[1])})),
        None,
        LINK_BRANCH,
        TURN_ME,
        id="needs branch, repo case differs",
    ),
]


@pytest.mark.parametrize(("preview", "capacity", "text", "turn"), CASES)
def test_folder_gone_follows_launch_preview(
    preview: LaunchPreview | None,
    capacity: LaunchCapacity | None,
    text: str,
    turn: str,
) -> None:
    ctx = _ctx(settings=ON, global_facts=_global_facts(preview, capacity))
    row = _row(_facts(sessions=_sessions(_part(_gone()))), ctx)
    assert row.next_action == text
    assert row.cells.get(TURN_CELL) == turn
    if text == LINK_BRANCH:
        assert row.attention is Attention.YELLOW
        assert "linked branch missing" in row.attention_reasons
    else:
        assert row.attention is Attention.NONE
        assert not row.attention_reasons


def test_preview_of_another_type_counts_as_none() -> None:
    global_facts = _global_facts(None)
    global_facts[LAUNCH_PREVIEW] = Fact("not a preview", NOW)
    ctx = _ctx(settings=ON, global_facts=global_facts)
    row = _row(_facts(sessions=_sessions(_part(_gone()))), ctx)
    assert row.next_action == GONE_REMOVED


@pytest.mark.parametrize(
    ("labels", "attention", "reason"),
    [
        ((), Attention.YELLOW, "no status label"),
        ((S01, S04), Attention.DARK_RED, "2+ status labels"),
    ],
    ids=["no status label", "two status labels"],
)
def test_label_problems_keep_their_colour(
    labels: tuple[str, ...], attention: Attention, reason: str
) -> None:
    ctx = _ctx(settings=ON, global_facts=_global_facts(None))
    row = _row(_facts(labels, sessions=_sessions(_part(_gone()))), ctx)
    assert row.next_action == GONE_REMOVED
    assert row.cells.get(TURN_CELL) == TURN_DONE
    assert row.attention is attention
    assert any(r.startswith(reason) for r in row.attention_reasons)
