"""``hold`` contributor: why a row is held (ignore labels, open blockers).

Runs on context rows too, so their held marker and tooltip show. Must run
before ``next_action`` (330), which turns ``draft.held`` into its text for
rows without a session. "dependencies unknown" is a why-line, never a hold.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from mcp_coder.workflow_utils.issue_helpers import (
    BLOCKED_BY_DEPENDENCY,
    has_open_blocker,
    ignore_reasons,
)

from ..links import IssueRef
from ..model import AssessContext, HoldReason, IssueKey, RowFacts
from .base import RowDraft


@dataclass(frozen=True)
class LabelHold(HoldReason):
    """Held by an ignore label; ``text`` is the label as written on the issue."""

    color: str = ""
    description: str = ""


@dataclass(frozen=True)
class BlockerHold(HoldReason):
    """Held by an open blocker; ``ref`` is ``None`` for count-only lines.

    ``more`` is the number of open blockers a ``+K more`` line or a
    count-only line stands for.
    """

    ref: IssueRef | None = None
    more: int = 0


def issue_ref_text(key: IssueKey) -> str:
    """Return ``#N (owner/repo)``."""
    return f"#{key[1]} ({key[0]})"


def short_ref(key: IssueKey, other: IssueKey) -> str:
    """Return ``#N`` for an issue of ``key``'s repo, else ``#N (owner/repo)``."""
    return f"#{other[1]}" if other[0] == key[0] else issue_ref_text(other)


def blocker_refs(key: IssueKey, reasons: Sequence[HoldReason]) -> tuple[str, ...]:
    """Return the short reference of every known open blocker among ``reasons``."""
    return tuple(
        short_ref(key, reason.ref.key)
        for reason in reasons
        if isinstance(reason, BlockerHold) and reason.ref is not None
    )


def only_blocker_holds(reasons: Sequence[HoldReason]) -> bool:
    """Return whether every hold reason is an open blocker; true for no reasons."""
    return all(isinstance(reason, BlockerHold) for reason in reasons)


def blocker_holds(count: int, blockers: Sequence[IssueKey]) -> list[BlockerHold]:
    """Return one reason per known open blocker, plus ``+K more`` for the rest.

    Without known blockers the count alone is the reason (``blocked by N``,
    ``more=N``).
    """
    if not blockers:
        return [BlockerHold(f"blocked by {count}", more=count)]
    holds = [
        BlockerHold(f"blocked by {issue_ref_text(key)}", ref=IssueRef(key, "open"))
        for key in blockers
    ]
    if len(blockers) < count:
        more = count - len(blockers)
        holds.append(BlockerHold(f"+{more} more", more=more))
    return holds


def _why(reason: HoldReason) -> str:
    """Return the why-line of one hold reason."""
    if isinstance(reason, LabelHold) and reason.description:
        return f"held: {reason.text} — {reason.description}"
    return f"held: {reason.text}"


class HoldContributor:
    """Sets ``hold_reasons``, ``held`` and the hold / dependency why-lines."""

    name = "hold"
    order = 150

    def contribute(self, facts: RowFacts, ctx: AssessContext, draft: RowDraft) -> None:
        """Collect the label and blocker reasons; an epic label on a parent is no hold."""
        issue = facts.issue.value
        if issue is None:
            return
        key = facts.key
        open_count = issue.get("blocked_by_open")
        reasons: list[HoldReason] = []
        for name in ignore_reasons(
            issue["labels"], has_open_blocker(issue), ctx.labels.ignore_labels
        ):
            if name == BLOCKED_BY_DEPENDENCY:
                reasons.extend(
                    blocker_holds(open_count or 0, ctx.links.open_blockers.get(key, ()))
                )
                continue
            spec = ctx.labels.ignore_specs.get(name.lower())
            if spec is not None and spec.epic and key in ctx.links.is_parent:
                continue
            reasons.append(
                LabelHold(
                    name,
                    spec.color if spec is not None else "",
                    spec.description if spec is not None else "",
                )
            )
        draft.hold_reasons.extend(reasons)
        draft.held = bool(draft.hold_reasons)
        draft.why.extend(_why(reason) for reason in reasons)
        if open_count is None:
            draft.why.append("dependencies unknown")
        if blocked := ctx.links.blocking.get(key, ()):
            draft.why.append("blocks " + ", ".join(issue_ref_text(k) for k in blocked))
