"""Row contributors and the mutable draft they write into."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from ..labels import Category, StatusInfo
from ..model import AssessContext, Assignment, Attention, HoldReason, RowFacts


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
