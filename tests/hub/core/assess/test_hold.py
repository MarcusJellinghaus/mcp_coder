"""Tests for hub.core.assess.hold: ``HoldContributor`` and its reasons."""

from __future__ import annotations

import copy
from collections.abc import Sequence
from typing import Any

import pytest

from mcp_coder.config.label_config import catalogue_from_config
from mcp_coder.hub.core.assess import CONTRIBUTORS
from mcp_coder.hub.core.assess.base import RowDraft, assess_row
from mcp_coder.hub.core.assess.hold import (
    BlockerHold,
    HoldContributor,
    LabelHold,
    blocker_holds,
    issue_ref_text,
    only_blocker_holds,
)
from mcp_coder.hub.core.links import IssueRef
from mcp_coder.hub.core.model import (
    AssessContext,
    Fact,
    HoldReason,
    IssueKey,
    LinkIndex,
    PartKey,
    RowFacts,
)
from mcp_coder.hub.core.sources.sessions import (
    SESSIONS,
    SESSIONS_SUMMARY,
    SessionPart,
)
from mcp_coder.workflows.vscodeclaude.types import SessionAction, StatusRow
from tests.hub.builders import (
    DEFAULT_REPO,
    NOW,
    make_context,
    make_issue,
    make_row_facts,
)
from tests.hub.catalogue_config import CATALOGUE_CONFIG
from tests.hub.session_fixtures import make_assessment, make_session

KEY = (DEFAULT_REPO, 1)
X5: IssueKey = ("owner/x", 5)
Y7: IssueKey = ("owner/y", 7)
SUMMARY_OK: dict[PartKey[Any], Fact[Any]] = {SESSIONS_SUMMARY: Fact(1, NOW)}


def _facts(labels: Sequence[str] = (), blocked_by_open: Any = 0) -> RowFacts:
    issue = make_issue(1, labels=labels)
    issue["blocked_by_open"] = blocked_by_open
    return make_row_facts(issue)


def _draft(facts: RowFacts, ctx: AssessContext | None = None) -> RowDraft:
    draft = RowDraft()
    HoldContributor().contribute(facts, ctx or make_context(), draft)
    return draft


def test_contributor_spec() -> None:
    contributor = HoldContributor()
    assert (contributor.name, contributor.order) == ("hold", 150)


def test_issue_ref_text() -> None:
    assert issue_ref_text(X5) == "#5 (owner/x)"


@pytest.mark.parametrize(
    ("count", "blockers", "expected"),
    [
        (2, (), [BlockerHold("blocked by 2", more=2)]),
        (
            2,
            (X5, Y7),
            [
                BlockerHold("blocked by #5 (owner/x)", ref=IssueRef(X5, "open")),
                BlockerHold("blocked by #7 (owner/y)", ref=IssueRef(Y7, "open")),
            ],
        ),
        (
            3,
            (X5,),
            [
                BlockerHold("blocked by #5 (owner/x)", ref=IssueRef(X5, "open")),
                BlockerHold("+2 more", more=2),
            ],
        ),
    ],
    ids=["count only", "all refs", "more than refs"],
)
def test_blocker_holds(
    count: int, blockers: tuple[IssueKey, ...], expected: list[BlockerHold]
) -> None:
    assert blocker_holds(count, blockers) == expected


@pytest.mark.parametrize(
    ("reasons", "expected"),
    [
        ([], True),
        ([BlockerHold("blocked by 1", more=1)], True),
        (blocker_holds(3, (X5,)), True),
        ([LabelHold("wait")], False),
        ([BlockerHold("blocked by 1", more=1), LabelHold("wait")], False),
    ],
    ids=["none", "one blocker", "blockers", "label", "blocker and label"],
)
def test_only_blocker_holds(reasons: list[HoldReason], expected: bool) -> None:
    assert only_blocker_holds(reasons) is expected


def test_wait_label() -> None:
    draft = _draft(_facts(["wait"]))
    assert draft.hold_reasons == [LabelHold("wait", "cccccc", "Waiting")]
    assert draft.held is True
    assert draft.why == ["held: wait — Waiting"]


def test_label_as_written_on_the_issue() -> None:
    draft = _draft(_facts(["WAIT"]))
    assert draft.hold_reasons == [LabelHold("WAIT", "cccccc", "Waiting")]


@pytest.mark.parametrize(
    ("is_parent", "held"), [(True, False), (False, True)], ids=["parent", "no parent"]
)
def test_epic_label(is_parent: bool, held: bool) -> None:
    links = LinkIndex(is_parent=frozenset({KEY} if is_parent else set()))
    draft = _draft(_facts(["Epic"]), make_context(links=links))
    assert draft.held is held
    assert bool(draft.hold_reasons) is held


def test_epic_exemption_is_data_driven() -> None:
    config = copy.deepcopy(CATALOGUE_CONFIG)
    for label in config["ignore_labels"]:
        if label["name"] == "wait":
            label["epic"] = True
    ctx = make_context(
        labels=catalogue_from_config(config),
        links=LinkIndex(is_parent=frozenset({KEY})),
    )
    draft = _draft(_facts(["wait"]), ctx)
    assert draft.held is False
    assert not draft.hold_reasons


def test_open_blockers_in_other_repos() -> None:
    ctx = make_context(links=LinkIndex(open_blockers={KEY: (X5, Y7)}))
    draft = _draft(_facts(blocked_by_open=2), ctx)
    assert draft.held is True
    assert [r.text for r in draft.hold_reasons] == [
        "blocked by #5 (owner/x)",
        "blocked by #7 (owner/y)",
    ]
    assert draft.why == [
        "held: blocked by #5 (owner/x)",
        "held: blocked by #7 (owner/y)",
    ]


def test_more_blockers_than_refs() -> None:
    ctx = make_context(links=LinkIndex(open_blockers={KEY: (X5,)}))
    draft = _draft(_facts(blocked_by_open=3), ctx)
    assert [r.text for r in draft.hold_reasons] == [
        "blocked by #5 (owner/x)",
        "+2 more",
    ]


def test_blocker_count_without_refs() -> None:
    draft = _draft(_facts(blocked_by_open=2))
    assert [r.text for r in draft.hold_reasons] == ["blocked by 2"]
    assert draft.held is True


def test_label_and_blocker_reasons_in_order() -> None:
    draft = _draft(_facts(["wait"], blocked_by_open=1))
    assert [r.text for r in draft.hold_reasons] == ["wait", "blocked by 1"]


def test_dependencies_unknown() -> None:
    draft = _draft(_facts(blocked_by_open=None))
    assert draft.why == ["dependencies unknown"]
    assert draft.held is False
    assert not draft.hold_reasons


def test_blocks_line() -> None:
    ctx = make_context(links=LinkIndex(blocking={KEY: (X5, Y7)}))
    draft = _draft(_facts(), ctx)
    assert draft.why == ["blocks #5 (owner/x), #7 (owner/y)"]
    assert draft.held is False


def test_runs_on_context_rows() -> None:
    draft = RowDraft(context=True)
    HoldContributor().contribute(_facts(["wait"]), make_context(), draft)
    assert draft.held is True


def _status_row() -> StatusRow:
    return StatusRow(
        repo_full_name=DEFAULT_REPO,
        number=1,
        folder="C:/w/repo_1",
        kind=SessionAction.KEEP_ACTIVE,
        status="status-04:plan-review",
        git="Clean",
        vscode="Running (title)",
        action="(active)",
    )


def test_held_row_without_session_through_contributors() -> None:
    row = assess_row(
        _facts(["wait", "status-04:plan-review"]),
        make_context(global_facts=SUMMARY_OK),
        CONTRIBUTORS,
        selected_by=("active",),
        stale=frozenset(),
    )
    assert row.held is True
    assert row.hold_reasons == (LabelHold("wait", "cccccc", "Waiting"),)
    assert row.next_action == "on hold: label wait"


def test_held_row_with_session_keeps_its_session_text() -> None:
    ctx = make_context(status_rows={KEY: _status_row()}, global_facts=SUMMARY_OK)
    folder = "C:/w/repo_1"
    part = SessionPart(make_session(1, folder=folder), make_assessment(folder), False)
    facts = make_row_facts(
        make_issue(1, labels=["wait"]),
        parts={SESSIONS.name: Fact((part,), NOW)},
    )
    row = assess_row(
        facts,
        ctx,
        CONTRIBUTORS,
        selected_by=("active",),
        stale=frozenset(),
    )
    assert row.held is True
    assert row.next_action == "continue in VS Code"
