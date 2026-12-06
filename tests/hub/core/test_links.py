"""Tests for hub.core.links: builder chaining."""

from __future__ import annotations

import dataclasses
from collections.abc import Mapping
from typing import cast

from mcp_coder.hub.core.labels import LabelCatalogue
from mcp_coder.hub.core.links import LINK_INDEX_BUILDERS, build_links
from mcp_coder.hub.core.model import IssueKey, LinkIndex
from mcp_coder.hub.core.repos import RepoRegistry
from mcp_coder.mcp_workspace_github import IssueData

CATALOGUE = LabelCatalogue(statuses={}, default_status=None)
REGISTRY = RepoRegistry()
ISSUES: Mapping[IssueKey, IssueData] = {
    ("owner/repo", 1): cast(IssueData, {"number": 1}),
}


def test_registry_is_empty() -> None:
    assert not LINK_INDEX_BUILDERS


def test_no_builders_gives_empty_index() -> None:
    assert build_links([], ISSUES, CATALOGUE, REGISTRY) == LinkIndex()


def test_builders_chain_in_order() -> None:
    def first(
        links: LinkIndex,
        _issues: Mapping[IssueKey, IssueData],
        _catalogue: LabelCatalogue,
        _registry: RepoRegistry,
    ) -> LinkIndex:
        return dataclasses.replace(links, is_parent=frozenset({("owner/repo", 1)}))

    def second(
        links: LinkIndex,
        _issues: Mapping[IssueKey, IssueData],
        _catalogue: LabelCatalogue,
        _registry: RepoRegistry,
    ) -> LinkIndex:
        assert links.is_parent == frozenset({("owner/repo", 1)})
        return dataclasses.replace(links, next_to_pick=links.is_parent)

    links = build_links([first, second], ISSUES, CATALOGUE, REGISTRY)
    assert links.is_parent == frozenset({("owner/repo", 1)})
    assert links.next_to_pick == frozenset({("owner/repo", 1)})


def test_builder_receives_issues_catalogue_and_registry() -> None:
    seen: list[object] = []

    def builder(
        links: LinkIndex,
        issues: Mapping[IssueKey, IssueData],
        catalogue: LabelCatalogue,
        registry: RepoRegistry,
    ) -> LinkIndex:
        seen.extend([issues, catalogue, registry])
        return links

    build_links([builder], ISSUES, CATALOGUE, REGISTRY)
    assert seen[0] is ISSUES
    assert seen[1] is CATALOGUE
    assert seen[2] is REGISTRY
