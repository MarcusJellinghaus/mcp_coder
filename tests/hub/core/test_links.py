"""Tests for hub.core.links: builder chaining and the work-group builder."""

from __future__ import annotations

import dataclasses
from collections.abc import Mapping, Sequence
from typing import Any, cast

from mcp_coder.hub.core.labels import LabelCatalogue
from mcp_coder.hub.core.links import (
    LINK_INDEX_BUILDERS,
    IssueRef,
    build_links,
    build_work_groups,
    ref_key,
    resolve_ref,
)
from mcp_coder.hub.core.model import IssueKey, LinkIndex
from mcp_coder.hub.core.repos import RepoRegistry
from mcp_coder.mcp_workspace_github import IssueData
from tests.hub.conftest import make_catalogue, make_issue, make_registry

CATALOGUE = LabelCatalogue(statuses={}, default_status=None)
REGISTRY = RepoRegistry()
ISSUES: Mapping[IssueKey, IssueData] = {
    ("owner/repo", 1): cast(IssueData, {"number": 1}),
}

R = "owner/repo"
OTH = "owner/other"


def ref(repo: str, number: int, state: str = "open") -> dict[str, Any]:
    """Return a link ref as the issue cache stores it."""
    return {"repo_full_name": repo, "number": number, "state": state}


def issue(  # pylint: disable=too-many-arguments
    repo: str,
    number: int,
    *,
    state: str = "open",
    labels: Sequence[str] = (),
    sub_issues: list[dict[str, Any]] | None = None,
    sub_issues_total: int | None = None,
    parent: IssueKey | None = None,
    blocked_by: list[dict[str, Any]] | None = None,
) -> tuple[IssueKey, IssueData]:
    """Return ``(key, issue)`` with the given link fields."""
    data: dict[str, Any] = dict(
        make_issue(number, repo=repo, state=state, labels=labels)
    )
    if sub_issues is not None:
        data["sub_issues"] = sub_issues
    if sub_issues_total is not None:
        data["sub_issues_total"] = sub_issues_total
    if parent is not None:
        data["parent"] = {"repo": parent[0], "number": parent[1]}
    if blocked_by is not None:
        data["blocked_by"] = blocked_by
    return (repo, number), cast(IssueData, data)


def build(*items: tuple[IssueKey, IssueData]) -> LinkIndex:
    """Run the work-group builder over the issues."""
    return build_work_groups(
        LinkIndex(), dict(items), make_catalogue(), make_registry("repo", "other")
    )


def test_registry_holds_work_group_builder() -> None:
    assert list(LINK_INDEX_BUILDERS) == [build_work_groups]


def test_no_builders_gives_empty_index() -> None:
    assert build_links([], ISSUES, CATALOGUE, REGISTRY) == LinkIndex()


def test_builders_chain_in_order() -> None:
    def first(
        links: LinkIndex,
        _issues: Mapping[IssueKey, IssueData],
        _catalogue: LabelCatalogue,
        _registry: RepoRegistry,
    ) -> LinkIndex:
        return dataclasses.replace(links, is_parent=frozenset({(R, 1)}))

    def second(
        links: LinkIndex,
        _issues: Mapping[IssueKey, IssueData],
        _catalogue: LabelCatalogue,
        _registry: RepoRegistry,
    ) -> LinkIndex:
        assert links.is_parent == frozenset({(R, 1)})
        return dataclasses.replace(links, next_to_pick=links.is_parent)

    links = build_links([first, second], ISSUES, CATALOGUE, REGISTRY)
    assert links.is_parent == frozenset({(R, 1)})
    assert links.next_to_pick == frozenset({(R, 1)})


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


def test_ref_key_canonical_or_raw() -> None:
    registry = make_registry("repo")
    assert ref_key(registry, "Owner/REPO", 3) == (R, 3)
    assert ref_key(registry, "owner/unknown", 3) == ("owner/unknown", 3)


def test_resolve_ref_state_from_cache_else_ref() -> None:
    registry = make_registry("repo")
    cached = dict([issue(R, 2, state="closed")])
    assert resolve_ref(ref(R, 2, "open"), cached, registry) == IssueRef(
        (R, 2), "closed"
    )
    assert resolve_ref(ref(R, 3, "open"), cached, registry) == IssueRef((R, 3), "open")


def test_epic_across_two_repos() -> None:
    links = build(
        issue(
            R,
            1,
            sub_issues=[
                ref(R, 2),
                ref(R, 3, "open"),
                ref(OTH, 4),
                ref(OTH, 5, "closed"),
                ref(OTH, 6, "open"),
            ],
            sub_issues_total=5,
        ),
        issue(R, 2),
        issue(R, 3, state="closed"),
        issue(OTH, 4),
    )
    assert links.is_parent == frozenset({(R, 1)})
    assert links.components == {(R, 1): (R, 1), (R, 2): (R, 1), (OTH, 4): (R, 1)}
    assert links.headers == {(R, 1): (R, 1)}
    assert links.progress == {(R, 1): (2, 5)}
    assert links.epics == {(R, 1): ((R, 2), (R, 3), (OTH, 4), (OTH, 5), (OTH, 6))}


def test_closed_child_known_only_by_parent_counts_but_joins_nothing() -> None:
    links = build(
        issue(R, 1, sub_issues=[ref(R, 2)], sub_issues_total=1),
        issue(R, 2),
        issue(R, 3, state="closed", parent=(R, 1)),
        issue(R, 4, blocked_by=[ref(R, 3, "closed")]),
    )
    assert links.epics == {(R, 1): ((R, 2), (R, 3))}
    assert links.progress == {(R, 1): (1, 2)}
    assert (R, 3) not in links.components
    assert links.components[(R, 4)] == (R, 4)
    assert links.components[(R, 2)] == (R, 1)


def test_open_parent_with_only_closed_cached_child() -> None:
    links = build(
        issue(R, 1, sub_issues_total=0),
        issue(R, 2, state="closed", parent=(R, 1)),
    )
    assert links.is_parent == frozenset({(R, 1)})
    assert links.progress == {(R, 1): (1, 1)}
    assert links.components == {(R, 1): (R, 1)}
    assert links.headers == {(R, 1): (R, 1)}


def test_epic_just_linked_via_child_parent() -> None:
    links = build(
        issue(R, 1, sub_issues_total=0),
        issue(R, 2, parent=(R, 1)),
    )
    assert links.is_parent == frozenset({(R, 1)})
    assert links.components == {(R, 1): (R, 1), (R, 2): (R, 1)}
    assert links.epics == {(R, 1): ((R, 2),)}
    assert links.progress == {(R, 1): (0, 1)}


def test_epic_children_refs_first_then_parent_links() -> None:
    links = build(
        issue(R, 1, sub_issues=[ref(R, 5), ref(R, 3)], sub_issues_total=2),
        issue(R, 2, parent=(R, 1)),
        issue(R, 3, parent=(R, 1)),
        issue(R, 5),
    )
    assert links.epics == {(R, 1): ((R, 5), (R, 3), (R, 2))}
    assert links.progress == {(R, 1): (0, 3)}


def test_parent_counted_from_sub_issues_total_alone() -> None:
    links = build(issue(R, 1, sub_issues_total=2))
    assert links.is_parent == frozenset({(R, 1)})
    assert links.epics == {(R, 1): ()}
    assert not links.progress


def test_overview_without_sub_issues_is_not_a_parent() -> None:
    links = build(issue(R, 1, labels=["Overview"]))
    assert not links.is_parent
    assert links.components == {(R, 1): (R, 1)}
    assert links.headers == {(R, 1): (R, 1)}
    assert not links.progress
    assert not links.epics


def test_nested_epic_header_is_top_most_parent() -> None:
    links = build(
        issue(R, 5, sub_issues=[ref(R, 2)]),
        issue(R, 2, sub_issues=[ref(R, 3)]),
        issue(R, 3),
    )
    assert links.is_parent == frozenset({(R, 5), (R, 2)})
    assert set(links.components.values()) == {(R, 2)}
    assert links.headers == {(R, 2): (R, 5)}


def test_two_top_level_parents_joined_by_blocker() -> None:
    links = build(
        issue(R, 5, sub_issues=[ref(R, 1)], blocked_by=[ref(R, 3)]),
        issue(R, 3, sub_issues=[ref(R, 2)]),
        issue(R, 1),
        issue(R, 2),
    )
    assert set(links.components.values()) == {(R, 1)}
    assert len(links.components) == 4
    assert links.headers == {(R, 1): (R, 3)}


def test_blocker_chain_without_epic() -> None:
    links = build(
        issue(R, 3),
        issue(R, 1, blocked_by=[ref(R, 3)]),
        issue(R, 2, blocked_by=[ref(R, 1)]),
    )
    assert links.components == {(R, 3): (R, 1), (R, 1): (R, 1), (R, 2): (R, 1)}
    assert links.headers == {(R, 1): (R, 3)}
    assert not links.is_parent


def test_two_chain_heads_give_no_header() -> None:
    links = build(
        issue(R, 1, blocked_by=[ref(R, 2), ref(R, 3)]),
        issue(R, 2),
        issue(R, 3),
    )
    assert links.headers == {(R, 1): None}


def test_cycle_gives_no_header() -> None:
    links = build(
        issue(R, 1, blocked_by=[ref(R, 2)]),
        issue(R, 2, blocked_by=[ref(R, 1)]),
    )
    assert links.components == {(R, 1): (R, 1), (R, 2): (R, 1)}
    assert links.headers == {(R, 1): None}


def test_group_key_stable_when_chain_head_changes() -> None:
    first = build(
        issue(R, 1),
        issue(R, 2, blocked_by=[ref(R, 1)]),
        issue(R, 3, blocked_by=[ref(R, 2)]),
    )
    second = build(
        issue(R, 3),
        issue(R, 2, blocked_by=[ref(R, 3)]),
        issue(R, 1, blocked_by=[ref(R, 2)]),
    )
    assert first.components == second.components
    assert first.headers == {(R, 1): (R, 1)}
    assert second.headers == {(R, 1): (R, 3)}


def test_closed_issue_between_open_ones_does_not_join() -> None:
    links = build(
        issue(R, 1),
        issue(R, 2, state="closed", blocked_by=[ref(R, 1)]),
        issue(R, 3, blocked_by=[ref(R, 2, "closed")]),
    )
    assert links.components == {(R, 1): (R, 1), (R, 3): (R, 3)}
    assert links.headers == {(R, 1): (R, 1), (R, 3): (R, 3)}


def test_uncached_refs_split_the_chain() -> None:
    links = build(
        issue(R, 1),
        issue(R, 2, blocked_by=[ref("owner/unknown", 9)]),
        issue(R, 3, blocked_by=[ref(OTH, 9)]),
    )
    assert links.components == {(R, 1): (R, 1), (R, 2): (R, 2), (R, 3): (R, 3)}


def test_ref_with_other_repo_casing_is_canonicalised() -> None:
    links = build(
        issue(R, 1),
        issue(R, 2, blocked_by=[ref("Owner/REPO", 1)]),
        issue(R, 3, sub_issues=[ref("OWNER/Other", 4)]),
        issue(OTH, 4),
    )
    assert links.components[(R, 2)] == (R, 1)
    assert links.components[(OTH, 4)] == (R, 3)
    assert links.epics == {(R, 3): ((OTH, 4),)}


def test_builder_keeps_other_fields() -> None:
    start = LinkIndex(next_to_pick=frozenset({(R, 9)}))
    links = build_work_groups(
        start, dict([issue(R, 1)]), make_catalogue(), make_registry("repo")
    )
    assert links.next_to_pick == frozenset({(R, 9)})
