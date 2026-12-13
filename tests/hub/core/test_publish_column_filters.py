"""Tests for the column-filter stage of ``build_snapshot``."""

from __future__ import annotations

from typing import Any

import pytest

from mcp_coder.hub.core.assess import CONTRIBUTORS
from mcp_coder.hub.core.columns.base import ColumnSpec
from mcp_coder.hub.core.columns.basic import REPO_COLUMN
from mcp_coder.hub.core.groups import FAVOURITES_KEY, FlatGrouper
from mcp_coder.hub.core.model import Fact, HubSnapshot
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.publish import PublishInputs, Registries, build_snapshot
from mcp_coder.hub.core.rows import ROW_SELECTORS
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.state import StateView
from mcp_coder.hub.core.view_modes import VIEW_MODES
from tests.hub.builders import NOW, issue_facts, make_issue, make_registry, select_all

REGISTRY = make_registry("a", "b")
KEY_A = ("owner/a", 1)
KEY_B = ("owner/b", 2)


def _state(issues: dict[Any, Fact[Any]]) -> StateView:
    return StateView(
        issues=issues,
        row_facts={},
        global_facts={},
        memory={},
        sources={},
        cycles={},
        repo_fetched={},
        repo_errors={},
    )


def _registries(**overrides: Any) -> Registries:
    values: dict[str, Any] = {
        "selectors": [select_all()],
        "contributors": [],
        "view_modes": VIEW_MODES,
        "link_builders": [],
        "grouper": FlatGrouper(),
        "segments": [],
        "columns": [REPO_COLUMN],
    }
    values.update(overrides)
    return Registries(**values)


def _publish(
    settings: dict[str, Any],
    registries: Registries | None = None,
    issues: dict[Any, Fact[Any]] | None = None,
) -> HubSnapshot:
    if issues is None:
        issues = {**issue_facts(1, repo="owner/a"), **issue_facts(2, repo="owner/b")}
    inputs = PublishInputs(
        state=_state(issues),
        registry=REGISTRY,
        config_error=None,
        settings=Settings(settings),
        options=HubOptions(),
        now=NOW,
    )
    snapshot, _ = build_snapshot(inputs, registries or _registries())
    return snapshot


def test_excluded_value_hides_rows_but_not_scope_rows() -> None:
    snapshot = _publish({"column_filters": {"repo": ["b"]}})
    assert [row.key for row in snapshot.rows] == [KEY_A]
    assert {row.key for row in snapshot.scope_rows} == {KEY_A, KEY_B}
    assert [group.key for group in snapshot.groups] == [KEY_A]
    assert snapshot.column_filters == {"repo": ("b",)}


def test_dormant_filter_has_no_effect_and_is_not_published() -> None:
    snapshot = _publish({"column_filters": {"gone": ["x"]}})
    assert {row.key for row in snapshot.rows} == {KEY_A, KEY_B}
    assert not snapshot.column_filters


def test_filter_of_a_column_without_filter_values_is_dormant() -> None:
    title = ColumnSpec(
        id="title",
        header="Title",
        order=1,
        width=100,
        default_visible=True,
        parts=frozenset(),
        text=lambda row: row.title,
        sort_key=lambda row: row.title,
        background=lambda _row: None,
        tooltip=lambda _row: None,
    )
    snapshot = _publish(
        {"column_filters": {"title": ["Issue 1"]}}, _registries(columns=[title])
    )
    assert {row.key for row in snapshot.rows} == {KEY_A, KEY_B}
    assert not snapshot.column_filters


def test_no_columns_registered_filters_nothing() -> None:
    registries = Registries(
        selectors=[select_all()],
        contributors=[],
        view_modes=VIEW_MODES,
        link_builders=[],
        grouper=FlatGrouper(),
        segments=[],
    )
    snapshot = _publish({"column_filters": {"repo": ["b"]}}, registries)
    assert {row.key for row in snapshot.rows} == {KEY_A, KEY_B}
    assert not snapshot.column_filters


def test_invalid_hand_edited_value_is_ignored() -> None:
    snapshot = _publish({"column_filters": {"repo": "b"}})
    assert {row.key for row in snapshot.rows} == {KEY_A, KEY_B}
    assert not snapshot.column_filters


def test_non_mapping_column_filters_is_ignored() -> None:
    snapshot = _publish({"column_filters": ["repo"]})
    assert {row.key for row in snapshot.rows} == {KEY_A, KEY_B}
    assert not snapshot.column_filters


def test_excluded_favourite_leaves_rows_and_favourites_group() -> None:
    issues = {
        KEY_A: Fact(
            make_issue(1, repo="owner/a", labels=["status-04:plan-review"]), NOW
        ),
        KEY_B: Fact(
            make_issue(2, repo="owner/b", labels=["status-04:plan-review", "pinned"]),
            NOW,
        ),
    }
    registries = _registries(
        selectors=[select_all("everything", 5), *ROW_SELECTORS],
        contributors=list(CONTRIBUTORS),
    )
    unfiltered = _publish({}, registries, issues)
    assert FAVOURITES_KEY in [group.key for group in unfiltered.groups]

    snapshot = _publish({"column_filters": {"repo": ["b"]}}, registries, issues)
    assert [row.key for row in snapshot.rows] == [KEY_A]
    assert [
        (group.key, [child.key for child in group.children])
        for group in snapshot.groups
    ] == [(KEY_A, [])]


@pytest.mark.parametrize(
    ("settings", "hidden", "shown"),
    [
        ({"filters": {"show_human": False}}, 1, [KEY_B]),
        ({"filters": {"show_bot": False}}, 1, [KEY_A]),
        ({"column_filters": {"repo": ["b"]}}, 0, [KEY_A]),
        (
            {"column_filters": {"repo": ["b"]}, "filters": {"show_human": False}},
            1,
            [],
        ),
        (
            {"column_filters": {"repo": ["a"]}, "filters": {"show_human": False}},
            1,
            [KEY_B],
        ),
    ],
)
def test_hidden_by_show_counts_show_hidden_scope_rows_only(
    settings: dict[str, Any], hidden: int, shown: list[Any]
) -> None:
    issues = {
        KEY_A: Fact(
            make_issue(1, repo="owner/a", labels=["status-04:plan-review"]), NOW
        ),
        KEY_B: Fact(
            make_issue(2, repo="owner/b", labels=["status-02:awaiting-planning"]),
            NOW,
        ),
    }
    registries = _registries(contributors=list(CONTRIBUTORS))
    snapshot = _publish(settings, registries, issues)
    assert snapshot.hidden_by_show == hidden
    assert [row.key for row in snapshot.rows] == shown
    assert {row.key for row in snapshot.scope_rows} == {KEY_A, KEY_B}


def test_hidden_by_show_is_zero_for_rows_without_category() -> None:
    assert _publish({}).hidden_by_show == 0
