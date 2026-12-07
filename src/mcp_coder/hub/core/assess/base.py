"""Row contributors, the mutable draft they write into, and ``assess_row``."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Protocol, TypeVar

from ..labels import Category, StatusInfo
from ..model import (
    AssessContext,
    Assignment,
    Attention,
    CellKey,
    CellMap,
    HoldReason,
    RowFacts,
    RowView,
)

T = TypeVar("T")


@dataclass
class RowDraft:  # pylint: disable=too-many-instance-attributes
    """Per-row values contributors set; ``context`` is read-only for them."""

    context: bool = False
    status: StatusInfo | None = None
    status_labels: tuple[str, ...] = ()
    category: Category | None = None
    assignment: Assignment = "none"
    attention: Attention = Attention.NONE
    attention_reasons: list[str] = field(default_factory=list)
    held: bool = False
    hold_reasons: list[HoldReason] = field(default_factory=list)
    next_action: str = ""
    why: list[str] = field(default_factory=list)
    inline_action: str | None = None
    cells: dict[str, object] = field(default_factory=dict)
    rank: tuple[int, int] = (0, 0)
    """``(priority rank, tie-break within the rank)``; ``(0, 0)`` is unranked."""

    def raise_attention(self, level: Attention, reason: str) -> None:
        """Raise the attention to at least ``level`` and append the reason."""
        self.attention = max(self.attention, level)
        self.attention_reasons.append(reason)

    def set_cell(self, key: CellKey[T], value: T) -> None:
        """Set the row's view value for ``key``."""
        self.cells[key.name] = value


class RowContributor(Protocol):
    """Pure per-row rule; contributors run in ``order``."""

    @property
    def name(self) -> str:
        """Contributor name."""

    @property
    def order(self) -> int:
        """Position among the contributors."""

    def contribute(self, facts: RowFacts, ctx: AssessContext, draft: RowDraft) -> None:
        """Read the facts and the context; write into ``draft``."""


def assess_row(
    facts: RowFacts,
    ctx: AssessContext,
    contributors: Sequence[RowContributor],
    *,
    selected_by: tuple[str, ...],
    stale: frozenset[str],
) -> RowView:
    """Apply the contributors by ``order`` and build the row.

    A row is a context row when the ``active`` selector did not pick it.
    ``dimmed`` is left ``False`` for the highlight stage.

    Returns:
        The assessed row; ``priority`` is ``(rank, tie-break, updated_at,
        repo order, number)``, a missing ``updated_at`` sorting as ``""``.

    Raises:
        ValueError: The facts carry no cached issue (selectors pick cached
            keys only, so the engine never passes one).
    """
    issue = facts.issue.value
    if issue is None:
        raise ValueError(f"No cached issue for row {facts.key}")
    draft = RowDraft(context="active" not in selected_by)
    for contributor in sorted(contributors, key=lambda c: c.order):
        contributor.contribute(facts, ctx, draft)
    memory = ctx.memory.get(facts.key)
    return RowView(
        key=facts.key,
        repo_name=facts.repo.name,
        title=issue["title"],
        url=issue["url"],
        selected_by=selected_by,
        context=draft.context,
        status=draft.status,
        category=draft.category,
        assignment=draft.assignment,
        attention=draft.attention,
        attention_reasons=tuple(draft.attention_reasons),
        held=draft.held,
        hold_reasons=tuple(draft.hold_reasons),
        next_action=draft.next_action,
        why=tuple(draft.why),
        inline_action=draft.inline_action,
        cells=CellMap(dict(draft.cells)),
        priority=(
            *draft.rank,
            issue["updated_at"] or "",
            facts.repo.order,
            issue["number"],
        ),
        stale=stale,
        next_to_pick=facts.key in ctx.links.next_to_pick,
        dimmed=False,
        busy=memory.busy if memory is not None else None,
    )
