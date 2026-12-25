"""Link index builders: cross-row facts computed once per publish."""

from __future__ import annotations

import dataclasses
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from mcp_coder.config.label_config import LabelCatalogue, status_labels
from mcp_coder.mcp_workspace_github import IssueData
from mcp_coder.workflow_utils.issue_helpers import has_open_blocker, ignore_reasons

from .links_work_order import build_work_order
from .model import GroupKey, IssueKey, LinkIndex
from .repos import RepoRegistry

LinkIndexBuilder = Callable[
    [LinkIndex, Mapping[IssueKey, IssueData], LabelCatalogue, RepoRegistry],
    LinkIndex,
]

Edge = tuple[IssueKey, IssueKey]


@dataclass(frozen=True)
class IssueRef:
    """A linked issue: canonical key (raw spelling outside the registry) and resolved state."""

    key: IssueKey
    state: str


def ref_key(registry: RepoRegistry, full_name: str, number: int) -> IssueKey:
    """Return the issue key in the registry's spelling; the raw one outside it."""
    return registry.canonical_key(full_name, number) or (full_name, number)


def resolve_ref(
    ref: Mapping[str, Any],
    issues: Mapping[IssueKey, IssueData],
    registry: RepoRegistry,
) -> IssueRef:
    """Return the ref as ``IssueRef``; a cached issue's state wins over the ref's."""
    key = ref_key(registry, ref["repo_full_name"], ref["number"])
    cached = issues.get(key)
    return IssueRef(key, cached["state"] if cached is not None else ref["state"])


class _UnionFind:
    """Disjoint sets over issue keys."""

    def __init__(self, items: Iterable[IssueKey]) -> None:
        self._parent: dict[IssueKey, IssueKey] = {item: item for item in items}

    def find(self, item: IssueKey) -> IssueKey:
        """Return the set's representative, compressing the path."""
        root = item
        while self._parent[root] != root:
            root = self._parent[root]
        while self._parent[item] != root:
            self._parent[item], item = root, self._parent[item]
        return root

    def union(self, first: IssueKey, second: IssueKey) -> None:
        """Join the sets of both items."""
        first_root, second_root = self.find(first), self.find(second)
        if first_root != second_root:
            self._parent[first_root] = second_root


def _parent_key(issue: IssueData, registry: RepoRegistry) -> IssueKey | None:
    """Return the issue's ``parent`` in the registry's spelling; ``None`` without one."""
    parent = issue.get("parent")
    if not parent:
        return None
    return ref_key(registry, parent["repo"], parent["number"])


def _children(
    issues: Mapping[IssueKey, IssueData],
    open_keys: Sequence[IssueKey],
    parent_of: Mapping[IssueKey, IssueKey],
    registry: RepoRegistry,
) -> dict[IssueKey, list[IssueRef]]:
    """Return each open issue's children.

    Sub-issue refs come first, then cached issues of any state whose
    ``parent`` names the issue (``parent_of``): the refs lag behind a fresh
    link.
    """
    by_parent: dict[IssueKey, list[IssueKey]] = {}
    for key, parent_key in parent_of.items():
        by_parent.setdefault(parent_key, []).append(key)
    children: dict[IssueKey, list[IssueRef]] = {}
    for node in open_keys:
        refs = [
            resolve_ref(ref, issues, registry)
            for ref in issues[node].get("sub_issues") or []
        ]
        listed = {ref.key for ref in refs}
        for key in by_parent.get(node, ()):
            if key not in listed:
                refs.append(IssueRef(key, issues[key]["state"]))
                listed.add(key)
        children[node] = refs
    return children


def _block_edges(
    issues: Mapping[IssueKey, IssueData],
    open_keys: Sequence[IssueKey],
    registry: RepoRegistry,
) -> list[Edge]:
    """Return ``(blocker, blocked)`` edges between open cached issues."""
    nodes = frozenset(open_keys)
    edges: list[Edge] = []
    for key in open_keys:
        for ref in issues[key].get("blocked_by") or []:
            blocker = ref_key(registry, ref["repo_full_name"], ref["number"])
            if blocker in nodes:
                edges.append((blocker, key))
    return edges


def _header(
    members: Sequence[IssueKey],
    epics_in: Sequence[IssueKey],
    parent_edges: Sequence[Edge],
    block_edges: Sequence[Edge],
) -> IssueKey | None:
    """Return the group's header issue; ``None`` for several chain heads or a cycle."""
    if epics_in:
        has_parent = {child for _, child in parent_edges}
        roots = [epic for epic in epics_in if epic not in has_parent]
        return min(roots) if roots else None
    if len(members) == 1:
        return members[0]
    blocked = {key for _, key in block_edges}
    heads = {blocker for blocker, _ in block_edges if blocker not in blocked}
    return next(iter(heads)) if len(heads) == 1 else None


def _groups(
    open_keys: Sequence[IssueKey],
    is_parent: frozenset[IssueKey],
    parent_edges: Sequence[Edge],
    block_edges: Sequence[Edge],
) -> tuple[dict[IssueKey, GroupKey], dict[GroupKey, IssueKey | None]]:
    """Return ``(components, headers)`` of the connected open issues.

    A group's key is its one epic, else its smallest member, so it stays the
    same while the membership does.
    """
    sets = _UnionFind(open_keys)
    for first, second in (*parent_edges, *block_edges):
        sets.union(first, second)
    members_of: dict[IssueKey, list[IssueKey]] = {}
    for key in open_keys:
        members_of.setdefault(sets.find(key), []).append(key)
    edges_of: dict[IssueKey, tuple[list[Edge], list[Edge]]] = {
        root: ([], []) for root in members_of
    }
    for edge in parent_edges:
        edges_of[sets.find(edge[0])][0].append(edge)
    for edge in block_edges:
        edges_of[sets.find(edge[0])][1].append(edge)
    components: dict[IssueKey, GroupKey] = {}
    headers: dict[GroupKey, IssueKey | None] = {}
    for root, members in members_of.items():
        epics_in = [key for key in members if key in is_parent]
        group_key = epics_in[0] if len(epics_in) == 1 else min(members)
        headers[group_key] = _header(members, epics_in, *edges_of[root])
        for key in members:
            components[key] = group_key
    return components, headers


def _blockers(
    issues: Mapping[IssueKey, IssueData],
    open_keys: Sequence[IssueKey],
    registry: RepoRegistry,
) -> tuple[dict[IssueKey, tuple[IssueKey, ...]], dict[IssueKey, tuple[IssueKey, ...]]]:
    """Return ``(open_blockers, blocking)``, both in ref order.

    Only open cached issues are blocked; a blocker counts when its resolved
    state is open, cached or not.
    """
    open_blockers: dict[IssueKey, list[IssueKey]] = {}
    blocking: dict[IssueKey, list[IssueKey]] = {}
    for key in open_keys:
        for raw in issues[key].get("blocked_by") or []:
            blocker = resolve_ref(raw, issues, registry)
            if blocker.state == "open":
                open_blockers.setdefault(key, []).append(blocker.key)
                blocking.setdefault(blocker.key, []).append(key)
    return (
        {key: tuple(keys) for key, keys in open_blockers.items()},
        {key: tuple(keys) for key, keys in blocking.items()},
    )


def _closed_links(
    issues: Mapping[IssueKey, IssueData],
    open_keys: Sequence[IssueKey],
    nodes: frozenset[IssueKey],
    registry: RepoRegistry,
) -> dict[IssueKey, IssueKey]:
    """Return each closed cached issue's smallest open cached issue linked by blocked-by, either direction."""
    linked: dict[IssueKey, IssueKey] = {}

    def link(closed: IssueKey, open_key: IssueKey) -> None:
        current = linked.get(closed)
        linked[closed] = open_key if current is None else min(current, open_key)

    for key in open_keys:
        for ref in issues[key].get("blocked_by") or []:
            other = ref_key(registry, ref["repo_full_name"], ref["number"])
            if other in issues and other not in nodes:
                link(other, key)
    for key, issue in issues.items():
        if key in nodes:
            continue
        for ref in issue.get("blocked_by") or []:
            other = ref_key(registry, ref["repo_full_name"], ref["number"])
            if other in nodes:
                link(key, other)
    return linked


def _loop_members(
    issues: Mapping[IssueKey, IssueData],
    parent_of: Mapping[IssueKey, IssueKey],
) -> frozenset[IssueKey]:
    """Return the cached issues on a ``parent`` loop, open or closed.

    Each issue is followed once: a walk stops at a missing or uncached parent
    or at an issue visited earlier, so the pass is linear and the result does
    not depend on issue order.
    """
    members: set[IssueKey] = set()
    visited: set[IssueKey] = set()
    for start in issues:
        if start in visited:
            continue
        position: dict[IssueKey, int] = {}
        path: list[IssueKey] = []
        key: IssueKey | None = start
        while key is not None and key in issues and key not in visited:
            visited.add(key)
            position[key] = len(path)
            path.append(key)
            key = parent_of.get(key)
        if key is not None and key in position:
            members.update(path[position[key] :])
    return frozenset(members)


def _closed_groups(
    issues: Mapping[IssueKey, IssueData],
    nodes: frozenset[IssueKey],
    components: Mapping[IssueKey, GroupKey],
    parent_of: Mapping[IssueKey, IssueKey],
    linked: Mapping[IssueKey, IssueKey],
) -> dict[IssueKey, GroupKey]:
    """Return the group of every closed cached issue.

    The first matching rule wins: (1) an open cached parent gives its work
    group; (2) a closed cached parent gives the group it resolves to; (3) a
    direct blocked-by link to an open cached issue gives that issue's group
    (``linked``); (4) otherwise the issue's own key. An issue that is itself a
    cached issue's parent skips rule 3. An uncached parent skips rules 1 and 2.
    """
    parents = frozenset(parent_of.values())
    loops = _loop_members(issues, parent_of)

    def fallback(key: IssueKey) -> GroupKey:
        if key in parents:
            return key
        if key in linked:
            return components[linked[key]]
        return key

    resolved: dict[IssueKey, GroupKey] = {}

    def resolve(start: IssueKey) -> GroupKey:
        # A loop member skips rules 1 and 2 and, being a parent, rule 3, so it
        # keeps its own key. An issue hanging off a loop takes the group of
        # the first loop member it reaches (its own key when closed, its work
        # group when open), so a walk ends at the latest when it enters a loop
        # and needs no ``seen`` set. Every closed issue on a walk resolves to
        # the walk's result, so all of them are stored in ``resolved`` and a
        # later walk stops at the first stored ancestor: each issue is walked
        # once.
        if start in loops:
            return fallback(start)
        path: list[IssueKey] = []
        key = start
        while True:
            if key in resolved:
                group = resolved[key]
                break
            path.append(key)
            parent = parent_of.get(key)
            if parent is None or parent not in issues:
                group = fallback(key)
                break
            if parent in loops and parent not in nodes:
                group = parent
                break
            if parent in nodes:
                group = components[parent]
                break
            key = parent
        for walked in path:
            resolved[walked] = group
        return group

    return {key: resolve(key) for key in issues if key not in nodes}


def _not_started(issue: IssueData, catalogue: LabelCatalogue) -> bool:
    """Return whether the issue has no status label or only the default one."""
    labels = status_labels(issue["labels"])
    return not labels or labels == [catalogue.default_status]


def _label_held(issue: IssueData, catalogue: LabelCatalogue) -> bool:
    """Return whether the issue carries an ignore label."""
    return bool(ignore_reasons(issue["labels"], False, catalogue))


def build_work_groups(
    links: LinkIndex,
    issues: Mapping[IssueKey, IssueData],
    catalogue: LabelCatalogue,
    registry: RepoRegistry,
) -> LinkIndex:
    """Fill epics, progress, work groups, headers, blockers and what to pick next.

    Nodes are the open cached issues; parent -> child and blocker -> blocked
    edges join nodes. Closed cached issues resolve the state of refs and get
    a group in ``closed_groups``, by the first matching rule: an open parent's
    work group, a closed parent's resolved group, the group of an open issue
    linked by blocked-by, else their own key.

    An issue is ready when it is open, not started and has no open blocker by
    the ``blocked_by_open`` count. ``next_to_pick`` holds the ready issues
    that are neither label-held nor parents; ``next_in_epic`` those of them
    that are children of open epics, so it is a subset of ``next_to_pick``.

    Returns:
        ``links`` with every field replaced.
    """
    open_keys = [key for key, issue in issues.items() if issue["state"] == "open"]
    nodes = frozenset(open_keys)
    parent_of = {
        key: parent
        for key, issue in issues.items()
        if (parent := _parent_key(issue, registry)) is not None
    }
    children = _children(issues, open_keys, parent_of, registry)
    is_parent = frozenset(
        key
        for key in open_keys
        if children[key] or (issues[key].get("sub_issues_total") or 0) > 0
    )
    parent_edges = [
        (key, child.key)
        for key in open_keys
        for child in children[key]
        if child.key in nodes
    ]
    components, headers = _groups(
        open_keys, is_parent, parent_edges, _block_edges(issues, open_keys, registry)
    )
    closed_groups = _closed_groups(
        issues,
        nodes,
        components,
        parent_of,
        _closed_links(issues, open_keys, nodes, registry),
    )
    open_blockers, blocking = _blockers(issues, open_keys, registry)
    next_to_pick = (
        frozenset(
            key
            for key in open_keys
            if _not_started(issues[key], catalogue)
            and not has_open_blocker(issues[key])
            and not _label_held(issues[key], catalogue)
        )
        - is_parent
    )
    return dataclasses.replace(
        links,
        blocking=blocking,
        open_blockers=open_blockers,
        next_in_epic=frozenset(
            ref.key
            for key in is_parent
            for ref in children[key]
            if ref.key in next_to_pick
        ),
        next_to_pick=next_to_pick,
        epics={key: tuple(ref.key for ref in children[key]) for key in is_parent},
        is_parent=is_parent,
        progress={
            key: (sum(ref.state == "closed" for ref in refs), len(refs))
            for key in is_parent
            if (refs := children[key])
        },
        components=components,
        headers=headers,
        closed_groups=closed_groups,
    )


LINK_INDEX_BUILDERS: list[LinkIndexBuilder] = [build_work_groups, build_work_order]


def build_links(
    builders: Sequence[LinkIndexBuilder],
    issues: Mapping[IssueKey, IssueData],
    catalogue: LabelCatalogue,
    registry: RepoRegistry,
) -> LinkIndex:
    """Chain the builders in order, starting from an empty ``LinkIndex``.

    Returns:
        The last builder's index; an empty ``LinkIndex`` without builders.
    """
    links = LinkIndex()
    for builder in builders:
        links = builder(links, issues, catalogue, registry)
    return links
