"""Tests for ``hub.core.watch.epic_run``: run set and outside blockers."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import cast

import pytest

from mcp_coder.hub.core.labels import load_label_catalogue
from mcp_coder.hub.core.model import IssueKey, LinkIndex
from mcp_coder.hub.core.watch.epic_run import (
    UNWATCHED_REPO,
    Outside,
    RunSet,
    body_children,
    run_set,
)
from mcp_coder.mcp_workspace_github import IssueData
from tests.hub.builders import make_issue, make_linked_issue
from tests.hub.core.watch.harness import MCP_CODER, OTHER, REGISTRY

LABELS = load_label_catalogue()
EPIC: IssueKey = (MCP_CODER, 40)
K43: IssueKey = (MCP_CODER, 43)
K44: IssueKey = (MCP_CODER, 44)
K77: IssueKey = (MCP_CODER, 77)
O9: IssueKey = (OTHER, 9)
O12: IssueKey = (OTHER, 12)
NOBODY: IssueKey = ("nobody/else", 3)

BODY = """\
Intro owner/repo#5 is no child.

## Children in other repos

- owner/repo#12
- nobody/else#3 and #8

## Related

- owner/repo#99
"""


def _epic(body: str = "") -> tuple[IssueKey, IssueData]:
    data = dict(make_issue(40, repo=MCP_CODER, labels=["Epic"]))
    data["body"] = body
    return EPIC, cast(IssueData, data)


def _issues(*items: tuple[IssueKey, IssueData]) -> dict[IssueKey, IssueData]:
    return dict(items)


def _plain(key: IssueKey, labels: Sequence[str] = ()) -> tuple[IssueKey, IssueData]:
    return make_linked_issue(key[0], key[1], labels=labels)


def _run(
    issues: Mapping[IssueKey, IssueData],
    *,
    subs: tuple[IssueKey, ...] = (K43,),
    blockers: Mapping[IssueKey, tuple[IssueKey, ...]] | None = None,
    added: Sequence[IssueKey] = (),
) -> RunSet:
    links = LinkIndex(epics={EPIC: subs}, open_blockers=dict(blockers or {}))
    return run_set(EPIC, issues, links, added, REGISTRY, LABELS)


class TestBodyChildren:
    """``body_children``: refs under the children heading only."""

    def test_refs_under_heading_only(self) -> None:
        assert body_children(BODY) == [("owner/repo", 12), ("nobody/else", 3)]

    def test_heading_as_last_section(self) -> None:
        body = "text owner/repo#1\n## Children in other repos\n- a/b#2\n- c/d#3\n"
        assert body_children(body) == [("a/b", 2), ("c/d", 3)]

    def test_no_heading(self) -> None:
        assert not body_children("owner/repo#12\n## Related\n- a/b#2\n")

    def test_bare_number_ignored(self) -> None:
        assert not body_children("## Children in other repos\n- #12\n")

    def test_lower_level_heading_ends_section(self) -> None:
        body = "## Children in other repos\n- a/b#2\n### Notes\n- c/d#3\n"
        assert body_children(body) == [("a/b", 2)]


class TestMembers:
    """Members: sub-issues, body children and ``added``; never the epic."""

    def test_order_no_duplicates_no_epic(self) -> None:
        body = "## Children in other repos\n- owner/repo#12\n- me/mcp_coder#43\n"
        issues = _issues(_epic(body), _plain(K43), _plain(K44))
        found = _run(
            issues, subs=(K43, K44, EPIC), added=[K77, ("Owner/Repo", 12), EPIC]
        )
        assert found.members == (K43, K44, O12, K77)

    def test_added_spelling_canonical(self) -> None:
        found = _run(_issues(_epic()), added=[("ME/MCP_CODER", 77)])
        assert found.members == (K43, K77)

    def test_unconfigured_body_child(self) -> None:
        found = _run(_issues(_epic(BODY), _plain(K43)))
        assert found.members == (K43, O12)
        assert found.unwatched_children == (NOBODY,)

    def test_added_member_without_blocker_link(self) -> None:
        issues = _issues(_epic(), _plain(K43), _plain(K77))
        found = _run(issues, added=[K77])
        assert K77 in found.members
        assert not found.outside

    def test_candidates_of_closed_epic_from_sub_issue_refs(self) -> None:
        epic_key, epic = make_linked_issue(
            MCP_CODER,
            40,
            state="closed",
            sub_issues=[{"repo_full_name": OTHER, "number": 12, "state": "open"}],
        )
        links = LinkIndex()
        found = run_set(EPIC, {epic_key: epic}, links, (), REGISTRY, LABELS)
        assert found.members == (O12,)


class TestOutside:
    """Outside blockers: open blockers of members that are no members."""

    def test_cached_blocker_may_be_offered(self) -> None:
        issues = _issues(_epic(), _plain(K43), _plain(K44))
        found = _run(issues, blockers={K43: (K44,)})
        assert found.outside == (Outside(K44, K43, "", direct=True, known=True),)

    def test_blocker_not_cached_yet(self) -> None:
        issues = _issues(_epic(), _plain(K43))
        found = _run(issues, blockers={K43: (O9,)})
        assert found.outside == (Outside(O9, K43, "", direct=True, known=False),)

    @pytest.mark.parametrize(
        ("labels", "reason"), [(["Epic"], "an epic"), ([], "")], ids=["epic", "plain"]
    )
    def test_blocker_once_cached(self, labels: list[str], reason: str) -> None:
        issues = _issues(_epic(), _plain(K43), _plain(O9, labels))
        found = _run(issues, blockers={K43: (O9,)})
        assert found.outside == (Outside(O9, K43, reason, direct=True, known=True),)

    def test_blocker_in_unconfigured_repo(self) -> None:
        issues = _issues(_epic(), _plain(K43))
        found = _run(issues, blockers={K43: (NOBODY,), NOBODY: (O9,)})
        assert found.outside == (
            Outside(NOBODY, K43, UNWATCHED_REPO, direct=True, known=True),
        )

    def test_blocker_already_member(self) -> None:
        issues = _issues(_epic(), _plain(K43), _plain(K44), _plain(K77))
        found = _run(
            issues, subs=(K43, K44), blockers={K43: (K44, K77, EPIC)}, added=[K77]
        )
        assert not found.outside

    def test_sub_issue_of_other_epic(self) -> None:
        other_key, other = make_linked_issue(OTHER, 9, parent=(OTHER, 50))
        mine_key, mine = make_linked_issue(MCP_CODER, 44, parent=(MCP_CODER, 60))
        issues = _issues(_epic(), _plain(K43), (other_key, other), (mine_key, mine))
        found = _run(issues, blockers={K43: (O9, K44)})
        assert [(o.key, o.reason) for o in found.outside] == [
            (O9, "sub-issue of owner/repo#50"),
            (K44, "sub-issue of 60"),
        ]

    def test_parent_is_the_epic_no_reason(self) -> None:
        key, issue = make_linked_issue(OTHER, 9, parent=("ME/mcp_coder", 40))
        issues = _issues(_epic(), _plain(K43), (key, issue))
        found = _run(issues, blockers={K43: (O9,)})
        assert found.outside == (Outside(O9, K43, "", direct=True, known=True),)

    def test_transitive_blockers_indirect(self) -> None:
        issues = _issues(_epic(), _plain(K43), _plain(O9), _plain(K44))
        found = _run(issues, blockers={K43: (O9,), O9: (K44, K43)})
        assert found.outside == (
            Outside(O9, K43, "", direct=True, known=True),
            Outside(K44, O9, "", direct=False, known=True),
        )

    def test_uncached_blocker_not_followed(self) -> None:
        issues = _issues(_epic(), _plain(K43))
        found = _run(issues, blockers={K43: (O9,), O9: (K44,)})
        assert [o.key for o in found.outside] == [O9]


def test_scope_members_and_configured_outside() -> None:
    issues = _issues(_epic(BODY), _plain(K43))
    found = _run(issues, blockers={K43: (O9, NOBODY)}, added=[K77])
    assert found.scope(REGISTRY) == frozenset({K43, O12, K77, O9})
