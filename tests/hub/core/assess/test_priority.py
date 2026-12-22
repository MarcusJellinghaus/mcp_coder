"""Tests for hub.core.assess.priority: ``rank_of`` and ``PriorityContributor``."""

from __future__ import annotations

import copy
from collections.abc import Sequence

import pytest

from mcp_coder.config.label_config import LabelCatalogue, catalogue_from_config
from mcp_coder.hub.core.assess.base import RowContributor, RowDraft, assess_row
from mcp_coder.hub.core.assess.hold import HoldContributor
from mcp_coder.hub.core.assess.priority import PriorityContributor, rank_of
from mcp_coder.hub.core.assess.status import StatusContributor
from mcp_coder.hub.core.model import AssessContext, LinkIndex, RowFacts, WorkOrder
from tests.hub.builders import (
    DEFAULT_REPO,
    make_context,
    make_issue,
    make_row_facts,
)
from tests.hub.catalogue_config import CATALOGUE_CONFIG

KEY = (DEFAULT_REPO, 1)
OTHER = (DEFAULT_REPO, 2)
THIRD = (DEFAULT_REPO, 3)
S01 = "status-01:created"
S01B = "status-01b:analysed-awaiting-blocker"
S02 = "status-02:awaiting-planning"
S03 = "status-03:planning"
S04 = "status-04:plan-review"
S06F = "status-06f:implementing-failed"
S11Q = "status-11q:issue-your-turn"


def _catalogue() -> LabelCatalogue:
    """Fixture catalogue plus ``status-11q``, which has no session commands."""
    config = copy.deepcopy(CATALOGUE_CONFIG)
    config["workflow_labels"].append(
        {
            "internal_id": "issue_your_turn",
            "name": S11Q,
            "color": "34d399",
            "description": "Issue analysed: the author's turn",
            "category": "human_action",
            "vscodeclaude": {
                "emoji": "🙋",
                "display_name": "ISSUE YOUR TURN",
                "stage_short": "turn",
            },
        }
    )
    return catalogue_from_config(config)


CATALOGUE = _catalogue()
CONTRIBUTORS: list[RowContributor] = [
    StatusContributor(),
    HoldContributor(),
    PriorityContributor(),
]


def _facts(  # pylint: disable=too-many-arguments
    labels: Sequence[str] = (),
    assignees: Sequence[str] = (),
    *,
    number: int = 1,
    state: str = "open",
    blocked_by_open: int = 0,
    updated_at: str | None = "2026-01-01T00:00:00Z",
) -> RowFacts:
    issue = make_issue(
        number, labels=labels, assignees=assignees, state=state, updated_at=updated_at
    )
    issue["blocked_by_open"] = blocked_by_open
    return make_row_facts(issue)


def _draft(facts: RowFacts, ctx: AssessContext) -> RowDraft:
    draft = RowDraft()
    for contributor in CONTRIBUTORS:
        contributor.contribute(facts, ctx, draft)
    return draft


def _rank(
    labels: Sequence[str] = (),
    assignees: Sequence[str] = (),
    *,
    links: LinkIndex | None = None,
    state: str = "open",
    blocked_by_open: int = 0,
) -> tuple[int, int]:
    facts = _facts(labels, assignees, state=state, blocked_by_open=blocked_by_open)
    return _draft(facts, make_context(links=links or LinkIndex())).rank


def test_contributor_spec() -> None:
    contributor = PriorityContributor()
    assert (contributor.name, contributor.order) == ("priority", 250)


def test_draft_rank_defaults_to_unranked() -> None:
    assert RowDraft().rank == (0, 0)


@pytest.mark.parametrize(
    ("labels", "assignees", "expected"),
    [
        ([S01], ["me"], (1, 0)),
        ([S04], ["me"], (1, 0)),
        ([S04], ["ME"], (1, 0)),
        ([S04], ["other"], (5, 0)),
        ([S04], [], (5, 0)),
        ([S04, "wait"], ["me"], (5, 0)),
        ([S06F], ["me"], (2, 0)),
        ([S06F], [], (2, 0)),
        ([S02], ["me"], (5, 0)),
        ([S03], ["me"], (5, 0)),
        ([S01B], ["me"], (5, 0)),
        ([], ["me"], (5, 0)),
        ([S04, S01], ["me"], (5, 0)),
    ],
    ids=[
        "01 mine",
        "04 mine",
        "04 mine casefolded",
        "04 other",
        "04 unassigned",
        "04 mine wait",
        "failure mine",
        "failure unassigned",
        "02 bot",
        "03 bot busy",
        "status without commands",
        "no status",
        "two status labels",
    ],
)
def test_rank_by_labels_and_assignees(
    labels: list[str], assignees: list[str], expected: tuple[int, int]
) -> None:
    assert _rank(labels, assignees) == expected


@pytest.mark.parametrize(
    ("state", "expected"),
    [("open", (1, 0)), ("closed", (5, 0))],
)
def test_rank_1_needs_an_open_issue(state: str, expected: tuple[int, int]) -> None:
    assert _rank([S04], ["me"], state=state) == expected


def test_epic_parent_with_ignore_label_is_not_rank_1() -> None:
    links = LinkIndex(is_parent=frozenset({KEY}))
    facts = _facts(["Epic", S01], ["me"])
    draft = _draft(facts, make_context(links=links))
    assert draft.held is False
    assert draft.rank == (5, 0)


@pytest.mark.parametrize(
    ("labels", "assignees", "blocked_by_open", "expected"),
    [
        ([S11Q], ["me"], 0, (1, 0)),
        ([S11Q], ["me"], 1, (1, 0)),
        ([S11Q], [], 0, (5, 0)),
        ([S11Q], ["other"], 0, (5, 0)),
        ([S11Q, "wait"], ["me"], 0, (5, 0)),
    ],
    ids=["mine", "mine, open blocker", "unassigned", "other", "mine, wait"],
)
def test_issue_your_turn_rank(
    labels: list[str],
    assignees: list[str],
    blocked_by_open: int,
    expected: tuple[int, int],
) -> None:
    facts = _facts(labels, assignees, blocked_by_open=blocked_by_open)
    assert _draft(facts, make_context(labels=CATALOGUE)).rank == expected


def test_natively_blocked_is_not_rank_1() -> None:
    facts = _facts([S04], ["me"], blocked_by_open=1)
    draft = _draft(facts, make_context())
    assert draft.held is True
    assert draft.rank == (5, 0)


def test_more_blocked_first() -> None:
    two = _rank(links=LinkIndex(blocking={KEY: (OTHER, THIRD)}))
    one = _rank(links=LinkIndex(blocking={KEY: (OTHER,)}))
    assert two == (3, -2)
    assert one == (3, -1)
    assert two < one


def test_transitive_blocks_count_breaks_the_tie() -> None:
    links = LinkIndex(
        blocking={KEY: (OTHER,)}, work_order={KEY: WorkOrder(1, 3, True, False)}
    )
    assert _rank(links=links) == (3, -3)


def test_without_work_order_falls_back_to_direct_count() -> None:
    assert _rank(links=LinkIndex(blocking={KEY: (OTHER,)})) == (3, -1)


def test_zero_blocks_count_stays_rank_3() -> None:
    links = LinkIndex(
        blocking={KEY: (OTHER,)}, work_order={KEY: WorkOrder(1, 0, False, False)}
    )
    assert _rank(links=links) == (3, 0)


def test_work_order_without_blocking_is_not_rank_3() -> None:
    links = LinkIndex(work_order={KEY: WorkOrder(1, 2, False, False)})
    assert _rank(links=links) == (5, 0)


def test_closed_blocker_is_not_rank_3() -> None:
    links = LinkIndex(blocking={KEY: (OTHER,)})
    assert _rank(links=links, state="closed") == (5, 0)


def test_next_in_epic() -> None:
    assert _rank(links=LinkIndex(next_in_epic=frozenset({KEY}))) == (4, 0)


def test_failure_wins_over_blocking() -> None:
    links = LinkIndex(blocking={KEY: (OTHER,)}, next_in_epic=frozenset({KEY}))
    assert _rank([S06F], links=links) == (2, 0)


def test_blocking_wins_over_next_in_epic() -> None:
    links = LinkIndex(blocking={KEY: (OTHER,)}, next_in_epic=frozenset({KEY}))
    assert _rank(links=links) == (3, -1)


def test_rank_of_reads_the_draft() -> None:
    ctx = make_context()
    draft = RowDraft(status=ctx.labels.status(S04), assignment="me")
    assert rank_of(_facts([S04], ["me"]), ctx, draft) == (1, 0)
    draft.held = True
    assert rank_of(_facts([S04], ["me"]), ctx, draft) == (5, 0)


def test_runs_on_context_rows() -> None:
    draft = RowDraft(context=True)
    PriorityContributor().contribute(
        _facts(), make_context(links=LinkIndex(next_in_epic=frozenset({KEY}))), draft
    )
    assert draft.rank == (4, 0)


def test_priority_tuple_includes_the_rank() -> None:
    row = assess_row(
        _facts([S04], ["me"], updated_at="2026-03-04T05:06:07Z"),
        make_context(),
        CONTRIBUTORS,
        selected_by=("active",),
        stale=frozenset(),
    )
    assert row.priority == (1, 0, "2026-03-04T05:06:07Z", 0, 1)


def test_missing_updated_at_sorts_first_within_a_rank() -> None:
    rows = [
        assess_row(
            _facts([S04], ["me"], number=number, updated_at=updated_at),
            make_context(),
            CONTRIBUTORS,
            selected_by=("active",),
            stale=frozenset(),
        )
        for number, updated_at in [(1, "2026-03-04T05:06:07Z"), (2, None)]
    ]
    ordered = sorted(rows, key=lambda row: row.priority)
    assert [row.key[1] for row in ordered] == [2, 1]
    assert ordered[0].priority == (1, 0, "", 0, 2)


def test_rank_orders_before_updated_at() -> None:
    old_other = assess_row(
        _facts([S04], ["other"], number=1, updated_at="2025-01-01T00:00:00Z"),
        make_context(),
        CONTRIBUTORS,
        selected_by=("active",),
        stale=frozenset(),
    )
    new_mine = assess_row(
        _facts([S04], ["me"], number=2, updated_at="2026-06-01T00:00:00Z"),
        make_context(),
        CONTRIBUTORS,
        selected_by=("active",),
        stale=frozenset(),
    )
    assert sorted([old_other, new_mine], key=lambda r: r.priority) == [
        new_mine,
        old_other,
    ]
