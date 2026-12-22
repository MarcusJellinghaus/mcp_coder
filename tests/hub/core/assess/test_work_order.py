"""Tests for hub.core.assess.work_order: ``WorkOrderContributor``."""

from __future__ import annotations

from mcp_coder.config.label_config import load_label_catalogue
from mcp_coder.hub.core.assess.base import RowDraft
from mcp_coder.hub.core.assess.work_order import (
    WORK_ORDER,
    WorkOrderCell,
    WorkOrderContributor,
)
from mcp_coder.hub.core.model import LinkIndex, WorkOrder
from tests.hub.builders import DEFAULT_REPO, make_context, make_issue, make_row_facts

KEY = (DEFAULT_REPO, 1)
DEPENDENT = (DEFAULT_REPO, 2)
PARENT = (DEFAULT_REPO, 10)
BLOCKER = (DEFAULT_REPO, 3)
FOREIGN = ("owner/other", 4)


def _order(
    blocks_count: int = 0, *, critical: bool = False, cycle: bool = False
) -> WorkOrder:
    return WorkOrder(
        position=1,
        blocks_count=blocks_count,
        on_critical_path=critical,
        in_cycle=cycle,
    )


def _run(links: LinkIndex, draft: RowDraft | None = None) -> RowDraft:
    draft = draft if draft is not None else RowDraft()
    WorkOrderContributor().contribute(
        make_row_facts(make_issue(1)), make_context(links=links), draft
    )
    return draft


def _links(order: WorkOrder, *dependents: tuple[str, int]) -> LinkIndex:
    return LinkIndex(
        work_order={KEY: order, **{d: _order() for d in dependents}},
        blocking={KEY: dependents} if dependents else {},
    )


def _status_draft(name: str) -> RowDraft:
    return RowDraft(status=load_label_catalogue().status(name))


def test_contributor_spec() -> None:
    contributor = WorkOrderContributor()
    assert (contributor.name, contributor.order) == ("work_order", 165)


def test_no_work_order_gives_no_cell_and_no_why() -> None:
    draft = _run(LinkIndex(blocking={KEY: (DEPENDENT,)}))
    assert WORK_ORDER.name not in draft.cells
    assert not draft.why


def test_cell_holds_order_dependents_and_blockers() -> None:
    order = _order(2)
    links = LinkIndex(
        work_order={KEY: order, DEPENDENT: _order()},
        blocking={KEY: (DEPENDENT, PARENT)},
        open_blockers={KEY: (BLOCKER, FOREIGN)},
    )
    draft = _run(links)
    assert draft.cells[WORK_ORDER.name] == WorkOrderCell(
        order=order, dependents=("#2",), blockers=("#3", "#4 (owner/other)")
    )


def test_transitive_count_above_direct() -> None:
    assert _run(_links(_order(3), DEPENDENT)).why == ["3 transitively"]


def test_equal_counts_not_critical_gives_no_line() -> None:
    assert not _run(_links(_order(1), DEPENDENT)).why


def test_critical_only() -> None:
    draft = _run(_links(_order(1, critical=True), DEPENDENT))
    assert draft.why == ["on critical path"]


def test_transitive_and_critical() -> None:
    draft = _run(_links(_order(3, critical=True), DEPENDENT))
    assert draft.why == ["3 transitively · on critical path"]


def test_cycle_never_says_zero_transitively() -> None:
    draft = _run(_links(_order(0, cycle=True), DEPENDENT))
    assert draft.why == ["in a dependency cycle"]


def test_merge_first_on_pr_created() -> None:
    draft = _run(
        _links(_order(2), DEPENDENT, (DEFAULT_REPO, 5)),
        _status_draft("status-10:pr-created"),
    )
    assert draft.why == ["merge first: unblocks 2"]


def test_no_merge_first_without_blocked_issues() -> None:
    draft = _run(_links(_order(0)), _status_draft("status-10:pr-created"))
    assert not draft.why


def test_no_merge_first_on_merge_failed() -> None:
    draft = _run(
        _links(_order(2), DEPENDENT, (DEFAULT_REPO, 5)),
        _status_draft("status-99f:merge-failed"),
    )
    assert not draft.why
