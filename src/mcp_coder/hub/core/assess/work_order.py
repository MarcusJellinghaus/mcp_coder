"""``work_order`` contributor: the row's work order and its why-lines.

Runs on context rows too. ``HoldContributor`` keeps "blocks #X, #Y"; this one
adds only what is new: the transitive count, cycle and critical-path facts and
the merge-first hint. Must run after ``status`` (100), whose label it reads.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from ..model import AssessContext, CellKey, IssueKey, RowFacts, WorkOrder
from .base import RowDraft
from .hold import short_ref

PR_CREATED_ID = "pr_created"


@dataclass(frozen=True)
class WorkOrderCell:
    """The row's work order plus the refs the Order tooltip lists."""

    order: WorkOrder
    dependents: tuple[str, ...]
    """Direct dependents in the ranked node set, as short refs."""
    blockers: tuple[str, ...]
    """Open blockers, as short refs."""


WORK_ORDER: CellKey[WorkOrderCell] = CellKey("work_order")


class WorkOrderContributor:
    """Sets ``WORK_ORDER`` and the work-order why-lines for ranked rows."""

    name = "work_order"
    order = 165

    def contribute(self, facts: RowFacts, ctx: AssessContext, draft: RowDraft) -> None:
        """Copy the ranking into the cell; explain what the direct refs do not."""
        links = ctx.links
        key = facts.key
        order = links.work_order.get(key)
        if order is None:
            return

        def refs(keys: Iterable[IssueKey]) -> tuple[str, ...]:
            return tuple(short_ref(key, k) for k in keys)

        dependents = [k for k in links.blocking.get(key, ()) if k in links.work_order]
        draft.set_cell(
            WORK_ORDER,
            WorkOrderCell(
                order, refs(dependents), refs(links.open_blockers.get(key, ()))
            ),
        )
        parts: list[str] = []
        if order.blocks_count > len(dependents):
            parts.append(f"{order.blocks_count} transitively")
        if order.in_cycle:
            parts.append("in a dependency cycle")
        if order.on_critical_path:
            parts.append("on critical path")
        if parts:
            draft.why.append(" · ".join(parts))
        status = draft.status
        if (
            status is not None
            and status.internal_id == PR_CREATED_ID
            and order.blocks_count > 0
        ):
            draft.why.append(f"merge first: unblocks {order.blocks_count}")
