"""Tests for hub.core.rows.merged: the ``kept_merged`` selector."""

from __future__ import annotations

from typing import Any

import pytest

from mcp_coder.config.label_config import catalogue_from_config
from mcp_coder.hub.core.assess.session_action import is_merged_issue
from mcp_coder.hub.core.memory import RowMemory
from mcp_coder.hub.core.model import AssessContext, IssueKey, Scope
from mcp_coder.hub.core.rows import ROW_SELECTORS
from mcp_coder.hub.core.rows.base import run_selectors
from mcp_coder.hub.core.rows.merged import (
    KEPT_MERGED,
    KEPT_MERGED_SELECTOR,
    is_kept_merged,
    select_kept_merged,
)
from mcp_coder.mcp_workspace_github import IssueData
from tests.hub.builders import DEFAULT_REPO, make_context, make_issue, make_row

S01 = "status-01:created"
S04 = "status-04:plan-review"
S99 = "status-99:merged"
KEY: IssueKey = (DEFAULT_REPO, 1)


def _label(internal_id: str, name: str, category: str) -> dict[str, Any]:
    return {
        "internal_id": internal_id,
        "name": name,
        "color": "8b5cf6",
        "description": internal_id,
        "category": category,
    }


CONFIG: dict[str, Any] = {
    "workflow_labels": [
        {**_label("created", S01, "human_action"), "default": True},
        _label("plan_review", S04, "human_action"),
        _label("merged", S99, "human_action"),
    ],
    "ignore_labels": [
        {
            "name": "Epic",
            "color": "d4c5f9",
            "description": "Epic",
            "epic": True,
            "ignore_status": True,
        },
    ],
}


def _ctx(memory: RowMemory | None) -> AssessContext:
    return make_context(
        labels=catalogue_from_config(CONFIG),
        memory={} if memory is None else {KEY: memory},
    )


def _issues(issue: IssueData) -> dict[IssueKey, IssueData]:
    return {(DEFAULT_REPO, issue["number"]): issue}


@pytest.mark.parametrize(
    ("labels", "memory"),
    [
        ([S01], RowMemory(seen_active_open=True, last_pr_number=12)),
        ([S99], RowMemory(seen_active_open=True)),
    ],
    ids=["remembered_pr", "merged_label"],
)
def test_picks_closed_issue_seen_active_and_merged(
    labels: list[str], memory: RowMemory
) -> None:
    issues = _issues(make_issue(1, labels=labels, state="closed"))
    assert select_kept_merged(issues, {}, {}, _ctx(memory)) == {KEY}


@pytest.mark.parametrize(
    ("labels", "state", "memory"),
    [
        ([S99], "closed", None),
        ([S99], "closed", RowMemory(last_pr_number=12)),
        ([S04], "closed", RowMemory(seen_active_open=True)),
        ([S99], "closed", RowMemory(seen_active_open=False, last_pr_number=12)),
        ([S99], "open", RowMemory(seen_active_open=True, last_pr_number=12)),
    ],
    ids=[
        "no_memory",
        "merged_before_hub_start",
        "closed_unmerged",
        "dismissed",
        "open_merged_label",
    ],
)
def test_does_not_pick(labels: list[str], state: str, memory: RowMemory | None) -> None:
    issues = _issues(make_issue(1, labels=labels, state=state))
    assert select_kept_merged(issues, {}, {}, _ctx(memory)) == set()


def test_two_status_labels_without_pr_are_not_merged() -> None:
    issues = _issues(make_issue(1, labels=[S04, S99], state="closed"))
    ctx = _ctx(RowMemory(seen_active_open=True))
    assert select_kept_merged(issues, {}, {}, ctx) == set()


@pytest.mark.parametrize(
    ("memory", "picked"),
    [
        (RowMemory(seen_active_open=True), False),
        (RowMemory(seen_active_open=True, last_pr_number=12), True),
    ],
    ids=["merged_label_ignored", "remembered_pr"],
)
def test_ignore_status_issue_is_merged_only_by_a_remembered_pr(
    memory: RowMemory, picked: bool
) -> None:
    issues = _issues(make_issue(1, labels=["Epic", S99], state="closed"))
    expected = {KEY} if picked else set()
    assert select_kept_merged(issues, {}, {}, _ctx(memory)) == expected


@pytest.mark.parametrize(
    ("labels", "memory", "merged"),
    [
        ([S99], None, True),
        ([S04], RowMemory(last_pr_number=12), True),
        ([S04], RowMemory(), False),
        ([S04], None, False),
        ([S04, S99], None, False),
        (["Epic", S99], None, False),
        (["Epic", S99], RowMemory(last_pr_number=12), True),
    ],
    ids=[
        "merged_label",
        "remembered_pr",
        "neither",
        "no_memory",
        "two_status_labels",
        "ignore_status_label",
        "ignore_status_with_pr",
    ],
)
def test_is_merged_issue(
    labels: list[str], memory: RowMemory | None, merged: bool
) -> None:
    issue = make_issue(1, labels=labels, state="open")
    assert is_merged_issue(issue, memory, catalogue_from_config(CONFIG)) is merged


@pytest.mark.parametrize("scope", ["active", "groups", "all"])
def test_run_selectors_keeps_the_row_in_every_scope(scope: Scope) -> None:
    issues = _issues(make_issue(1, labels=[S99], state="closed"))
    ctx = _ctx(RowMemory(seen_active_open=True, last_pr_number=12))
    assert run_selectors(ROW_SELECTORS, scope, issues, {}, ctx) == {KEY: (KEPT_MERGED,)}


def test_selector_spec() -> None:
    assert (KEPT_MERGED_SELECTOR.name, KEPT_MERGED_SELECTOR.order) == (
        "kept_merged",
        110,
    )
    assert KEPT_MERGED_SELECTOR.scopes == {"active", "groups", "all"}


@pytest.mark.parametrize(
    ("selected_by", "kept"),
    [
        (("kept_merged",), True),
        (("active", "kept_merged"), False),
        (("active",), False),
    ],
)
def test_is_kept_merged(selected_by: tuple[str, ...], kept: bool) -> None:
    assert is_kept_merged(make_row(selected_by=selected_by)) is kept
