"""Tests for hub.core.rows.extra_labels: the ``extra_labels`` selector."""

from __future__ import annotations

import pytest

from mcp_coder.hub.core.model import AssessContext, IssueKey, Scope
from mcp_coder.hub.core.rows import ROW_SELECTORS
from mcp_coder.hub.core.rows.base import run_selectors
from mcp_coder.hub.core.rows.extra_labels import (
    EXTRA_LABELS,
    EXTRA_LABELS_KEY,
    EXTRA_LABELS_SELECTOR,
    clean_extra_labels,
    select_extra_labels,
)
from mcp_coder.hub.core.settings import Settings
from mcp_coder.mcp_workspace_github import IssueData
from tests.hub.builders import DEFAULT_REPO, make_context, make_issue

S01 = "status-01:created"
S04 = "status-04:plan-review"


def _ctx(*labels: object) -> AssessContext:
    return make_context(
        settings=Settings({"view": {"extra_labels": list(labels)}}), me="me"
    )


def _issues(*issues: IssueData) -> dict[IssueKey, IssueData]:
    return {(DEFAULT_REPO, issue["number"]): issue for issue in issues}


# ------------------------------------------------------------------ cleaning


@pytest.mark.parametrize("raw", [None, "bug", 3, {"bug": True}])
def test_clean_non_list_is_empty(raw: object) -> None:
    assert clean_extra_labels(raw) == []


def test_clean_drops_non_strings() -> None:
    assert clean_extra_labels(["bug", 4, None, "docs"]) == ["bug", "docs"]


def test_clean_drops_casefolded_duplicates_keeping_first_and_order() -> None:
    raw = ["Bug", "docs", "BUG", "bug", "Docs", "wip"]
    assert clean_extra_labels(raw) == ["Bug", "docs", "wip"]


def test_clean_accepts_tuple() -> None:
    assert clean_extra_labels(("bug", "docs")) == ["bug", "docs"]


def test_key() -> None:
    assert EXTRA_LABELS_KEY == "view.extra_labels"
    assert EXTRA_LABELS == "extra_labels"


# ------------------------------------------------------------------ selector


def test_nothing_chosen_picks_nothing() -> None:
    issues = _issues(make_issue(1, labels=["bug"]))
    assert select_extra_labels(issues, {}, {}, make_context()) == set()
    assert select_extra_labels(issues, {}, {}, _ctx()) == set()


def test_garbage_setting_picks_nothing() -> None:
    issues = _issues(make_issue(1, labels=["bug"]))
    ctx = make_context(settings=Settings({"view": {"extra_labels": "bug"}}))
    assert select_extra_labels(issues, {}, {}, ctx) == set()


def test_picks_open_issues_with_a_chosen_label_casefolded() -> None:
    issues = _issues(
        make_issue(1, labels=["Bug"]),
        make_issue(2, labels=["bug"], state="closed"),
        make_issue(3, labels=["docs"]),
        make_issue(4, labels=[S04, "BUG"]),
        make_issue(5, labels=[S01, "wip"], assignees=["other"]),
        make_issue(6),
    )
    assert select_extra_labels(issues, {}, {}, _ctx("bug", "WIP")) == {
        (DEFAULT_REPO, 1),
        (DEFAULT_REPO, 4),
        (DEFAULT_REPO, 5),
    }


def test_status_label_chosen_picks_nothing() -> None:
    issues = _issues(
        make_issue(1, labels=[S01]),
        make_issue(2, labels=[S01, "bug"]),
        make_issue(3, labels=[S04]),
    )
    assert select_extra_labels(issues, {}, {}, _ctx(S01, S04.upper())) == set()
    assert select_extra_labels(issues, {}, {}, _ctx(S01, "bug")) == {(DEFAULT_REPO, 2)}


def test_selector_spec() -> None:
    assert (EXTRA_LABELS_SELECTOR.name, EXTRA_LABELS_SELECTOR.order) == (
        EXTRA_LABELS,
        320,
    )
    assert EXTRA_LABELS_SELECTOR.scopes == {"active", "groups", "all"}
    assert ROW_SELECTORS[-1] is EXTRA_LABELS_SELECTOR


@pytest.mark.parametrize(
    ("scope", "active", "plain"),
    [
        ("active", ("active", EXTRA_LABELS), (EXTRA_LABELS,)),
        ("groups", ("active", EXTRA_LABELS), (EXTRA_LABELS,)),
        ("all", ("active", "all_open", EXTRA_LABELS), ("all_open", EXTRA_LABELS)),
    ],
)
def test_run_selectors_in_every_scope(
    scope: Scope, active: tuple[str, ...], plain: tuple[str, ...]
) -> None:
    issues = _issues(
        make_issue(1, labels=[S04, "bug"]),
        make_issue(2, labels=[S01, "bug"]),
        make_issue(3, labels=[S01]),
    )
    picked = run_selectors(ROW_SELECTORS, scope, issues, {}, _ctx("bug"))
    assert picked[(DEFAULT_REPO, 1)] == active
    assert picked[(DEFAULT_REPO, 2)] == plain
    assert ((DEFAULT_REPO, 3) in picked) is (scope == "all")
