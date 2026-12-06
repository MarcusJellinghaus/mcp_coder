"""Row selectors: which cached issues become rows of a scope."""

from __future__ import annotations

from collections.abc import Callable, Mapping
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
