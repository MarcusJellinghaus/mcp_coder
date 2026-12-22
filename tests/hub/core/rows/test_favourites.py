"""Tests for hub.core.rows.favourites: label and local favourite selectors."""

from __future__ import annotations

from typing import Any

import pytest

from mcp_coder.config.label_config import catalogue_from_config
from mcp_coder.hub.core.model import (
    AssessContext,
    HubSnapshot,
    IssueKey,
    RepoName,
    RepoState,
    Scope,
)
from mcp_coder.hub.core.rows import ROW_SELECTORS
from mcp_coder.hub.core.rows.base import run_selectors
from mcp_coder.hub.core.rows.favourites import (
    FAVOURITE_SELECTORS,
    FAVOURITES,
    FAVOURITES_SELECTOR,
    LOCAL_FAVOURITES,
    LOCAL_FAVOURITES_SELECTOR,
    format_key,
    is_favourite,
    is_local_favourite,
    prune_local_favourites,
    select_favourites,
    select_local_favourites,
    toggle_local_favourite,
)
from mcp_coder.hub.core.settings import Settings
from mcp_coder.mcp_workspace_github import IssueData
from tests.hub.builders import (
    DEFAULT_REPO,
    NOW,
    make_context,
    make_issue,
    make_registry,
    make_row,
    make_snapshot,
)
from tests.hub.catalogue_config import CATALOGUE_CONFIG

S01 = "status-01:created"
S04 = "status-04:plan-review"


def _ctx(**overrides: Any) -> AssessContext:
    pinned = {
        "name": "Favourite",
        "color": "fbca04",
        "description": "d",
        "pinned": True,
    }
    catalogue = catalogue_from_config({**CATALOGUE_CONFIG, "hub_labels": [pinned]})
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
    assert FAVOURITES == "pinned"


def test_is_favourite() -> None:
    assert is_favourite(make_row(selected_by=("active", FAVOURITES))) is True
    assert is_favourite(make_row(selected_by=(FAVOURITES,))) is True
    assert is_favourite(make_row(selected_by=("active",))) is False


@pytest.mark.parametrize(
    ("selected_by", "favourite", "local"),
    [
        ((FAVOURITES,), True, False),
        ((LOCAL_FAVOURITES,), True, True),
        (("active", FAVOURITES, LOCAL_FAVOURITES), True, True),
        (("active",), False, False),
        ((), False, False),
    ],
    ids=["label only", "local only", "both", "neither", "empty"],
)
def test_is_favourite_covers_both_kinds(
    selected_by: tuple[str, ...], favourite: bool, local: bool
) -> None:
    row = make_row(selected_by=selected_by)
    assert is_favourite(row) is favourite
    assert is_local_favourite(row) is local


def test_favourite_selector_names() -> None:
    assert LOCAL_FAVOURITES == "starred"
    assert frozenset({FAVOURITES, LOCAL_FAVOURITES}) == FAVOURITE_SELECTORS


# --------------------------------------------------------------- key helpers


def test_format_key() -> None:
    assert format_key(("o/r", 5)) == "o/r#5"


def test_toggle_local_favourite_adds_once() -> None:
    first = toggle_local_favourite([], ("o/r", 5), True)
    assert first == ["o/r#5"]
    assert toggle_local_favourite(first, ("o/r", 5), True) == ["o/r#5"]
    assert toggle_local_favourite(["a/b#1"], ("o/r", 5), True) == ["a/b#1", "o/r#5"]


def test_toggle_local_favourite_add_is_case_insensitive() -> None:
    assert toggle_local_favourite(["O/R#5"], ("o/r", 5), True) == ["o/r#5"]


def test_toggle_local_favourite_removes() -> None:
    old = ["a/b#1", "O/R#5", "c/d#2"]
    assert toggle_local_favourite(old, ("o/r", 5), False) == ["a/b#1", "c/d#2"]
    assert toggle_local_favourite(["a/b#1"], ("o/r", 5), False) == ["a/b#1"]


@pytest.mark.parametrize("old", [None, "junk", 3, ["bad", 4]])
def test_toggle_local_favourite_on_garbage(old: object) -> None:
    assert toggle_local_favourite(old, ("o/r", 5), True) == ["o/r#5"]
    assert toggle_local_favourite(old, ("o/r", 5), False) == []


# --------------------------------------------------------- local selector


def _local_ctx(*entries: object) -> AssessContext:
    return make_context(
        settings=Settings({"favourites": {"local": list(entries)}}), me="me"
    )


def test_local_selector_picks_open_listed_issues() -> None:
    issues = _issues(
        make_issue(1, labels=[S01]),
        make_issue(2, state="closed"),
        make_issue(3, labels=[S04]),
        make_issue(4),
    )
    ctx = _local_ctx(
        f"{DEFAULT_REPO}#1", f"{DEFAULT_REPO}#2", f"{DEFAULT_REPO}#4", "owner/repo#9"
    )
    assert select_local_favourites(issues, {}, {}, ctx) == {
        (DEFAULT_REPO, 1),
        (DEFAULT_REPO, 4),
    }


def test_local_selector_maps_casefolded_repo_to_registry_spelling() -> None:
    issues = _issues(make_issue(1))
    ctx = _local_ctx("OWNER/Repo#1")
    assert select_local_favourites(issues, {}, {}, ctx) == {(DEFAULT_REPO, 1)}


def test_local_selector_ignores_unknown_repo_and_garbage() -> None:
    issues = _issues(make_issue(1))
    ctx = _local_ctx("someone/else#1", 5, "bad")
    assert select_local_favourites(issues, {}, {}, ctx) == set()


def test_local_selector_without_setting_picks_nothing() -> None:
    issues = _issues(make_issue(1))
    assert select_local_favourites(issues, {}, {}, make_context()) == set()


def test_local_selector_tolerates_non_list_setting() -> None:
    issues = _issues(make_issue(1))
    ctx = make_context(settings=Settings({"favourites": {"local": "owner/repo#1"}}))
    assert select_local_favourites(issues, {}, {}, ctx) == set()


def test_local_selector_spec() -> None:
    assert LOCAL_FAVOURITES_SELECTOR in ROW_SELECTORS
    assert (LOCAL_FAVOURITES_SELECTOR.name, LOCAL_FAVOURITES_SELECTOR.order) == (
        LOCAL_FAVOURITES,
        310,
    )
    assert LOCAL_FAVOURITES_SELECTOR.scopes == {"active", "groups", "all"}


@pytest.mark.parametrize("scope", ["active", "groups", "all"])
def test_local_favourite_at_default_status_is_picked(scope: Scope) -> None:
    issues = _issues(make_issue(1, labels=[S01]), make_issue(2, labels=[S01]))
    picked = run_selectors(
        ROW_SELECTORS, scope, issues, {}, _local_ctx(f"{DEFAULT_REPO}#1")
    )
    assert LOCAL_FAVOURITES in picked[(DEFAULT_REPO, 1)]
    if scope != "all":
        assert (DEFAULT_REPO, 2) not in picked


def test_run_selectors_active_scope_local_favourite() -> None:
    issues = _issues(
        make_issue(1, labels=[S01]),
        make_issue(2, labels=[S04]),
        make_issue(3, labels=[S01]),
    )
    ctx = _local_ctx(f"{DEFAULT_REPO}#1", f"{DEFAULT_REPO}#2")
    picked = run_selectors(ROW_SELECTORS, "active", issues, {}, ctx)
    assert picked == {
        (DEFAULT_REPO, 1): (LOCAL_FAVOURITES,),
        (DEFAULT_REPO, 2): ("active", LOCAL_FAVOURITES),
    }


# ------------------------------------------------------------------ prune

FETCHED = RepoState(last_fetched=NOW)
NO_OPEN_PRS = {"owner/repo": frozenset[int]()}
"""The repo's open-PR list was fetched and holds no PR."""


def _prune_snapshot(repos: dict[str, RepoState], *issues: IssueData) -> HubSnapshot:
    """Return a snapshot of ``issues`` (all of ``owner/repo``) with these repo states."""
    return make_snapshot(
        issues=_issues(*issues),
        repos={RepoName(name): state for name, state in repos.items()},
    )


def test_prune_keeps_open_removes_closed_and_missing() -> None:
    snapshot = _prune_snapshot(
        {"repo": FETCHED}, make_issue(1), make_issue(2, state="closed")
    )
    stored = ["owner/repo#1", "owner/repo#2", "owner/repo#3"]
    assert prune_local_favourites(
        stored, snapshot, make_registry("repo"), NO_OPEN_PRS
    ) == ["owner/repo#1"]


def test_prune_matches_repo_casefolded() -> None:
    snapshot = _prune_snapshot({"repo": FETCHED}, make_issue(1))
    stored = ["OWNER/Repo#1", "OWNER/Repo#2"]
    assert prune_local_favourites(
        stored, snapshot, make_registry("repo"), NO_OPEN_PRS
    ) == ["OWNER/Repo#1"]


def test_prune_keeps_hidden_repo() -> None:
    snapshot = _prune_snapshot({}, make_issue(1, state="closed"))
    stored = ["owner/repo#1", "owner/repo#9"]
    assert prune_local_favourites(stored, snapshot, make_registry("repo")) == stored


def test_prune_keeps_unconfigured_repo() -> None:
    snapshot = _prune_snapshot({"repo": FETCHED})
    stored = ["someone/else#1"]
    assert prune_local_favourites(stored, snapshot, make_registry("repo")) == stored


@pytest.mark.parametrize(
    "state",
    [RepoState(last_fetched=None), RepoState(last_fetched=NOW, error="x")],
    ids=["not fetched", "error"],
)
def test_prune_keeps_untrusted_repo(state: RepoState) -> None:
    snapshot = _prune_snapshot({"repo": state}, make_issue(1, state="closed"))
    stored = ["owner/repo#1", "owner/repo#2"]
    assert prune_local_favourites(stored, snapshot, make_registry("repo")) == stored


def test_prune_keeps_malformed_entry() -> None:
    snapshot = _prune_snapshot({"repo": FETCHED})
    assert prune_local_favourites(["bad"], snapshot, make_registry("repo")) == ["bad"]


def test_prune_preserves_order() -> None:
    snapshot = _prune_snapshot(
        {"repo": FETCHED}, make_issue(3), make_issue(1), make_issue(2, state="closed")
    )
    stored = ["owner/repo#3", "owner/repo#2", "other/x#5", "owner/repo#1"]
    assert prune_local_favourites(
        stored, snapshot, make_registry("repo"), NO_OPEN_PRS
    ) == [
        "owner/repo#3",
        "other/x#5",
        "owner/repo#1",
    ]


def test_prune_keeps_open_pr_entry() -> None:
    snapshot = _prune_snapshot({"repo": FETCHED})
    stored = ["owner/repo#7"]
    open_prs = {"owner/repo": frozenset({7})}
    assert (
        prune_local_favourites(stored, snapshot, make_registry("repo"), open_prs)
        == stored
    )


def test_prune_drops_pr_entry_missing_from_fetched_list() -> None:
    snapshot = _prune_snapshot({"repo": FETCHED})
    stored = ["owner/repo#7", "owner/repo#8"]
    open_prs = {"owner/repo": frozenset({7})}
    assert prune_local_favourites(
        stored, snapshot, make_registry("repo"), open_prs
    ) == ["owner/repo#7"]


@pytest.mark.parametrize(
    "open_prs",
    [None, {}, {"owner/other": frozenset({7})}],
    ids=["no lists", "empty", "other repo only"],
)
def test_prune_keeps_pr_entry_without_a_list_for_its_repo(
    open_prs: dict[str, frozenset[int]] | None,
) -> None:
    snapshot = _prune_snapshot({"repo": FETCHED})
    stored = ["owner/repo#7"]
    assert (
        prune_local_favourites(stored, snapshot, make_registry("repo"), open_prs)
        == stored
    )


def test_prune_drops_closed_issue_entry_when_list_lacks_it() -> None:
    snapshot = _prune_snapshot({"repo": FETCHED}, make_issue(2, state="closed"))
    stored = ["owner/repo#2"]
    open_prs = {"owner/repo": frozenset({7})}
    assert (
        prune_local_favourites(stored, snapshot, make_registry("repo"), open_prs) == []
    )


def test_prune_matches_open_pr_list_casefolded() -> None:
    snapshot = _prune_snapshot({"repo": FETCHED})
    stored = ["OWNER/Repo#7", "OWNER/Repo#8"]
    open_prs = {"owner/repo": frozenset({7})}
    assert prune_local_favourites(
        stored, snapshot, make_registry("repo"), open_prs
    ) == ["OWNER/Repo#7"]
