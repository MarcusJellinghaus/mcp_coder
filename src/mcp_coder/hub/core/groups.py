"""Grouping stage: turns the filtered rows into a tree of ``GroupNode``s."""

from __future__ import annotations

import dataclasses
import math
from collections.abc import Iterator, Mapping, Sequence
from collections.abc import Set as AbstractSet
from typing import Protocol

from mcp_coder.mcp_workspace_github import IssueData

from .assess.epic import progress_text
from .assess.status import LABELS
from .model import Attention, GroupKey, GroupNode, IssueKey, LinkIndex, RowView
from .nesting import nest_group
from .notify import needs_attention
from .rows.extra_labels import EXTRA_LABELS
from .rows.favourites import FAVOURITE_SELECTORS, is_favourite

FAVOURITES_KEY: GroupKey = ("", 0)
"""Sentinel key of the label-only Pinned & starred group; no issue has number 0."""
FAVOURITES_LABEL = "Pinned & starred"

LABEL_GROUP_PREFIX = "label:"
"""Key prefix of the label groups; their key is ``(f"label:{name.casefold()}", 0)``."""

PR_GROUP_KEY: GroupKey = ("", -1)
"""Sentinel key of the label-only Pull requests without issue group; no issue has number -1."""
PR_GROUP_LABEL = "Pull requests without issue"

ATTENTION_LINES_MAX = 10
"""Attention lines a header tooltip lists before ``…and K more``."""


def leaf(row: RowView) -> GroupNode:
    """Return the node of ``row`` without children, keyed and labelled by the row."""
    return GroupNode(key=row.key, label=row.title, row=row, children=[], summary=None)


def iter_rows(node: GroupNode) -> Iterator[RowView]:
    """Yield the rows below ``node`` in pre-order; ``node.row`` itself is left out."""
    for child in node.children:
        if child.row is not None:
            yield child.row
        yield from iter_rows(child)


class Grouper(Protocol):
    """Builds the row tree; gets the snapshot issues to title non-row groups."""

    def group(
        self,
        rows: Sequence[RowView],
        links: LinkIndex,
        issues: Mapping[IssueKey, IssueData],
    ) -> list[GroupNode]:
        """Return the top-level nodes, keys stable across snapshots."""


class FlatGrouper:
    """Every row is a top-level node without children."""

    def group(
        self,
        rows: Sequence[RowView],
        links: LinkIndex,
        issues: Mapping[IssueKey, IssueData],
    ) -> list[GroupNode]:
        """Return one node per row, keyed by the row's issue key, same order."""
        del links, issues
        return [leaf(row) for row in rows]


class WorkGroupGrouper:
    """Maps the rows onto the LinkIndex components, nested by sub-issue parent.

    Group membership comes from ``links.components`` for open issues and
    from ``links.closed_groups`` for closed rows; closed issues that are not
    rows never become members. Inside a group every
    member sits under its parent from ``nest_group`` (sub-issue edges only,
    blocked-by never nests). A parent that is not a row but has rows below
    becomes a label-only node ``#N <title>``. Siblings at every level are
    ordered startable first: by the best work-order position of the shown
    rows in their subtree, then by the best priority index (``rows`` arrive
    sorted by priority). Groups keep the order of their best row. Filters ran
    before, so a group with no rows produces no node.
    """

    def group(
        self,
        rows: Sequence[RowView],
        links: LinkIndex,
        issues: Mapping[IssueKey, IssueData],
    ) -> list[GroupNode]:
        """Return one node per work group with rows, keyed by its ``GroupKey``.

        If the header is at the top of the nested tree, it heads the node and
        the group's other top-level members join its children; otherwise the
        node is label-only with the top-level members as children. A row
        alone in its group or outside the graph is a node without children.
        """
        members_of: dict[GroupKey, list[IssueKey]] = {}
        for key, group_key in links.components.items():
            members_of.setdefault(group_key, []).append(key)
        for row in rows:
            closed_group = links.closed_groups.get(row.key)
            if closed_group is not None:
                members_of.setdefault(closed_group, []).append(row.key)
        by_group: dict[GroupKey, None] = {}
        for row in rows:
            row_group = links.components.get(row.key)
            if row_group is None:
                row_group = links.closed_groups.get(row.key)
            if row_group is None:
                row_group = row.key
            by_group.setdefault(row_group, None)
        tree = _TreeBuilder(
            links=links,
            issues=issues,
            rows_by_key={row.key: row for row in rows},
            prio={row.key: index for index, row in enumerate(rows)},
        )
        return [
            tree.group_node(group_key, members_of.get(group_key, [group_key]))
            for group_key in by_group
        ]


@dataclasses.dataclass(frozen=True)
class _TreeBuilder:
    """Builds the nested node of one work group from its members."""

    links: LinkIndex
    issues: Mapping[IssueKey, IssueData]
    rows_by_key: Mapping[IssueKey, RowView]
    prio: Mapping[IssueKey, int]

    def group_node(self, group_key: GroupKey, members: Sequence[IssueKey]) -> GroupNode:
        """Return the top-level node of the group ``group_key``; it has at least one row."""
        kids_of: dict[IssueKey, list[IssueKey]] = {}
        roots: list[IssueKey] = []
        for member in nest_group(members, self.links, self.issues):
            if member.parent is None:
                roots.append(member.key)
            else:
                kids_of.setdefault(member.parent, []).append(member.key)
        built = [
            node for node in (self._build(root, kids_of) for root in roots) if node
        ]
        header = self.links.headers.get(group_key, group_key)
        summary = _summary(self.links, header)
        head = next((node for node in built if node.key == header), None)
        others = [node for node in built if node is not head]
        if head is not None and not head.children and not others:
            return dataclasses.replace(head, key=group_key, summary=summary)
        if head is not None:
            return dataclasses.replace(
                head,
                key=group_key,
                label=_label(header, self.issues),
                children=self._sorted([*head.children, *others]),
                summary=summary,
            )
        return GroupNode(
            key=group_key,
            label=_label(header, self.issues),
            row=None,
            children=self._sorted(built),
            summary=summary,
        )

    def _build(
        self, key: IssueKey, kids_of: Mapping[IssueKey, Sequence[IssueKey]]
    ) -> GroupNode | None:
        """Return the node of ``key`` with its subtree; ``None`` without rows in it."""
        kids = [
            node
            for node in (self._build(kid, kids_of) for kid in kids_of.get(key, ()))
            if node is not None
        ]
        row = self.rows_by_key.get(key)
        if not kids:
            return None if row is None else leaf(row)
        return GroupNode(
            key=key,
            label=_label(key, self.issues),
            row=row,
            children=self._sorted(kids),
            summary=_summary(self.links, key),
        )

    def _sorted(self, nodes: Sequence[GroupNode]) -> list[GroupNode]:
        """Return ``nodes`` startable first (see ``_rank``)."""
        return sorted(nodes, key=lambda node: _rank(node, self.links, self.prio))


def _rank(
    node: GroupNode, links: LinkIndex, prio: Mapping[IssueKey, int]
) -> tuple[float, int]:
    """Return ``(best work-order position, best priority index)`` of the node's shown rows.

    Counts ``node.row`` and every row below it; ``math.inf`` without a
    position, ``len(prio)`` without a row.
    """
    shown = list(iter_rows(node))
    if node.row is not None:
        shown.append(node.row)
    positions = [
        links.work_order[row.key].position
        for row in shown
        if row.key in links.work_order
    ]
    return (
        float(min(positions, default=math.inf)),
        min((prio.get(row.key, len(prio)) for row in shown), default=len(prio)),
    )


def _summary(links: LinkIndex, key: IssueKey | None) -> str | None:
    """Return the epic's ``(done/total)``, ``None`` when ``key`` has no progress."""
    if key is None or key not in links.progress:
        return None
    done, total = links.progress[key]
    return progress_text(done, total)


def _label(header: IssueKey | None, issues: Mapping[IssueKey, IssueData]) -> str:
    """Return the ``#N <title>`` label of a node with children, else ``linked issues``.

    Used for every node with children at any depth, with or without its own
    row, and for label-only nodes; ``None`` (no header) gives ``linked issues``.
    """
    if header is None:
        return "linked issues"
    issue = issues.get(header)
    if issue is None:
        return f"#{header[1]}"
    return f"#{header[1]} {issue['title']}"


def append_pr_group(
    nodes: Sequence[GroupNode], rows: Sequence[RowView]
) -> list[GroupNode]:
    """Return ``nodes`` plus a label-only PR group holding the ``kind == "pr"`` rows (none → unchanged).

    The PR rows keep the order of ``rows``.
    """
    pr_rows = [row for row in rows if row.kind == "pr"]
    if not pr_rows:
        return list(nodes)
    group = GroupNode(
        key=PR_GROUP_KEY,
        label=PR_GROUP_LABEL,
        row=None,
        children=[leaf(row) for row in pr_rows],
        summary=None,
    )
    return [*nodes, group]


def lift_favourites(
    nodes: Sequence[GroupNode], rows: Sequence[RowView]
) -> list[GroupNode]:
    """Move the pinned and starred rows into a Pinned & starred group placed first.

    Runs after any grouper. A node at any depth that keeps rows below but
    loses its own row becomes label-only; a node left without rows is
    dropped. The group's children are leaves in the order of ``rows``.

    Returns:
        ``nodes`` unchanged without a pinned or starred row; otherwise the
        Pinned & starred group followed by the remaining nodes.
    """
    favourites = [row for row in rows if is_favourite(row)]
    if not favourites:
        return list(nodes)
    out = _remove_rows(nodes, {row.key for row in favourites})
    favourites_group = GroupNode(
        key=FAVOURITES_KEY,
        label=FAVOURITES_LABEL,
        row=None,
        children=[leaf(row) for row in favourites],
        summary=None,
    )
    return [favourites_group, *out]


def is_pinned_group(key: GroupKey) -> bool:
    """Return whether ``key`` is the Favourites group or a label group (kept first under any sort)."""
    return key == FAVOURITES_KEY or (
        key[1] == 0 and key[0].startswith(LABEL_GROUP_PREFIX)
    )


def _remove_rows(
    nodes: Sequence[GroupNode], keys: AbstractSet[IssueKey]
) -> list[GroupNode]:
    """Remove the rows of ``keys`` from ``nodes`` at every depth.

    Returns:
        The nodes in order; a node losing its row but keeping children
        becomes label-only, a node left with neither is dropped, an untouched
        node (no removed row in its subtree) is returned as is.
    """
    out: list[GroupNode] = []
    for node in nodes:
        children = _remove_rows(node.children, keys)
        row = None if node.row is not None and node.row.key in keys else node.row
        unchanged = len(children) == len(node.children) and all(
            new is old for new, old in zip(children, node.children, strict=True)
        )
        if row is node.row and unchanged:
            out.append(node)
        elif row is not None or children:
            out.append(dataclasses.replace(node, row=row, children=children))
    return out


def lift_label_groups(
    nodes: Sequence[GroupNode],
    rows: Sequence[RowView],
    labels: Sequence[str],
    favourites_lifted: bool,
) -> list[GroupNode]:
    """Move the label-only rows into one "Label: <name>" group per chosen label.

    Label-only: ``extra_labels`` picked the row and no other selector did;
    with ``favourites_lifted`` False (Show favourites off) favourite selectors
    may have picked it too, so such a favourite is not left as a loose node.
    A row goes into the group of the first label of ``labels`` it carries
    (compared casefolded); a row carrying none stays in place. Groups follow
    ``labels`` order, children the order of ``rows``.

    Returns:
        ``nodes`` unchanged when nothing moves; otherwise the label groups
        placed right after a leading Favourites group (first without one).
    """
    others_ok: frozenset[str] = (
        frozenset() if favourites_lifted else FAVOURITE_SELECTORS
    )
    buckets: dict[str, tuple[str, list[RowView]]] = {}
    for label in labels:
        buckets.setdefault(label.casefold(), (label, []))
    for row in rows:
        if EXTRA_LABELS not in row.selected_by:
            continue
        if not set(row.selected_by) - {EXTRA_LABELS} <= others_ok:
            continue
        have = {label.casefold() for label in row.cells.get(LABELS) or ()}
        first = next((folded for folded in buckets if folded in have), None)
        if first is not None:
            buckets[first][1].append(row)
    groups = [
        GroupNode(
            key=(f"{LABEL_GROUP_PREFIX}{folded}", 0),
            label=f"Label: {name}",
            row=None,
            children=[leaf(row) for row in members],
            summary=None,
        )
        for folded, (name, members) in buckets.items()
        if members
    ]
    if not groups:
        return list(nodes)
    keys = {
        child.row.key
        for group in groups
        for child in group.children
        if child.row is not None
    }
    rest = _remove_rows(nodes, keys)
    at = 1 if rest and rest[0].key == FAVOURITES_KEY else 0
    return [*rest[:at], *groups, *rest[at:]]


def _attention_line(row: RowView) -> str:
    """Return ``<repo>#<n> <title>``, plus `` — <reasons>`` when the row has reasons."""
    text = f"{row.key[0].split('/')[-1]}#{row.key[1]} {row.title}"
    if row.attention_reasons:
        return f"{text} — {'; '.join(row.attention_reasons)}"
    return text


def with_header_attention(nodes: Sequence[GroupNode]) -> list[GroupNode]:
    """Return ``nodes`` with each node's attention taken from its descendant rows.

    Runs last in grouping, after the Pinned & starred lift, on every node
    with children at any depth. Only the rows below count, never the node's
    own row; context rows count for neither the level nor the lines. A node
    without children is returned unchanged.
    """
    out: list[GroupNode] = []
    for node in nodes:
        if not node.children:
            out.append(node)
            continue
        children = with_header_attention(node.children)
        rows = list(iter_rows(node))
        level = max(
            (row.attention for row in rows if not row.context),
            default=Attention.NONE,
        )
        lines = tuple(_attention_line(row) for row in rows if needs_attention(row))
        out.append(
            dataclasses.replace(
                node, children=children, attention=level, attention_lines=lines
            )
        )
    return out


def header_text(node: GroupNode) -> str:
    """Return ``<label> [summary] — <rows>[ · <k> need attention]``.

    ``<rows>`` counts all descendant rows, context rows included; ``k`` is the
    number of attention lines.
    """
    base = f"{node.label} {node.summary}" if node.summary else node.label
    text = f"{base} — {sum(1 for _ in iter_rows(node))}"
    count = len(node.attention_lines)
    return f"{text} · {count} need attention" if count else text


def attention_lines_text(node: GroupNode) -> str | None:
    """Return up to ``ATTENTION_LINES_MAX`` attention lines, ``…and K more`` after a capped list.

    Returns:
        The lines joined by newlines; ``None`` without lines.
    """
    lines = list(node.attention_lines[:ATTENTION_LINES_MAX])
    extra = len(node.attention_lines) - ATTENTION_LINES_MAX
    if extra > 0:
        lines.append(f"…and {extra} more")
    return "\n".join(lines) or None


def header_tooltip(node: GroupNode) -> str | None:
    """Return the summary, then the ``attention_lines_text`` of the node.

    Returns:
        The parts joined by newlines; ``None`` without summary and lines.
    """
    parts = [node.summary, attention_lines_text(node)]
    return "\n".join(part for part in parts if part) or None


GROUPER: Grouper = WorkGroupGrouper()
