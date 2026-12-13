"""Tests for the PR-row stage of ``build_snapshot``: the Pull requests without issue group."""

from __future__ import annotations

import dataclasses
from typing import Any

from mcp_coder.hub.core.assess import CONTRIBUTORS
from mcp_coder.hub.core.assess.pr_cell import PR_CELL
from mcp_coder.hub.core.columns.basic import REPO_COLUMN, TITLE_COLUMN
from mcp_coder.hub.core.columns.pr import PR_COLUMN
from mcp_coder.hub.core.groups import (
    FAVOURITES_KEY,
    PR_GROUP_KEY,
    PR_GROUP_LABEL,
    FlatGrouper,
)
from mcp_coder.hub.core.model import Attention, Fact, HubSnapshot, IssueKey
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.publish import PublishInputs, Registries, build_snapshot
from mcp_coder.hub.core.rows import ROW_SELECTORS
from mcp_coder.hub.core.rows.favourites import LOCAL_FAVOURITES
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.sources.pr_health import (
    OPEN_PRS,
    PR,
    UNLINKED_PRS,
    OpenPrs,
    PrRowData,
)
from mcp_coder.hub.core.state import StateView
from mcp_coder.hub.core.view_modes import VIEW_MODES
from mcp_coder.workflows.pr_health.assess import PrHealth
from tests.hub.builders import NOW, issue_facts, make_registry, select_all

REGISTRY = make_registry("a", "b")
KEY_A = ("owner/a", 1)
KEY_B = ("owner/b", 2)
PR_A7 = ("owner/a", 7)
PR_A8 = ("owner/a", 8)
PR_B9 = ("owner/b", 9)

HEALTH_7 = PrHealth(
    issue_number=1,
    branch="1-fix",
    branch_status="linked",
    pr_number=7,
    pr_author="me",
    head_sha="abc123",
    draft=False,
    base_branch="main",
    mergeable_state="clean",
    ci_status="in_progress",
    ci_conclusion=None,
    author_trusted=True,
    alerts=(),
    alerts_final=True,
    trusted_feedback=False,
    untrusted_feedback=(),
)


def _pr(key: IssueKey, selected_by: tuple[str, ...] = (UNLINKED_PRS,)) -> PrRowData:
    repo, number = key
    return PrRowData(
        key=key,
        title=f"PR {number}",
        url=f"https://github.com/{repo}/pull/{number}",
        author="alice",
        assignees=(),
        draft=False,
        head_branch=f"fix-{number}",
        selected_by=selected_by,
        for_issues=(),
        health=None,
        error=None,
    )


def _state(
    prs: tuple[PrRowData, ...] | None,
    row_facts: dict[str, dict[Any, Fact[Any]]] | None = None,
) -> StateView:
    issues = {**issue_facts(1, repo="owner/a"), **issue_facts(2, repo="owner/b")}
    global_facts: dict[str, dict[Any, Fact[Any]]] = {}
    if prs is not None:
        global_facts["pr_health"] = {OPEN_PRS: Fact(OpenPrs(prs, {}), NOW)}
    return StateView(
        issues=issues,
        row_facts=row_facts or {},
        global_facts=global_facts,
        memory={},
        sources={},
        cycles={},
        repo_fetched={},
        repo_errors={},
    )


def _registries() -> Registries:
    return Registries(
        selectors=[select_all(scopes=("active", "groups", "all")), *ROW_SELECTORS],
        contributors=list(CONTRIBUTORS),
        view_modes=VIEW_MODES,
        link_builders=[],
        grouper=FlatGrouper(),
        segments=[],
        columns=[REPO_COLUMN, TITLE_COLUMN, PR_COLUMN],
    )


def _publish(state: StateView, settings: dict[str, Any] | None = None) -> HubSnapshot:
    inputs = PublishInputs(
        state=state,
        registry=REGISTRY,
        config_error=None,
        settings=Settings(settings or {}),
        options=HubOptions(),
        now=NOW,
    )
    snapshot, _ = build_snapshot(inputs, _registries())
    return snapshot


def _children(snapshot: HubSnapshot, key: Any) -> list[IssueKey]:
    group = next(g for g in snapshot.groups if g.key == key)
    return [child.key for child in group.children]


def test_pr_rows_land_in_the_last_group() -> None:
    snapshot = _publish(_state((_pr(PR_A7), _pr(PR_B9))))
    keys = [group.key for group in snapshot.groups]
    assert keys == [KEY_A, KEY_B, PR_GROUP_KEY]
    last = snapshot.groups[-1]
    assert last.label == PR_GROUP_LABEL
    assert last.row is None
    assert last.summary is None
    assert [child.key for child in last.children] == [PR_A7, PR_B9]
    assert all(child.kind == "pr" for child in last.children)
    assert {row.key for row in snapshot.scope_rows} >= {PR_A7, PR_B9}
    assert {row.key for row in snapshot.rows} >= {PR_A7, PR_B9}


def test_pr_rows_are_rendered() -> None:
    snapshot = _publish(_state((_pr(PR_A7),)))
    row = next(r for r in snapshot.rows if r.key == PR_A7)
    assert row.render["title"].text == "PR 7"
    assert row.render["pr"].text == "#7"


def test_issue_pr_and_open_pr_never_in_both_places() -> None:
    row_facts = {PR.name: {KEY_A: Fact(HEALTH_7, NOW)}}
    snapshot = _publish(_state((_pr(PR_A8),), row_facts))
    issue_row = next(r for r in snapshot.rows if r.key == KEY_A)
    cell = issue_row.cells.get(PR_CELL)
    assert cell is not None
    assert cell.number == 7
    assert _children(snapshot, PR_GROUP_KEY) == [PR_A8]
    assert PR_A7 not in {row.key for row in snapshot.scope_rows}


def test_favourite_pr_row_is_lifted_and_emptied_group_dropped() -> None:
    settings = {"favourites": {"local": ["owner/a#7"]}}
    snapshot = _publish(_state((_pr(PR_A7),)), settings)
    first = snapshot.groups[0]
    assert first.key == FAVOURITES_KEY
    assert _children(snapshot, FAVOURITES_KEY) == [PR_A7]
    assert PR_GROUP_KEY not in [group.key for group in snapshot.groups]
    row = next(r for r in snapshot.rows if r.key == PR_A7)
    assert row.selected_by == (UNLINKED_PRS, LOCAL_FAVOURITES)


def test_favourite_pr_row_leaves_other_pr_rows_in_pr_group() -> None:
    settings = {"favourites": {"local": ["owner/a#7"]}}
    snapshot = _publish(_state((_pr(PR_A7), _pr(PR_A8))), settings)
    assert snapshot.groups[0].key == FAVOURITES_KEY
    assert snapshot.groups[-1].key == PR_GROUP_KEY
    assert _children(snapshot, PR_GROUP_KEY) == [PR_A8]


def test_favourite_only_pr_row_hidden_with_show_favourites_off() -> None:
    settings: dict[str, Any] = {
        "favourites": {"local": ["owner/a#7"]},
        "filters": {"show_favourites": False},
    }
    snapshot = _publish(_state((_pr(PR_A7, selected_by=()), _pr(PR_A8))), settings)
    assert PR_A7 not in {row.key for row in snapshot.rows}
    assert PR_A7 in {row.key for row in snapshot.scope_rows}
    assert _children(snapshot, PR_GROUP_KEY) == [PR_A8]


def test_pr_rows_not_dimmed_in_next_tasks_in_groups() -> None:
    snapshot = _publish(_state((_pr(PR_A7),)), {"view_mode": "next_in_groups"})
    pr_row = next(r for r in snapshot.scope_rows if r.key == PR_A7)
    issue_row = next(r for r in snapshot.scope_rows if r.key == KEY_A)
    assert pr_row.dimmed is False
    assert issue_row.dimmed is True
    assert not any(cell.grey for cell in pr_row.render.values())


def test_no_open_prs_fact_gives_no_pr_group() -> None:
    snapshot = _publish(_state(None))
    assert [group.key for group in snapshot.groups] == [KEY_A, KEY_B]
    assert all(row.kind == "issue" for row in snapshot.scope_rows)


def test_empty_open_prs_gives_no_pr_group() -> None:
    snapshot = _publish(_state(()))
    assert [group.key for group in snapshot.groups] == [KEY_A, KEY_B]


def test_pr_row_of_hidden_repo_is_not_listed() -> None:
    settings = {"repos": {"b": {"show": False}}}
    snapshot = _publish(_state((_pr(PR_A7), _pr(PR_B9))), settings)
    assert PR_B9 not in {row.key for row in snapshot.scope_rows}
    assert _children(snapshot, PR_GROUP_KEY) == [PR_A7]


def _red_pr(key: IssueKey) -> PrRowData:
    """Return a PR row whose untrusted author makes it dark red."""
    health = dataclasses.replace(
        HEALTH_7, pr_number=key[1], pr_author="eve", author_trusted=False
    )
    return dataclasses.replace(_pr(key), health=health)


def test_red_pr_row_gives_the_pr_group_its_attention() -> None:
    snapshot = _publish(_state((_red_pr(PR_A7), _pr(PR_A8))))
    group = next(g for g in snapshot.groups if g.key == PR_GROUP_KEY)
    assert group.attention == Attention.DARK_RED
    assert group.attention_lines == ("a#7 PR 7 — untrusted PR author @eve",)


def test_red_favourite_row_gives_the_favourites_group_its_attention() -> None:
    settings = {"favourites": {"local": ["owner/a#7"]}}
    snapshot = _publish(_state((_red_pr(PR_A7), _pr(PR_A8))), settings)
    favourites = snapshot.groups[0]
    assert favourites.key == FAVOURITES_KEY
    assert favourites.attention == Attention.DARK_RED
    assert len(favourites.attention_lines) == 1
    pr_group = next(g for g in snapshot.groups if g.key == PR_GROUP_KEY)
    assert pr_group.attention == Attention.NONE
    assert pr_group.attention_lines == ()


def test_column_filter_applies_to_pr_rows() -> None:
    settings = {"column_filters": {"repo": ["b"]}}
    snapshot = _publish(_state((_pr(PR_A7), _pr(PR_B9))), settings)
    assert _children(snapshot, PR_GROUP_KEY) == [PR_A7]
    assert PR_B9 in {row.key for row in snapshot.scope_rows}
