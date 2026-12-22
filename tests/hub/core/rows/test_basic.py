"""Tests for hub.core.rows.basic: the ``active`` and ``all_open`` selectors."""

from __future__ import annotations

from collections.abc import Sequence

import pytest

from mcp_coder.config.label_config import LabelCatalogue
from mcp_coder.hub.core.assess.base import assess_row
from mcp_coder.hub.core.model import AssessContext, IssueKey
from mcp_coder.hub.core.rows import ROW_SELECTORS
from mcp_coder.hub.core.rows.base import run_selectors
from mcp_coder.hub.core.rows.basic import (
    ACTIVE_SELECTOR,
    ALL_OPEN_SELECTOR,
    is_active_status,
    select_active,
    select_all_open,
)
from mcp_coder.hub.core.rows.extra_labels import EXTRA_LABELS_SELECTOR
from mcp_coder.hub.core.rows.favourites import (
    FAVOURITES_SELECTOR,
    LOCAL_FAVOURITES_SELECTOR,
)
from mcp_coder.hub.core.rows.group_members import GROUP_MEMBERS_SELECTOR
from mcp_coder.hub.core.rows.merged import KEPT_MERGED_SELECTOR
from mcp_coder.mcp_workspace_github import IssueData
from mcp_coder.workflows.vscodeclaude.types import SessionAction, StatusRow
from tests.hub.builders import DEFAULT_REPO, make_context, make_issue, make_row_facts

S01 = "status-01:created"
S01B = "status-01b:analysed-awaiting-blocker"
S04 = "status-04:plan-review"


def _status_row(number: int, folder: str | None = "C:/w/repo_1") -> StatusRow:
    return StatusRow(
        repo_full_name=DEFAULT_REPO,
        number=number,
        folder=folder,
        kind=SessionAction.DELETE,
        status="(Closed) status-04:plan-review",
        git="Clean",
        vscode="Closed (no_match)",
        action="Delete",
    )


def _issues(*issues: IssueData) -> dict[IssueKey, IssueData]:
    return {(DEFAULT_REPO, issue["number"]): issue for issue in issues}


def _active(issues: dict[IssueKey, IssueData], ctx: AssessContext) -> set[IssueKey]:
    return select_active(issues, {}, {}, ctx)


@pytest.mark.parametrize(
    ("labels", "active"),
    [
        ((), True),
        ((S01,), False),
        ((S01B,), True),
        (("status-99:unknown",), True),
        ((S01, S04), True),
    ],
)
def test_is_active_status(
    labels: Sequence[str], active: bool, catalogue: LabelCatalogue
) -> None:
    assert is_active_status(labels, catalogue) is active


def test_active_picks_open_issues_with_an_active_status() -> None:
    issues = _issues(
        make_issue(1, labels=[S04]),
        make_issue(2, labels=[S04], state="closed"),
        make_issue(3, labels=[S01]),
        make_issue(5, labels=["bug", S01B]),
    )
    assert _active(issues, make_context()) == {(DEFAULT_REPO, 1), (DEFAULT_REPO, 5)}


def test_active_picks_open_issues_without_a_status_label() -> None:
    issues = _issues(
        make_issue(1),
        make_issue(2, labels=["bug"]),
        make_issue(3, state="closed"),
    )
    assert _active(issues, make_context()) == {(DEFAULT_REPO, 1), (DEFAULT_REPO, 2)}


@pytest.mark.parametrize(
    ("me", "assignees", "state", "picked"),
    [
        ("me", ["me"], "open", True),
        ("Me", ["ME"], "open", True),
        ("me", ["me"], "closed", False),
        ("me", ["other"], "open", False),
        (None, ["me"], "open", False),
    ],
)
def test_default_status_assigned_to_me(
    me: str | None, assignees: list[str], state: str, picked: bool
) -> None:
    issues = _issues(make_issue(1, labels=[S01], assignees=assignees, state=state))
    assert bool(_active(issues, make_context(me=me))) is picked


@pytest.mark.parametrize(
    ("labels", "assignees", "state", "picked"),
    [
        (["Epic", S01], ["me"], "open", True),
        (["Epic", S04], [], "open", False),
        (["epic", S04], ["other"], "open", False),
        (["Epic"], ["me"], "open", True),
        (["Epic"], [], "open", False),
        (["Epic"], ["other"], "open", False),
        (["Epic", S04], ["me"], "closed", False),
    ],
    ids=[
        "default_status_mine",
        "active_status_unassigned",
        "active_status_other",
        "no_status_mine",
        "no_status_unassigned",
        "no_status_other",
        "closed_mine",
    ],
)
def test_ignore_status_issue_is_picked_only_when_open_and_mine(
    labels: list[str], assignees: list[str], state: str, picked: bool
) -> None:
    issues = _issues(make_issue(1, labels=labels, assignees=assignees, state=state))
    assert bool(_active(issues, make_context(me="me"))) is picked


def test_ignore_status_issue_with_a_status_row_is_picked() -> None:
    issues = _issues(make_issue(1, labels=["Epic", S04]))
    ctx = make_context(status_rows={(DEFAULT_REPO, 1): _status_row(1)})
    assert _active(issues, ctx) == {(DEFAULT_REPO, 1)}


def test_closed_issue_with_a_status_row_is_picked() -> None:
    issues = _issues(make_issue(1, labels=[S04], state="closed"))
    ctx = make_context(status_rows={(DEFAULT_REPO, 1): _status_row(1)})
    assert _active(issues, ctx) == {(DEFAULT_REPO, 1)}


def test_status_row_without_cached_issue_is_no_row() -> None:
    issues = _issues(make_issue(1, labels=[S04]))
    ctx = make_context(
        status_rows={
            (DEFAULT_REPO, 1): _status_row(1),
            (DEFAULT_REPO, 9): _status_row(9),
        }
    )
    picked = run_selectors(ROW_SELECTORS, "active", issues, {}, ctx)
    assert picked == {(DEFAULT_REPO, 1): ("active",)}


def test_all_open_picks_open_issues_only() -> None:
    issues = _issues(
        make_issue(1, labels=[S04]),
        make_issue(2, state="closed"),
        make_issue(3),
    )
    assert select_all_open(issues, {}, {}, make_context()) == {
        (DEFAULT_REPO, 1),
        (DEFAULT_REPO, 3),
    }


def test_selector_specs() -> None:
    assert ROW_SELECTORS == [
        ACTIVE_SELECTOR,
        KEPT_MERGED_SELECTOR,
        GROUP_MEMBERS_SELECTOR,
        ALL_OPEN_SELECTOR,
        FAVOURITES_SELECTOR,
        LOCAL_FAVOURITES_SELECTOR,
        EXTRA_LABELS_SELECTOR,
    ]
    assert (ACTIVE_SELECTOR.name, ACTIVE_SELECTOR.order) == ("active", 100)
    assert ACTIVE_SELECTOR.scopes == {"active", "groups", "all"}
    assert (ALL_OPEN_SELECTOR.name, ALL_OPEN_SELECTOR.order) == ("all_open", 200)
    assert ALL_OPEN_SELECTOR.scopes == {"all"}


def test_all_scope_rows_not_picked_by_active_are_context_rows() -> None:
    active_issue = make_issue(1, labels=[S04])
    plain_issue = make_issue(2, labels=[S01])
    issues = _issues(active_issue, plain_issue)
    ctx = make_context()
    picked = run_selectors(ROW_SELECTORS, "all", issues, {}, ctx)
    assert picked == {
        (DEFAULT_REPO, 1): ("active", "all_open"),
        (DEFAULT_REPO, 2): ("all_open",),
    }
    rows = {
        key: assess_row(
            make_row_facts(issues[key]), ctx, [], selected_by=names, stale=frozenset()
        )
        for key, names in picked.items()
    }
    assert rows[(DEFAULT_REPO, 1)].context is False
    assert rows[(DEFAULT_REPO, 2)].context is True
    assert run_selectors(ROW_SELECTORS, "active", issues, {}, ctx) == {
        (DEFAULT_REPO, 1): ("active",)
    }
