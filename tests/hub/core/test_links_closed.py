"""Tests for hub.core.links: the closed-issue -> group map ``closed_groups``."""

from __future__ import annotations

import pytest

from mcp_coder.hub.core.links import build_work_groups
from mcp_coder.hub.core.links_work_order import build_work_order
from mcp_coder.hub.core.model import GroupKey, IssueKey, LinkIndex
from mcp_coder.mcp_workspace_github import IssueData
from tests.hub.builders import make_catalogue, make_registry
from tests.hub.builders import make_linked_issue as issue
from tests.hub.builders import make_ref as ref

R = "owner/repo"

Item = tuple[IssueKey, IssueData]


def build(*items: Item) -> LinkIndex:
    """Run the work-group builder over the issues."""
    return build_work_groups(
        LinkIndex(), dict(items), make_catalogue(), make_registry("repo", "other")
    )


@pytest.mark.parametrize(
    ("items", "expected"),
    [
        pytest.param(
            [issue(R, 1), issue(R, 2, state="closed", parent=(R, 1))],
            {(R, 2): (R, 1)},
            id="open_parent",
        ),
        pytest.param(
            [
                issue(R, 1),
                issue(R, 2, state="closed", parent=(R, 1)),
                issue(R, 3, state="closed", parent=(R, 2)),
            ],
            {(R, 2): (R, 1), (R, 3): (R, 1)},
            id="closed_parent_open_epic_above",
        ),
        pytest.param(
            [
                issue(R, 10, state="closed"),
                issue(R, 11, state="closed", parent=(R, 10)),
                issue(R, 12, state="closed", parent=(R, 10)),
            ],
            {(R, 10): (R, 10), (R, 11): (R, 10), (R, 12): (R, 10)},
            id="closed_epic",
        ),
        pytest.param(
            [
                issue(R, 10, state="closed", blocked_by=[ref(R, 20)]),
                issue(R, 11, state="closed", parent=(R, 10)),
                issue(R, 12, state="closed", parent=(R, 10)),
                issue(R, 20),
            ],
            {(R, 10): (R, 10), (R, 11): (R, 10), (R, 12): (R, 10)},
            id="closed_epic_with_blocked_by",
        ),
        pytest.param(
            [
                issue(R, 2, state="closed", parent=(R, 99), blocked_by=[ref(R, 5)]),
                issue(R, 5),
            ],
            {(R, 2): (R, 5)},
            id="uncached_parent_blocked_by",
        ),
        pytest.param(
            [issue(R, 2, state="closed", parent=(R, 99))],
            {(R, 2): (R, 2)},
            id="uncached_parent_no_link",
        ),
        pytest.param(
            [issue(R, 2, state="closed", blocked_by=[ref(R, 5)]), issue(R, 5)],
            {(R, 2): (R, 5)},
            id="blocked_by_own",
        ),
        pytest.param(
            [
                issue(R, 5, blocked_by=[ref(R, 2, "closed")]),
                issue(R, 2, state="closed"),
            ],
            {(R, 2): (R, 5)},
            id="blocked_by_from_open",
        ),
        pytest.param(
            [
                issue(R, 7, blocked_by=[ref(R, 2, "closed")]),
                issue(R, 9),
                issue(R, 5, parent=(R, 9), blocked_by=[ref(R, 2, "closed")]),
                issue(R, 2, state="closed"),
            ],
            {(R, 2): (R, 9)},
            id="several_matches",
        ),
        pytest.param(
            [issue(R, 2, state="closed")],
            {(R, 2): (R, 2)},
            id="no_link",
        ),
        pytest.param(
            [issue(R, 1), issue(R, 2, state="closed", parent=("Owner/Repo", 1))],
            {(R, 2): (R, 1)},
            id="parent_other_case",
        ),
    ],
)
def test_closed_groups(items: list[Item], expected: dict[IssueKey, GroupKey]) -> None:
    links = build(*items)
    assert links.closed_groups == expected


@pytest.mark.parametrize("top_state", ["open", "closed"])
def test_closed_parent_chain_maps_every_issue_in_any_order(top_state: str) -> None:
    # 2..6 is a closed chain below 1, 7 branches off 4; 8 (uncached parent,
    # blocked by open 20) is a closed epic, so 8 and 9 keep 8's key.
    items = [
        issue(R, 1, state=top_state),
        *(issue(R, n, state="closed", parent=(R, n - 1)) for n in range(2, 7)),
        issue(R, 7, state="closed", parent=(R, 4)),
        issue(R, 8, state="closed", parent=(R, 99), blocked_by=[ref(R, 20)]),
        issue(R, 9, state="closed", parent=(R, 8)),
        issue(R, 20),
    ]
    chain: dict[IssueKey, GroupKey] = {(R, n): (R, 1) for n in range(2, 8)}
    if top_state == "closed":
        chain[(R, 1)] = (R, 1)
    expected = {**chain, (R, 8): (R, 8), (R, 9): (R, 8)}
    assert build(*items).closed_groups == expected
    assert build(*reversed(items)).closed_groups == expected


def test_parent_loop_members_keep_own_key() -> None:
    items = [
        issue(R, 1, state="closed", parent=(R, 2), blocked_by=[ref(R, 9)]),
        issue(R, 2, state="closed", parent=(R, 1)),
        issue(R, 3, state="closed", parent=(R, 2)),
        issue(R, 9),
    ]
    expected = {(R, 1): (R, 1), (R, 2): (R, 2), (R, 3): (R, 2)}
    assert build(*items).closed_groups == expected
    assert build(*reversed(items)).closed_groups == expected


def test_parent_loop_through_open_issue() -> None:
    items = [
        issue(R, 1, state="closed", parent=(R, 2), blocked_by=[ref(R, 9)]),
        issue(R, 2, parent=(R, 1)),
        issue(R, 3, state="closed", parent=(R, 1)),
        issue(R, 9),
    ]
    expected = {(R, 1): (R, 1), (R, 3): (R, 1)}
    assert build(*items).closed_groups == expected
    assert build(*reversed(items)).closed_groups == expected


def test_existing_fields_hold_no_closed_issue() -> None:
    items = dict(
        [
            issue(R, 1),
            issue(R, 2, state="closed", parent=(R, 1)),
            issue(R, 3, state="closed", parent=(R, 2)),
            issue(R, 4, parent=(R, 1)),
            issue(R, 5, state="closed", blocked_by=[ref(R, 6)]),
            issue(R, 6),
            issue(R, 7, blocked_by=[ref(R, 8, "closed")]),
            issue(R, 8, state="closed"),
            issue(R, 10, state="closed"),
            issue(R, 11, state="closed", parent=(R, 10)),
        ]
    )
    catalogue, registry = make_catalogue(), make_registry("repo", "other")
    links = build_work_order(
        build_work_groups(LinkIndex(), items, catalogue, registry),
        items,
        catalogue,
        registry,
    )
    closed = {key for key, data in items.items() if data["state"] == "closed"}
    assert set(links.closed_groups) == closed
    assert not closed & set(links.components)
    assert not closed & set(links.components.values())
    assert not closed & set(links.headers)
    assert not closed & {key for key in links.headers.values() if key is not None}
    assert not closed & set(links.blocking)
    assert not closed & {key for keys in links.blocking.values() for key in keys}
    assert not closed & set(links.open_blockers)
    assert not closed & {key for keys in links.open_blockers.values() for key in keys}
    assert not closed & set(links.work_order)
    assert not closed & links.next_to_pick
    assert links.epics == {(R, 1): ((R, 2), (R, 4))}
    assert links.progress == {(R, 1): (1, 2)}
