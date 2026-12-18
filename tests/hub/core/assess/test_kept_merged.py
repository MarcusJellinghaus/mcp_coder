"""Tests for hub.core.assess.kept_merged: ``KeptMergedContributor``."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace

import pytest

from mcp_coder.hub.core.assess import CONTRIBUTORS
from mcp_coder.hub.core.assess.base import RowDraft, assess_row
from mcp_coder.hub.core.assess.kept_merged import (
    KEPT_RANK,
    KeptMergedContributor,
    has_active_session,
    is_kept_closed,
)
from mcp_coder.hub.core.model import Attention, RowFacts, RowView
from mcp_coder.hub.core.sources.sessions import SESSIONS, SessionPart
from mcp_coder.workflows.vscodeclaude.types import SessionAction
from tests.hub.builders import make_context, make_issue, make_row_facts
from tests.hub.core.assess.next_action_rows import (
    CATALOGUE,
    SUMMARY_OK,
    _assessment,
    _part,
    _sessions,
)

S01 = "status-01:created"
S04 = "status-04:plan-review"
S06F = "status-06f:implementing-failed"


def _facts(
    labels: Sequence[str],
    *,
    state: str = "closed",
    assignees: Sequence[str] = ("me",),
    number: int = 1,
) -> RowFacts:
    issue = make_issue(number, labels=labels, state=state, assignees=assignees)
    return make_row_facts(issue)


def _row(facts: RowFacts, selected_by: tuple[str, ...]) -> RowView:
    return assess_row(
        facts,
        make_context(),
        CONTRIBUTORS,
        selected_by=selected_by,
        stale=frozenset(),
    )


def test_contributor_spec() -> None:
    contributor = KeptMergedContributor()
    assert (contributor.name, contributor.order) == ("kept_merged", 300)
    assert KEPT_RANK == (6, 0)


@pytest.mark.parametrize(
    ("context", "state", "kept"),
    [(True, "closed", True), (True, "open", False), (False, "closed", False)],
    ids=["closed context", "open context", "closed session"],
)
def test_is_kept_closed(context: bool, state: str, kept: bool) -> None:
    draft = RowDraft(context=context)
    assert is_kept_closed(draft, _facts((S04,), state=state)) is kept


@pytest.mark.parametrize(
    "labels", [(S06F,), (S04, S06F)], ids=["failure status", "two status labels"]
)
def test_kept_row_has_no_attention_and_ranks_last(labels: tuple[str, ...]) -> None:
    row = _row(_facts(labels), ("kept_merged",))
    assert row.context is True
    assert row.attention is Attention.NONE
    assert row.attention_reasons == ()
    assert row.priority[:2] == KEPT_RANK
    assert row.next_action == ""


def test_closed_session_row_is_unchanged() -> None:
    row = _row(_facts((S04, S06F)), ("active",))
    assert row.attention is Attention.DARK_RED
    assert row.attention_reasons != ()
    assert row.priority[:2] != KEPT_RANK


def test_open_context_row_keeps_attention_and_rank() -> None:
    two_labels = _row(_facts((S04, S06F), state="open"), ("all_open",))
    failure = _row(_facts((S06F,), state="open"), ("all_open",))
    assert two_labels.context is True
    assert two_labels.attention is Attention.DARK_RED
    assert two_labels.priority[:2] == (5, 0)
    assert failure.priority[:2] == (2, 0)


def _session_facts(*parts: SessionPart) -> RowFacts:
    issue = make_issue(1, labels=(S04,), state="closed", assignees=("me",))
    return make_row_facts(issue, parts={SESSIONS.name: _sessions(*parts)})


ACTIVE = _assessment(active=True, is_open=False, eligible=False)
INACTIVE = _assessment(is_open=False, eligible=False)


@pytest.mark.parametrize(
    ("parts", "expected"),
    [
        ((), False),
        ((_part(INACTIVE),), False),
        ((_part(ACTIVE),), True),
        ((_part(ACTIVE), _part(ACTIVE, folder="C:/w/repo_1b", tbd=True)), True),
        ((_part(ACTIVE), _part(ACTIVE, folder="C:/w/repo_1b")), False),
        ((_part(replace(ACTIVE, git_status="Missing")),), False),
        (
            (
                _part(
                    replace(
                        ACTIVE,
                        issue_state=replace(ACTIVE.issue_state, unknown=True),
                    )
                ),
            ),
            False,
        ),
        ((_part(_assessment(active=True)),), False),
    ],
    ids=[
        "none",
        "inactive",
        "active",
        "to_be_deleted sibling ignored",
        "two live",
        "active, folder missing",
        "active, unknown issue facts",
        "active, session facts still open",
    ],
)
def test_has_active_session(parts: tuple[SessionPart, ...], expected: bool) -> None:
    assert has_active_session(_session_facts(*parts)) is expected


def test_has_active_session_without_sessions_fact() -> None:
    assert has_active_session(_facts((S04,))) is False


def test_closed_row_with_stray_window_keeps_rank_and_attention() -> None:
    zombie = _assessment(
        active=True,
        git="Missing",
        action=SessionAction.INVESTIGATE_ZOMBIE,
        is_open=False,
        eligible=False,
    )
    row = assess_row(
        _session_facts(_part(zombie)),
        make_context(labels=CATALOGUE, global_facts=SUMMARY_OK),
        CONTRIBUTORS,
        selected_by=("active",),
        stale=frozenset(),
    )
    assert row.priority[:2] != KEPT_RANK
    assert row.attention is Attention.RED
    assert "stray VS Code window" in row.attention_reasons


def test_closed_row_with_session_facts_still_open_keeps_rank_and_attention() -> None:
    """The cache says closed, the session's issue facts still say open."""
    issue = make_issue(1, labels=(S04, S06F), state="closed", assignees=("me",))
    still_open = _assessment(active=True, action=SessionAction.KEEP_ACTIVE)
    facts = make_row_facts(issue, parts={SESSIONS.name: _sessions(_part(still_open))})
    row = assess_row(
        facts,
        make_context(labels=CATALOGUE, global_facts=SUMMARY_OK),
        CONTRIBUTORS,
        selected_by=("active",),
        stale=frozenset(),
    )
    assert row.next_action == "continue in VS Code"
    assert row.priority[:2] != KEPT_RANK
    assert row.attention is Attention.DARK_RED
    assert row.attention_reasons != ()


def test_kept_row_sorts_after_rank_5() -> None:
    kept = _row(_facts((S01,), number=1), ("kept_merged",))
    rank_5 = _row(_facts((), state="open", assignees=(), number=2), ("active",))
    assert rank_5.priority[:2] == (5, 0)
    assert sorted([kept, rank_5], key=lambda r: r.priority) == [rank_5, kept]
