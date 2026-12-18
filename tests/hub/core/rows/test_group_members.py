"""Tests for hub.core.rows.group_members: the ``group_members`` selector."""

from __future__ import annotations

from typing import Any, cast

from mcp_coder.hub.core.links import build_work_groups
from mcp_coder.hub.core.model import IssueKey, LinkIndex
from mcp_coder.hub.core.rows import ROW_SELECTORS
from mcp_coder.hub.core.rows.base import run_selectors
from mcp_coder.hub.core.rows.group_members import (
    GROUP_MEMBERS_SELECTOR,
    select_group_members,
)
from mcp_coder.mcp_workspace_github import IssueData
from tests.hub.builders import (
    DEFAULT_REPO,
    make_catalogue,
    make_context,
    make_issue,
    make_registry,
)

S01 = "status-01:created"
S04 = "status-04:plan-review"


def _key(number: int) -> IssueKey:
    return (DEFAULT_REPO, number)


def _select(
    components: dict[IssueKey, IssueKey], active: set[IssueKey]
) -> set[IssueKey]:
    ctx = make_context(links=LinkIndex(components=components))
    return select_group_members({}, {}, {"active": frozenset(active)}, ctx)


def test_selector_spec() -> None:
    assert (GROUP_MEMBERS_SELECTOR.name, GROUP_MEMBERS_SELECTOR.order) == (
        "group_members",
        150,
    )
    assert GROUP_MEMBERS_SELECTOR.scopes == {"groups"}


def test_active_member_pulls_in_its_whole_component() -> None:
    components = {_key(1): _key(1), _key(2): _key(1), _key(3): _key(1)}
    assert _select(components, {_key(2)}) == {_key(1), _key(2), _key(3)}


def test_component_without_active_row_adds_nothing() -> None:
    components = {
        _key(1): _key(1),
        _key(2): _key(1),
        _key(5): _key(5),
        _key(6): _key(5),
    }
    assert _select(components, {_key(2)}) == {_key(1), _key(2)}
    assert not _select(components, set())


def test_active_key_missing_from_components_adds_nothing() -> None:
    components = {_key(1): _key(1), _key(2): _key(1)}
    assert not _select(components, {_key(9)})


def _epic(number: int, children: list[int], labels: list[str]) -> IssueData:
    data: dict[str, Any] = dict(make_issue(number, labels=labels))
    data["sub_issues"] = [
        {"repo_full_name": DEFAULT_REPO, "number": n, "state": "open"} for n in children
    ]
    return cast(IssueData, data)


def test_groups_scope_through_registered_selectors() -> None:
    issues: dict[IssueKey, IssueData] = {
        _key(1): _epic(1, [2, 3, 4], [S01]),
        _key(2): make_issue(2, labels=[S04]),
        _key(3): make_issue(3, labels=[S01]),
        _key(4): make_issue(4),
        _key(7): make_issue(7, labels=[S01]),
    }
    links = build_work_groups(
        LinkIndex(), issues, make_catalogue(), make_registry("repo")
    )
    ctx = make_context(links=links)
    picked = run_selectors(ROW_SELECTORS, "groups", issues, {}, ctx)
    assert picked == {
        _key(1): ("group_members",),
        _key(2): ("active", "group_members"),
        _key(3): ("group_members",),
        _key(4): ("active", "group_members"),
    }
