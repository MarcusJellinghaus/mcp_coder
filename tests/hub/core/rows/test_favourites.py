"""Tests for hub.core.rows.favourites: the ``favourites`` selector."""

from __future__ import annotations

import dataclasses
from typing import Any

import pytest

from mcp_coder.hub.core.model import AssessContext, IssueKey, Scope
from mcp_coder.hub.core.rows import ROW_SELECTORS
from mcp_coder.hub.core.rows.base import run_selectors
from mcp_coder.hub.core.rows.favourites import (
    FAVOURITES,
    FAVOURITES_SELECTOR,
    is_favourite,
    select_favourites,
)
from mcp_coder.mcp_workspace_github import IssueData
from tests.hub.conftest import (
    DEFAULT_REPO,
    make_catalogue,
    make_context,
    make_issue,
    make_row,
)

S01 = "status-01:created"
S04 = "status-04:plan-review"


def _ctx(**overrides: Any) -> AssessContext:
    catalogue = dataclasses.replace(
        make_catalogue(), favourite_labels=frozenset({"favourite"})
    )
    return make_context(labels=catalogue, **overrides)


def _issues(*issues: IssueData) -> dict[IssueKey, IssueData]:
    return {(DEFAULT_REPO, issue["number"]): issue for issue in issues}


def test_picks_open_favourites_only() -> None:
    issues = _issues(
        make_issue(1, labels=["Favourite"]),
        make_issue(2, labels=["favourite"], state="closed"),
        make_issue(3, labels=[S04]),
        make_issue(4, labels=[S01, "favourite"]),
        make_issue(5, labels=["wait", "FAVOURITE"]),
    )
    assert select_favourites(issues, {}, {}, _ctx()) == {
        (DEFAULT_REPO, 1),
        (DEFAULT_REPO, 4),
        (DEFAULT_REPO, 5),
    }


def test_empty_favourite_labels_picks_nothing() -> None:
    issues = _issues(make_issue(1, labels=["favourite"]))
    assert select_favourites(issues, {}, {}, make_context()) == set()


@pytest.mark.parametrize("scope", ["active", "groups", "all"])
def test_runs_in_every_scope(scope: Scope) -> None:
    issues = _issues(make_issue(1, labels=[S01, "favourite"]))
    picked = run_selectors(ROW_SELECTORS, scope, issues, {}, _ctx())
    assert picked[(DEFAULT_REPO, 1)][-1] == FAVOURITES
    assert FAVOURITES_SELECTOR.scopes == {"active", "groups", "all"}


def test_active_favourite_is_selected_by_both() -> None:
    issues = _issues(
        make_issue(1, labels=[S04, "favourite"]),
        make_issue(2, labels=[S01, "favourite"]),
    )
    picked = run_selectors(ROW_SELECTORS, "active", issues, {}, _ctx())
    assert picked == {
        (DEFAULT_REPO, 1): ("active", FAVOURITES),
        (DEFAULT_REPO, 2): (FAVOURITES,),
    }


def test_selector_spec() -> None:
    assert (FAVOURITES_SELECTOR.name, FAVOURITES_SELECTOR.order) == (FAVOURITES, 300)
    assert FAVOURITES == "favourites"


def test_is_favourite() -> None:
    assert is_favourite(make_row(selected_by=("active", FAVOURITES))) is True
    assert is_favourite(make_row(selected_by=(FAVOURITES,))) is True
    assert is_favourite(make_row(selected_by=("active",))) is False
