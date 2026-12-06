"""Row selectors: which cached issues become rows of a scope."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from mcp_coder.mcp_workspace_github import IssueData

from ..model import AssessContext, IssueKey, RowFacts, Scope

SelectFn = Callable[
    [
        Mapping[IssueKey, IssueData],
        Mapping[IssueKey, RowFacts],
        Mapping[str, frozenset[IssueKey]],
        AssessContext,
    ],
    set[IssueKey],
]


@dataclass(frozen=True)
class RowSelector:
    """Picks row keys; ``select`` gets every earlier selector's picks by name."""

    name: str
    order: int
    scopes: frozenset[Scope]
    select: SelectFn


def run_selectors(
    selectors: Sequence[RowSelector],
    scope: Scope,
    issues: Mapping[IssueKey, IssueData],
    facts: Mapping[IssueKey, RowFacts],
    ctx: AssessContext,
) -> dict[IssueKey, tuple[str, ...]]:
    """Run the selectors whose scopes contain ``scope``, in ``order``.

    Each selector gets the earlier selectors' picks by name, in run order. A
    key without cached ``IssueData`` is dropped: it never becomes a row.

    Returns:
        Every picked key mapped to the names of the selectors that picked it,
        in run order.
    """
    picked: dict[str, frozenset[IssueKey]] = {}
    by_key: dict[IssueKey, list[str]] = {}
    runnable = sorted(
        (s for s in selectors if scope in s.scopes), key=lambda s: s.order
    )
    for selector in runnable:
        keys = frozenset(
            key
            for key in selector.select(issues, facts, dict(picked), ctx)
            if key in issues
        )
        picked[selector.name] = keys
        for key in keys:
            by_key.setdefault(key, []).append(selector.name)
    return {key: tuple(names) for key, names in by_key.items()}
