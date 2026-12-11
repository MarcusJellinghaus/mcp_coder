"""Tests for hub.core.assess.kept_merged: ``KeptMergedContributor``."""

from __future__ import annotations

from collections.abc import Sequence

import pytest

from mcp_coder.hub.core.assess import CONTRIBUTORS
from mcp_coder.hub.core.assess.base import RowDraft, assess_row
from mcp_coder.hub.core.assess.kept_merged import (
    KEPT_RANK,
    KeptMergedContributor,
    is_kept_closed,
)
from mcp_coder.hub.core.model import Attention, RowFacts, RowView
from tests.hub.conftest import make_context, make_issue, make_row_facts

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


def test_kept_row_sorts_after_rank_5() -> None:
    kept = _row(_facts((S01,), number=1), ("kept_merged",))
    rank_5 = _row(_facts((), state="open", assignees=(), number=2), ("active",))
    assert rank_5.priority[:2] == (5, 0)
    assert sorted([kept, rank_5], key=lambda r: r.priority) == [rank_5, kept]
