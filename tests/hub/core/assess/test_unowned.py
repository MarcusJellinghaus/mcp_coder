"""Tests for hub.core.assess.unowned: ``UnownedContributor``."""

from __future__ import annotations

import copy
from collections.abc import Sequence
from dataclasses import dataclass

import pytest

from mcp_coder.config.label_config import LabelCatalogue, catalogue_from_config
from mcp_coder.hub.core.assess import CONTRIBUTORS
from mcp_coder.hub.core.assess.base import assess_row
from mcp_coder.hub.core.assess.unowned import (
    UNOWNED_REASON,
    YOUR_TURN_UNOWNED_REASON,
    UnownedContributor,
)
from mcp_coder.hub.core.model import Attention, IssueKey, LinkIndex, RowView
from tests.hub.builders import DEFAULT_REPO, make_context, make_issue, make_row_facts
from tests.hub.catalogue_config import CATALOGUE_CONFIG

KEY: IssueKey = (DEFAULT_REPO, 1)
S01 = "status-01:created"
S01B = "status-01b:analysed-awaiting-blocker"
S02 = "status-02:awaiting-planning"
S04 = "status-04:plan-review"
S07 = "status-07:code-review"
S10 = "status-10:pr-created"
S11Q = "status-11q:issue-your-turn"
S91 = "status-91:pr-review-comments"


def _catalogue() -> LabelCatalogue:
    """Fixture catalogue with a session-eligible 01b, plus 07, 91, 10 and 11q."""
    config = copy.deepcopy(CATALOGUE_CONFIG)
    for entry in config["workflow_labels"]:
        if entry["name"] == S01B:
            entry["vscodeclaude"] = {
                "emoji": "x",
                "display_name": "X",
                "stage_short": "x",
                "commands": ["/x"],
            }
    config["workflow_labels"].extend(
        [
            {
                "internal_id": "code_review",
                "name": S07,
                "color": "aaaaaa",
                "description": "Code review",
                "category": "human_action",
                "vscodeclaude": {
                    "emoji": "x",
                    "display_name": "X",
                    "stage_short": "x",
                    "commands": ["/x"],
                },
            },
            {
                "internal_id": "pr_review_comments",
                "name": S91,
                "color": "bbbbbb",
                "description": "PR review comments",
                "category": "human_action",
                "attention": "red",
                "vscodeclaude": {
                    "emoji": "x",
                    "display_name": "X",
                    "stage_short": "x",
                    "commands": ["/x"],
                },
            },
            {
                "internal_id": "pr_created",
                "name": S10,
                "color": "cccccc",
                "description": "PR created",
                "category": "human_action",
            },
            {
                "internal_id": "issue_your_turn",
                "name": S11Q,
                "color": "34d399",
                "description": "Issue analysed: the author's turn",
                "category": "human_action",
                "vscodeclaude": {
                    "emoji": "🙋",
                    "display_name": "ISSUE YOUR TURN",
                    "stage_short": "turn",
                },
            },
        ]
    )
    return catalogue_from_config(config)


CATALOGUE = _catalogue()


@dataclass(frozen=True)
class Case:
    """One row's inputs and whether the unowned rule marks it."""

    labels: Sequence[str] = (S04,)
    assignees: Sequence[str] = ()
    state: str = "open"
    is_parent: bool = False
    selected_by: tuple[str, ...] = ("active",)
    marked: bool = False
    attention: Attention = Attention.NONE


def _row(case: Case) -> RowView:
    issue = make_issue(
        1, labels=case.labels, assignees=case.assignees, state=case.state
    )
    links = LinkIndex(is_parent=frozenset({KEY}) if case.is_parent else frozenset())
    ctx = make_context(labels=CATALOGUE, links=links)
    return assess_row(
        make_row_facts(issue),
        ctx,
        CONTRIBUTORS,
        selected_by=case.selected_by,
        stale=frozenset(),
    )


def test_contributor_spec() -> None:
    assert (UnownedContributor.name, UnownedContributor.order) == ("unowned", 170)


@pytest.mark.parametrize(
    "case",
    [
        pytest.param(Case(marked=True, attention=Attention.YELLOW), id="s04"),
        pytest.param(
            Case(labels=(S07,), marked=True, attention=Attention.YELLOW), id="s07"
        ),
        pytest.param(
            Case(labels=(S91,), marked=True, attention=Attention.RED), id="s91"
        ),
        pytest.param(Case(assignees=("me",)), id="assigned_me"),
        pytest.param(Case(assignees=("other",)), id="assigned_other"),
        pytest.param(Case(labels=(S01,)), id="s01_default"),
        pytest.param(Case(labels=(S01B,)), id="s01b"),
        pytest.param(Case(labels=(S04, "wait")), id="held"),
        pytest.param(Case(is_parent=True), id="parent"),
        pytest.param(Case(labels=(S10,)), id="s10_not_session_eligible"),
        pytest.param(Case(state="closed"), id="closed"),
        pytest.param(Case(selected_by=("all_open",)), id="context_row"),
        pytest.param(Case(labels=(S02,)), id="s02_bot"),
    ],
)
def test_unowned(case: Case) -> None:
    row = _row(case)
    assert (UNOWNED_REASON in row.attention_reasons) is case.marked
    assert row.attention is case.attention
    if case.labels == (S91,):
        assert row.attention_reasons.index(UNOWNED_REASON) > 0


@pytest.mark.parametrize(
    ("labels", "assignees", "blocked_by_open", "marked"),
    [
        ((S11Q,), (), 0, True),
        ((S11Q,), (), 1, True),
        ((S11Q, "wait"), (), 0, False),
        ((S11Q,), ("me",), 0, False),
    ],
    ids=["unassigned", "unassigned, open blocker", "unassigned, wait", "assigned me"],
)
def test_issue_your_turn_unowned(
    labels: Sequence[str], assignees: Sequence[str], blocked_by_open: int, marked: bool
) -> None:
    issue = make_issue(1, labels=labels, assignees=assignees)
    issue["blocked_by_open"] = blocked_by_open
    row = assess_row(
        make_row_facts(issue),
        make_context(labels=CATALOGUE),
        CONTRIBUTORS,
        selected_by=("active",),
        stale=frozenset(),
    )
    assert (YOUR_TURN_UNOWNED_REASON in row.attention_reasons) is marked
    assert UNOWNED_REASON not in row.attention_reasons
    assert row.attention is (Attention.YELLOW if marked else Attention.NONE)
