"""Tests for hub.core.assess.base: the draft and ``assess_row``."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import cast

from mcp_coder.hub.core.assess.base import RowDraft, assess_row
from mcp_coder.hub.core.memory import RowMemory
from mcp_coder.hub.core.model import (
    AssessContext,
    Attention,
    CellKey,
    Fact,
    LinkIndex,
    PartKey,
    RowFacts,
)
from tests.hub.conftest import (
    make_context,
    make_issue,
    make_registry,
    make_row_facts,
)

ORDER_CELL: CellKey[list[str]] = CellKey("order")
GLOBAL_CELL: CellKey[int | None] = CellKey("global")
COUNT: PartKey[int] = PartKey("count")

ContributeFn = Callable[[RowFacts, AssessContext, RowDraft], None]


@dataclass(frozen=True)
class FakeContributor:
    """Contributor whose rule is a plain function."""

    name: str
    order: int
    fn: ContributeFn

    def contribute(self, facts: RowFacts, ctx: AssessContext, draft: RowDraft) -> None:
        """Apply ``fn``."""
        self.fn(facts, ctx, draft)


def _recorder(label: str) -> ContributeFn:
    def fn(_facts: RowFacts, _ctx: AssessContext, draft: RowDraft) -> None:
        seen = cast(list[str], draft.cells.get(ORDER_CELL.name, []))
        draft.set_cell(ORDER_CELL, [*seen, label])
        draft.why.append(label)

    return fn


def _facts(
    number: int = 5, updated_at: str | None = "2026-01-01T00:00:00Z"
) -> RowFacts:
    return make_row_facts(make_issue(number, updated_at=updated_at))


def test_raise_attention_keeps_max_and_appends_reasons() -> None:
    draft = RowDraft()
    draft.raise_attention(Attention.RED, "failed")
    draft.raise_attention(Attention.YELLOW, "slow")
    assert draft.attention is Attention.RED
    assert draft.attention_reasons == ["failed", "slow"]


def test_set_cell() -> None:
    draft = RowDraft()
    draft.set_cell(GLOBAL_CELL, 3)
    assert draft.cells == {"global": 3}


def test_contributors_run_by_order_regardless_of_list_order() -> None:
    contributors = [
        FakeContributor("c", 300, _recorder("c")),
        FakeContributor("a", 100, _recorder("a")),
        FakeContributor("b", 200, _recorder("b")),
    ]
    row = assess_row(
        _facts(),
        make_context(),
        contributors,
        selected_by=("active",),
        stale=frozenset(),
    )
    assert row.cells.get(ORDER_CELL) == ["a", "b", "c"]
    assert row.why == ("a", "b", "c")


def test_attention_is_max_and_reasons_append() -> None:
    def red(_f: RowFacts, _c: AssessContext, draft: RowDraft) -> None:
        draft.raise_attention(Attention.RED, "red")

    def yellow(_f: RowFacts, _c: AssessContext, draft: RowDraft) -> None:
        draft.raise_attention(Attention.YELLOW, "yellow")

    row = assess_row(
        _facts(),
        make_context(),
        [FakeContributor("r", 1, red), FakeContributor("y", 2, yellow)],
        selected_by=("active",),
        stale=frozenset(),
    )
    assert row.attention is Attention.RED
    assert row.attention_reasons == ("red", "yellow")


def test_context_from_selected_by() -> None:
    seen: list[bool] = []

    def record(_f: RowFacts, _c: AssessContext, draft: RowDraft) -> None:
        seen.append(draft.context)

    contributors = [FakeContributor("ctx", 1, record)]
    active = assess_row(
        _facts(),
        make_context(),
        contributors,
        selected_by=("active", "all_open"),
        stale=frozenset(),
    )
    context = assess_row(
        _facts(),
        make_context(),
        contributors,
        selected_by=("all_open",),
        stale=frozenset(),
    )
    assert active.context is False
    assert context.context is True
    assert seen == [False, True]
    assert context.selected_by == ("all_open",)


def test_row_identity_priority_and_defaults() -> None:
    registry = make_registry("first", "second")
    repo = registry.refs[1]
    issue = make_issue(
        42, repo="owner/second", title="Answer", updated_at="2026-03-04T05:06:07Z"
    )
    stale = frozenset({"sessions"})
    row = assess_row(
        make_row_facts(issue, repo=repo),
        make_context(repos=registry),
        [],
        selected_by=("active",),
        stale=stale,
    )
    assert row.key == ("owner/second", 42)
    assert row.repo_name == "second"
    assert row.title == "Answer"
    assert row.url == "https://github.com/owner/second/issues/42"
    assert row.priority == (0, 0, "2026-03-04T05:06:07Z", 1, 42)
    assert row.stale == stale
    assert row.dimmed is False
    assert row.busy is None
    assert row.next_to_pick is False
    assert row.status is None
    assert row.category is None
    assert row.assignment == "none"
    assert row.attention is Attention.NONE
    assert row.held is False
    assert row.hold_reasons == ()
    assert row.next_action == ""
    assert row.inline_action is None


def test_priority_without_updated_at() -> None:
    row = assess_row(
        _facts(7, updated_at=None),
        make_context(),
        [],
        selected_by=("active",),
        stale=frozenset(),
    )
    assert row.priority == (0, 0, "", 0, 7)


def test_busy_from_memory_and_next_to_pick_from_links() -> None:
    facts = _facts(5)
    ctx = make_context(
        memory={facts.key: RowMemory(busy="Refreshing")},
        links=LinkIndex(next_to_pick=frozenset({facts.key})),
    )
    row = assess_row(facts, ctx, [], selected_by=("active",), stale=frozenset())
    assert row.busy == "Refreshing"
    assert row.next_to_pick is True


def test_draft_fields_copied_to_row() -> None:
    ctx = make_context()
    status = ctx.labels.status("status-04:plan-review")

    def fill(_f: RowFacts, _c: AssessContext, draft: RowDraft) -> None:
        draft.status = status
        draft.status_labels = ("status-04:plan-review",)
        draft.category = "human_action"
        draft.assignment = "me"
        draft.next_action = "Review plan"
        draft.inline_action = "launch"

    row = assess_row(
        _facts(),
        ctx,
        [FakeContributor("fill", 1, fill)],
        selected_by=("active",),
        stale=frozenset(),
    )
    assert row.status is status
    assert row.category == "human_action"
    assert row.assignment == "me"
    assert row.next_action == "Review plan"
    assert row.inline_action == "launch"


def test_contributor_reads_global_fact() -> None:
    def read_global(_f: RowFacts, ctx: AssessContext, draft: RowDraft) -> None:
        fact = ctx.global_facts.get(COUNT)
        count: int | None = fact.value if fact is not None else None
        draft.set_cell(GLOBAL_CELL, count)

    ctx = make_context(global_facts={COUNT: Fact(12, None)})
    row = assess_row(
        _facts(),
        ctx,
        [FakeContributor("global", 1, read_global)],
        selected_by=("active",),
        stale=frozenset(),
    )
    assert row.cells.get(GLOBAL_CELL) == 12


def test_contributor_reads_row_part() -> None:
    def read_part(facts: RowFacts, _c: AssessContext, draft: RowDraft) -> None:
        fact = facts.get(COUNT)
        draft.set_cell(GLOBAL_CELL, fact.value if fact is not None else None)

    facts = make_row_facts(make_issue(5), parts={"count": Fact(4, None)})
    row = assess_row(
        facts,
        make_context(),
        [FakeContributor("part", 1, read_part)],
        selected_by=("active",),
        stale=frozenset(),
    )
    assert row.cells.get(GLOBAL_CELL) == 4
