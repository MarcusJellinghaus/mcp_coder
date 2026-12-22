"""Tests for ``hub.core.watch.epic_run``: run set, outside blockers, decisions, rows."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import cast

import pytest

from mcp_coder.config.label_config import load_label_catalogue
from mcp_coder.hub.core.assess.pr_cell import PrCell
from mcp_coder.hub.core.model import IssueKey, LinkIndex
from mcp_coder.hub.core.watch.epic import entry_name
from mcp_coder.hub.core.watch.epic_run import (
    UNWATCHED_REPO,
    Outside,
    Plan,
    RunSet,
    StatusRow,
    body_children,
    plan,
    run_set,
    status_markdown,
)
from mcp_coder.hub.core.watch.run_state import RunConfig
from mcp_coder.mcp_workspace_github import IssueData
from tests.hub.builders import make_issue, make_linked_issue, make_ref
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


# --- Decisions and status rows ---------------------------------------------

S01 = "status-01:created"
S01B = "status-01b:analysed-awaiting-blocker"
S04 = "status-04:plan-review"
S06 = "status-06:implementing"
S10 = "status-10:pr-created"
S99 = "status-99:merged"


def _at(
    key: IssueKey,
    label: str,
    *,
    blocked_by: Sequence[IssueKey] = (),
    blocked_by_open: int | None | str = "unset",
    extra: Sequence[str] = (),
) -> tuple[IssueKey, IssueData]:
    refs = [make_ref(repo, number) for repo, number in blocked_by]
    return make_linked_issue(
        key[0],
        key[1],
        labels=[label, *extra],
        blocked_by=refs or None,
        blocked_by_open=blocked_by_open,
    )


def _plan(
    issues: Mapping[IssueKey, IssueData],
    *,
    subs: tuple[IssueKey, ...] = (K43,),
    blockers: Mapping[IssueKey, tuple[IssueKey, ...]] | None = None,
    config: RunConfig | None = None,
    prs: Mapping[IssueKey, PrCell] | None = None,
) -> Plan:
    cfg = config or RunConfig()
    links = LinkIndex(
        epics={EPIC: subs},
        is_parent=frozenset({EPIC}),
        open_blockers=dict(blockers or {}),
    )
    found = run_set(EPIC, issues, links, cfg.added, REGISTRY, LABELS)
    return plan(EPIC, issues, links, dict(prs or {}), found, cfg, LABELS)


def _events(result: Plan) -> list[str]:
    return [
        " ".join(part for part in (d.name, entry_name(d.key, EPIC), d.detail) if part)
        for d in result.decisions
    ]


def _row(result: Plan, key: IssueKey) -> StatusRow:
    return next(row for row in result.rows if row.key == key)


READY = PrCell(number=7, merge_ready=True, mergeable_state="clean")


class TestMemberDecisions:
    """One decision per member label rule; held members get none."""

    def test_created_analyse(self) -> None:
        result = _plan(_issues(_epic(), _at(K43, S01)))
        assert _events(result) == ["analyse 43"]
        assert result.decisions[0].state == ("analyse", S01)
        assert _row(result, K43).next == "analyse"

    def test_held_no_decision(self) -> None:
        result = _plan(
            _issues(_epic(), _at(K43, S01)), config=RunConfig(held=frozenset({K43}))
        )
        assert not result.decisions
        row = _row(result, K43)
        assert row.notes == ("held",)
        assert row.next == ""

    def test_held_spelling_case_insensitive(self) -> None:
        held = frozenset({("ME/MCP_CODER", 43)})
        result = _plan(_issues(_epic(), _at(K43, S01)), config=RunConfig(held=held))
        assert not result.decisions

    def test_final_round_without_blocker(self) -> None:
        result = _plan(_issues(_epic(), _at(K43, S01B)))
        assert _events(result) == ["final-round 43"]

    def test_awaiting_with_open_blocker_none(self) -> None:
        issues = _issues(_epic(), _at(K43, S01B, blocked_by=[O9]), _at(O9, S06))
        result = _plan(issues, blockers={K43: (O9,)})
        assert not [d for d in result.decisions if d.key == K43]

    def test_close_blocker_all_merged(self) -> None:
        issues = _issues(
            _epic(), _at(K43, S01B, blocked_by=[O9, K44]), _at(O9, S99), _at(K44, S99)
        )
        result = _plan(issues, blockers={K43: (O9, K44)})
        assert _events(result)[0] == "close-blocker 43"
        assert result.decisions[0].state == ("close-blocker", S01B, (O9, K44))

    def test_close_blocker_uncached_blocker_none(self) -> None:
        issues = _issues(_epic(), _at(K43, S01B, blocked_by=[O9, NOBODY]), _at(O9, S99))
        result = _plan(issues, blockers={K43: (O9, NOBODY)})
        assert not [d for d in result.decisions if d.key == K43]

    def test_close_blocker_other_label_none(self) -> None:
        issues = _issues(
            _epic(), _at(K43, S01B, blocked_by=[O9, K44]), _at(O9, S99), _at(K44, S04)
        )
        result = _plan(issues, blockers={K43: (O9, K44)})
        assert not [d for d in result.decisions if d.key == K43]

    def test_close_blocker_count_above_refs_none(self) -> None:
        issues = _issues(
            _epic(), _at(K43, S01B, blocked_by=[O9], blocked_by_open=2), _at(O9, S99)
        )
        result = _plan(issues, blockers={K43: (O9,)})
        assert not [d for d in result.decisions if d.key == K43]

    def test_merge_ready(self) -> None:
        result = _plan(_issues(_epic(), _at(K43, S10)), prs={K43: READY})
        assert _events(result) == ["merge 43 PR #7 ready"]
        assert _row(result, K43).pr == "#7 ready"

    def test_merge_state_ignores_readiness(self) -> None:
        issues = _issues(_epic(), _at(K43, S10))
        ready = _plan(issues, prs={K43: READY}).decisions[0]
        behind = PrCell(number=7, mergeable_state="behind")
        waiting = _plan(issues, prs={K43: behind}).decisions[0]
        assert waiting.detail == "PR #7 not ready (behind)"
        assert waiting.state == ready.state

    def test_merge_state_changes_with_pr_number(self) -> None:
        issues = _issues(_epic(), _at(K43, S10))
        first = _plan(issues, prs={K43: READY}).decisions[0]
        second = _plan(issues, prs={K43: PrCell(number=8)}).decisions[0]
        assert second.detail == "PR #8 unknown"
        assert second.state != first.state

    def test_no_pr_number_no_merge(self) -> None:
        result = _plan(_issues(_epic(), _at(K43, S10)), prs={K43: PrCell()})
        assert not result.decisions
        assert _row(result, K43).pr == ""

    def test_two_status_labels_no_decision(self) -> None:
        result = _plan(_issues(_epic(), _at(K43, S01, extra=[S04])))
        assert not result.decisions
        assert _row(result, K43).status == f"{S01},{S04}"


class TestOutsideDecisions:
    """``outside-blocker``: direct, known, no reason, not added or declined."""

    def test_new_direct_blocker(self) -> None:
        issues = _issues(_epic(), _at(K43, S04, blocked_by=[O9]), _at(O9, S01))
        result = _plan(issues, blockers={K43: (O9,)})
        assert _events(result) == ["outside-blocker owner/repo#9 (blocks 43)"]
        assert result.decisions[0].state == ("outside-blocker",)
        assert _row(result, O9).notes == ("outside",)

    def test_added_is_member(self) -> None:
        issues = _issues(_epic(), _at(K43, S04, blocked_by=[O9]), _at(O9, S01))
        result = _plan(issues, blockers={K43: (O9,)}, config=RunConfig(added=(O9,)))
        assert _events(result) == ["analyse owner/repo#9"]
        assert _row(result, O9).notes == ("added",)

    def test_declined(self) -> None:
        issues = _issues(_epic(), _at(K43, S04, blocked_by=[O9]), _at(O9, S01))
        result = _plan(
            issues, blockers={K43: (O9,)}, config=RunConfig(declined=frozenset({O9}))
        )
        assert not result.decisions
        assert _row(result, O9).notes == ("outside", "declined")

    def test_reason_not_offered(self) -> None:
        issues = _issues(
            _epic(), _at(K43, S04, blocked_by=[O9]), _at(O9, S01, extra=["Epic"])
        )
        result = _plan(issues, blockers={K43: (O9,)})
        assert not result.decisions
        assert _row(result, O9).notes == ("outside", "an epic")

    def test_indirect_not_offered(self) -> None:
        issues = _issues(
            _epic(),
            _at(K43, S04, blocked_by=[O9]),
            _at(O9, S04, blocked_by=[K44]),
            _at(K44, S01),
        )
        result = _plan(
            issues,
            blockers={K43: (O9,), O9: (K44,)},
            config=RunConfig(declined=frozenset({O9})),
        )
        assert not result.decisions

    def test_uncached_configured_blocker_pending(self) -> None:
        issues = _issues(_epic(), _at(K43, S04, blocked_by=[O9]))
        result = _plan(issues, blockers={K43: (O9,)})
        assert not result.decisions
        row = _row(result, O9)
        assert row.notes == ("outside (pending)",)
        assert row.status == "unknown"

    def test_once_cached_plain_offered(self) -> None:
        issues = _issues(_epic(), _at(K43, S04, blocked_by=[O9]), _plain(O9))
        result = _plan(issues, blockers={K43: (O9,)})
        assert _events(result) == ["outside-blocker owner/repo#9 (blocks 43)"]

    def test_unwatched_repo_blocker(self) -> None:
        issues = _issues(_epic(), _at(K43, S04, blocked_by=[NOBODY]))
        result = _plan(issues, blockers={K43: (NOBODY,)})
        assert not result.decisions
        assert _row(result, NOBODY).notes == ("outside (unwatched repo)",)


class TestOrderAndRows:
    """Work order, row content and row order."""

    def test_blocked_member_after_its_blocker(self) -> None:
        issues = _issues(_epic(), _at(K43, S01, blocked_by=[K44]), _at(K44, S01))
        result = _plan(issues, subs=(K43, K44), blockers={K43: (K44,)})
        assert _events(result) == ["analyse 44", "analyse 43"]
        assert [row.key for row in result.rows] == [K44, K43]
        assert _row(result, K44).rank == "blocks 1, critical"
        assert _row(result, K43).blockers == "44"

    def test_outside_decisions_last(self) -> None:
        issues = _issues(
            _epic(), _at(K43, S04, blocked_by=[O9]), _at(O9, S01), _at(K44, S01)
        )
        result = _plan(issues, subs=(K43, K44), blockers={K43: (O9,)})
        assert _events(result) == [
            "analyse 44",
            "outside-blocker owner/repo#9 (blocks 43)",
        ]

    def test_row_order_members_outside_unwatched(self) -> None:
        issues = _issues(_epic(BODY), _at(K43, S04, blocked_by=[O9]), _plain(O9))
        result = _plan(issues, blockers={K43: (O9,)})
        assert [row.key for row in result.rows] == [K43, O12, O9, NOBODY]
        assert _row(result, O12).status == "unknown"
        assert _row(result, NOBODY).notes == ("outside (unwatched repo)",)

    def test_member_notes(self) -> None:
        config = RunConfig(
            held=frozenset({K43}), merge_self=frozenset({K43}), added=(K43,)
        )
        result = _plan(_issues(_epic(), _at(K43, S06)), config=config)
        assert _row(result, K43).notes == ("added", "held", "merge-self")

    def test_closed_member_status(self) -> None:
        key, issue = make_linked_issue(MCP_CODER, 43, state="closed", labels=[S01])
        result = _plan(_issues(_epic(), (key, issue)))
        assert not result.decisions
        assert _row(result, K43).status == "closed"


class TestNothingLeft:
    """``waiting``: unfinished unheld members, none busy, no member decision."""

    def test_human_labels_only(self) -> None:
        issues = _issues(
            _epic(),
            _at(K43, S04, blocked_by=[O9]),
            _at(O9, S01),
            _at(K44, S01),
        )
        result = _plan(
            issues,
            subs=(K43, K44),
            blockers={K43: (O9,)},
            config=RunConfig(declined=frozenset({O9}), held=frozenset({K44})),
        )
        assert result.waiting == (("43",), ("owner/repo#9",))

    @pytest.mark.parametrize("label", [S06, S10, "status-02:awaiting-planning"])
    def test_busy_member(self, label: str) -> None:
        issues = _issues(_epic(), _at(K43, S04), _at(K44, label))
        assert _plan(issues, subs=(K43, K44)).waiting is None

    def test_pending_decision(self) -> None:
        issues = _issues(_epic(), _at(K43, S04), _at(K44, S01))
        assert _plan(issues, subs=(K43, K44)).waiting is None

    def test_every_member_finished(self) -> None:
        key, closed = make_linked_issue(MCP_CODER, 43, state="closed")
        issues = _issues(_epic(), (key, closed), _at(K44, S99))
        assert _plan(issues, subs=(K43, K44)).waiting is None

    def test_held_busy_member_ignored(self) -> None:
        issues = _issues(_epic(), _at(K43, S04), _at(K44, S06))
        config = RunConfig(held=frozenset({K44}))
        assert _plan(issues, subs=(K43, K44), config=config).waiting == (("43",), ())


class TestStatusMarkdown:
    """``status_markdown``: title, merge line, one table row per status row."""

    ROWS = (
        StatusRow(K43, "43", S10, "44", "#7 ready", "blocks 1", "merge", ("added",)),
        StatusRow(
            O9, "owner/repo#9", "unknown", "", "", "", "", ("outside (pending)",)
        ),
    )

    def test_layout(self) -> None:
        text = status_markdown("40", True, self.ROWS)
        lines = text.splitlines()
        assert lines[0] == "# Epic run 40"
        assert "merge: on" in lines
        header = "| # | entry | status | blockers | PR | rank | next | notes |"
        start = lines.index(header)
        assert lines[start + 2 :] == [
            f"| 1 | 43 | {S10} | 44 | #7 ready | blocks 1 | merge | added |",
            "| 2 | owner/repo#9 | unknown |  |  |  |  | outside (pending) |",
        ]
        assert text.endswith("\n")

    @pytest.mark.parametrize(
        ("merge", "text"), [(True, "on"), (False, "off"), (None, "config")]
    )
    def test_merge_line(self, merge: bool | None, text: str) -> None:
        assert f"merge: {text}" in status_markdown("40", merge, ()).splitlines()

    def test_deterministic(self) -> None:
        assert status_markdown("40", None, self.ROWS) == status_markdown(
            "40", None, self.ROWS
        )

    def test_pipe_escaped(self) -> None:
        row = StatusRow(K43, "43", "a|b", "", "", "", "", ())
        assert "a\\|b" in status_markdown("40", None, (row,))
