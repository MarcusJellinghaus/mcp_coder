"""Work-group members in sub-issue display order.

Shared by the dependency chart and the issue tree (#1818), so both nest a
work group the same way. Reads ``LinkIndex`` (``epics``, ``is_parent``,
``work_order``) only, never ``GroupNode``.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from mcp_coder.mcp_workspace_github import IssueData

from .model import IssueKey, LinkIndex


@dataclass(frozen=True)
class NestedMember:
    """One work-group member in sub-issue display order."""

    key: IssueKey
    depth: int
    """0 for a member without a parent in the group."""
    parent: IssueKey | None
    """The member's parent inside the group; ``None`` at depth 0."""


def _chosen_parents(
    members: Sequence[IssueKey],
    links: LinkIndex,
    issues: Mapping[IssueKey, IssueData],
) -> dict[IssueKey, IssueKey]:
    """Return each nested member's one parent inside the group.

    A child listed under several member parents takes the one its ``parent``
    field names (repo compared case-insensitively), else the smallest key.
    """
    member_set = frozenset(members)
    parents = sorted(key for key in member_set if key in links.is_parent)
    candidates: dict[IssueKey, list[IssueKey]] = {}
    for parent in parents:
        for child in links.epics.get(parent, ()):
            if child in member_set and child != parent:
                candidates.setdefault(child, [])
                if parent not in candidates[child]:
                    candidates[child].append(parent)
    chosen: dict[IssueKey, IssueKey] = {}
    for child, options in candidates.items():
        field = issues[child].get("parent") if child in issues else None
        named = [
            option
            for option in options
            if field
            and option[0].casefold() == str(field["repo"]).casefold()
            and option[1] == field["number"]
        ]
        chosen[child] = named[0] if named else min(options)
    return chosen


def nest_group(
    members: Sequence[IssueKey],
    links: LinkIndex,
    issues: Mapping[IssueKey, IssueData],
) -> list[NestedMember]:
    """Return every member once: parent before its children, each level by work order.

    A member's rank is the smallest work-order position over itself and its
    descendants (``math.inf`` when none); siblings and roots sort by
    ``(rank, key)``. Members only reachable through a parent loop are walked
    afterwards as extra roots, in the same order.
    """
    chosen = _chosen_parents(members, links, issues)
    children: dict[IssueKey, list[IssueKey]] = {}
    for child in members:
        if child in chosen:
            children.setdefault(chosen[child], []).append(child)

    ranks: dict[IssueKey, float] = {}
    ranking: set[IssueKey] = set()

    def rank(key: IssueKey) -> float:
        if key in ranks:
            return ranks[key]
        if key in ranking:
            return math.inf
        ranking.add(key)
        order = links.work_order.get(key)
        best = float(order.position) if order is not None else math.inf
        for child in children.get(key, ()):
            best = min(best, rank(child))
        ranking.discard(key)
        ranks[key] = best
        return best

    def by_rank(key: IssueKey) -> tuple[float, IssueKey]:
        return rank(key), key

    nested: list[NestedMember] = []
    visited: set[IssueKey] = set()

    def walk(key: IssueKey, depth: int, parent: IssueKey | None) -> None:
        if key in visited:
            return
        visited.add(key)
        nested.append(NestedMember(key, depth, parent))
        for child in sorted(children.get(key, ()), key=by_rank):
            walk(child, depth + 1, key)

    for root in sorted((key for key in members if key not in chosen), key=by_rank):
        walk(root, 0, None)
    for root in sorted((key for key in members if key not in visited), key=by_rank):
        walk(root, 0, None)
    return nested
