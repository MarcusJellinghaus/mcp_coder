"""Grouping stage: turns the filtered rows into one level of ``GroupNode``s."""

from __future__ import annotations

import dataclasses
from collections.abc import Mapping, Sequence
from typing import Protocol

from mcp_coder.mcp_workspace_github import IssueData

from .model import Attention, GroupKey, GroupNode, IssueKey, LinkIndex, RowView
from .notify import needs_attention
from .rows.favourites import is_favourite

FAVOURITES_KEY: GroupKey = ("", 0)
"""Sentinel key of the label-only Pinned & starred group; no issue has number 0."""
FAVOURITES_LABEL = "Pinned & starred"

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
    keys = {row.key for row in favourites}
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
    favourites_group = GroupNode(
        key=FAVOURITES_KEY,
        label=FAVOURITES_LABEL,
        row=None,
        children=favourites,
        summary=None,
    )
    return [favourites_group, *out]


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


def header_tooltip(node: GroupNode) -> str | None:
    """Return the summary, then up to ``ATTENTION_LINES_MAX`` attention lines.

    Returns:
        The lines joined by newlines, ``…and K more`` after a capped list;
        ``None`` without summary and lines.
    """
    lines = list(node.attention_lines[:ATTENTION_LINES_MAX])
    extra = len(node.attention_lines) - ATTENTION_LINES_MAX
    if extra > 0:
        lines.append(f"…and {extra} more")
    if node.summary:
        lines.insert(0, node.summary)
    return "\n".join(lines) or None


GROUPER: Grouper = WorkGroupGrouper()
