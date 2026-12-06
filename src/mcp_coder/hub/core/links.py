"""Link index builders: cross-row facts computed once per publish."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence

from mcp_coder.mcp_workspace_github import IssueData

from .labels import LabelCatalogue
from .model import IssueKey, LinkIndex
from .repos import RepoRegistry

LinkIndexBuilder = Callable[
    [LinkIndex, Mapping[IssueKey, IssueData], LabelCatalogue, RepoRegistry],
    LinkIndex,
]

LINK_INDEX_BUILDERS: list[LinkIndexBuilder] = []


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
