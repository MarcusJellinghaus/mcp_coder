"""Grouping stage: turns the filtered rows into one level of ``GroupNode``s."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Protocol

from mcp_coder.mcp_workspace_github import IssueData

from .model import GroupNode, IssueKey, LinkIndex, RowView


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


GROUPER: Grouper = FlatGrouper()
