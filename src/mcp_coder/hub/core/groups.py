"""Grouping stage: turns the filtered rows into one level of ``GroupNode``s."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Protocol

from mcp_coder.mcp_workspace_github import IssueData

from .model import GroupKey, GroupNode, IssueKey, LinkIndex, RowView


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


GROUPER: Grouper = WorkGroupGrouper()
