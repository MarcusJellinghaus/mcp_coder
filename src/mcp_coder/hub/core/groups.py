"""Grouping stage: turns the filtered rows into one level of ``GroupNode``s."""

from __future__ import annotations

import dataclasses
from collections.abc import Mapping, Sequence
from collections.abc import Set as AbstractSet
from typing import Protocol

from mcp_coder.mcp_workspace_github import IssueData

from .assess.status import LABELS
from .model import Attention, GroupKey, GroupNode, IssueKey, LinkIndex, RowView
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
        return [
            GroupNode(key=row.key, label=row.title, row=row, children=[], summary=None)
            for row in rows
        ]


class WorkGroupGrouper:
    """Maps the rows onto the LinkIndex components; header first, groups by best member.

    The rows arrive sorted by priority, so each group's first row is its best
    member: groups keep that order and members keep theirs without a sort.
    Filters ran before, so a group with no rows produces no node.
    """

    def group(
        self,
        rows: Sequence[RowView],
        links: LinkIndex,
        issues: Mapping[IssueKey, IssueData],
    ) -> list[GroupNode]:
        """Return one node per work group with rows, keyed by its ``GroupKey``.

        The header row heads the node; without a header row the node is a
        label-only node with every member row as a child. A row outside the
        graph or alone in its group is a plain node without children.
        """
        by_group: dict[GroupKey, list[RowView]] = {}
        for row in rows:
            by_group.setdefault(links.components.get(row.key, row.key), []).append(row)
        nodes: list[GroupNode] = []
        for group_key, members in by_group.items():
            header = links.headers.get(group_key, group_key)
            head = next((row for row in members if row.key == header), None)
            if head is not None:
                nodes.append(
                    GroupNode(
                        key=group_key,
                        label=head.title,
                        row=head,
                        children=[row for row in members if row is not head],
                        summary=_summary(links, head.key),
                    )
                )
            else:
                nodes.append(
                    GroupNode(
                        key=group_key,
                        label=_label(header, issues),
                        row=None,
                        children=members,
                        summary=_summary(links, header),
                    )
                )
        return nodes


def _summary(links: LinkIndex, key: IssueKey | None) -> str | None:
    """Return the epic's ``(done/total)``, ``None`` when ``key`` has no progress."""
    if key is None or key not in links.progress:
        return None
    done, total = links.progress[key]
    return f"({done}/{total})"


def _label(header: IssueKey | None, issues: Mapping[IssueKey, IssueData]) -> str:
    """Return ``#N <title>`` of a header that is not a row, else ``linked issues``."""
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
        children=pr_rows,
        summary=None,
    )
    return [*nodes, group]


def lift_favourites(
    nodes: Sequence[GroupNode], rows: Sequence[RowView]
) -> list[GroupNode]:
    """Move the pinned and starred rows into a Pinned & starred group placed first.

    Runs after any grouper. A node that keeps children but loses its header
    row keeps a label-only header; a node emptied by the move is dropped.
    The group's children keep the order of ``rows``.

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
        children=favourites,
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
    """Remove the rows of ``keys`` from ``nodes``.

    Returns:
        The nodes in order; a node losing its header keeps a label-only
        header, an emptied node is dropped, an untouched node is returned as is.
    """
    out: list[GroupNode] = []
    for node in nodes:
        header_moved = node.row is not None and node.row.key in keys
        if not header_moved and not any(c.key in keys for c in node.children):
            out.append(node)
            continue
        row = None if header_moved else node.row
        children = [child for child in node.children if child.key not in keys]
        if row is not None or children:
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
            children=members,
            summary=None,
        )
        for folded, (name, members) in buckets.items()
        if members
    ]
    if not groups:
        return list(nodes)
    keys = {row.key for group in groups for row in group.children}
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
    """Return ``nodes`` with each header's attention taken from its children.

    Runs last in grouping, after the Pinned & starred lift. Only children count,
    never the header row; context children count for neither the level nor the
    lines. A node without children is returned unchanged.
    """
    out: list[GroupNode] = []
    for node in nodes:
        if not node.children:
            out.append(node)
            continue
        level = max(
            (child.attention for child in node.children if not child.context),
            default=Attention.NONE,
        )
        lines = tuple(
            _attention_line(child) for child in node.children if needs_attention(child)
        )
        out.append(dataclasses.replace(node, attention=level, attention_lines=lines))
    return out


def header_text(node: GroupNode) -> str:
    """Return ``<label> [summary] — <children>[ · <k> need attention]``.

    ``<children>`` counts all children, context rows included; ``k`` is the
    number of attention lines.
    """
    base = f"{node.label} {node.summary}" if node.summary else node.label
    text = f"{base} — {len(node.children)}"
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
