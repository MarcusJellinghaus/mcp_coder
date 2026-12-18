"""Tests for the column filters in hub.core.filters."""

from __future__ import annotations

import dataclasses
from collections.abc import Sequence
from types import MappingProxyType

from mcp_coder.hub.core.columns import COLUMNS
from mcp_coder.hub.core.columns.base import ColumnSpec
from mcp_coder.hub.core.columns.basic import REPO_COLUMN
from mcp_coder.hub.core.filters import (
    COLUMN_FILTERS_KEY,
    Filters,
    ValueFn,
    apply_column_filters,
    apply_show,
    clean_column_filters,
    distinct_values,
    filterable_columns,
    merge_column_filters,
    row_passes,
)
from mcp_coder.hub.core.model import RowView
from tests.hub.builders import make_catalogue, make_row

_STATUS_02 = make_catalogue().status("status-02:awaiting-planning")


def _title_values(row: RowView) -> Sequence[str]:
    """Split the title into values; an empty title has none."""
    return tuple(row.title.split(",")) if row.title else ()


COLUMNS_BY_TITLE: dict[str, ValueFn] = {"tags": _title_values}
TAGS_SPEC = dataclasses.replace(REPO_COLUMN, id="tags", filter_values=_title_values)


def _row(title: str, number: int = 1, **overrides: object) -> RowView:
    return make_row(key=("owner/repo", number), title=title, **overrides)


# --- row_passes ------------------------------------------------------------


def test_row_passes_single_value_excluded() -> None:
    assert not row_passes(_row("a"), {"tags": {"a"}}, COLUMNS_BY_TITLE)


def test_row_passes_single_value_not_excluded() -> None:
    assert row_passes(_row("a"), {"tags": {"b"}}, COLUMNS_BY_TITLE)


def test_row_passes_multi_value_until_all_excluded() -> None:
    row = _row("a,b")
    assert row_passes(row, {"tags": {"a"}}, COLUMNS_BY_TITLE)
    assert not row_passes(row, {"tags": {"a", "b"}}, COLUMNS_BY_TITLE)


def test_row_passes_blanks() -> None:
    empty = _row("")
    assert not row_passes(empty, {"tags": {""}}, COLUMNS_BY_TITLE)
    assert row_passes(empty, {"tags": {"a"}}, COLUMNS_BY_TITLE)
    blank_value: dict[str, ValueFn] = {"tags": lambda row: ("",)}
    assert not row_passes(empty, {"tags": {""}}, blank_value)


def test_row_passes_ignores_dormant_column() -> None:
    assert row_passes(_row("a"), {"gone": {"a"}}, COLUMNS_BY_TITLE)


def test_row_passes_without_filters() -> None:
    assert row_passes(_row("a"), {}, COLUMNS_BY_TITLE)


# --- distinct_values -------------------------------------------------------


def test_distinct_values_counts_rows_per_value() -> None:
    rows = [_row("a,b", 1), _row("a", 2), _row("a,a", 3), _row("", 4)]
    counts = distinct_values(rows, TAGS_SPEC)
    assert counts == {"a": 3, "b": 1, "": 1}


def test_distinct_values_without_filter_values() -> None:
    plain = dataclasses.replace(REPO_COLUMN, filter_values=None)
    assert not distinct_values([_row("a")], plain)


# --- clean_column_filters --------------------------------------------------


def test_clean_non_mapping() -> None:
    assert clean_column_filters(None) == {}
    assert clean_column_filters(["repo"]) == {}
    assert clean_column_filters("repo") == {}


def test_clean_drops_invalid_entries() -> None:
    raw = {
        "repo": ["b", 1, None, "a"],
        "status": "merged",
        "pr": [],
        "jenkins": [3],
        5: ["x"],
    }
    assert clean_column_filters(raw) == {"repo": ("a", "b")}


def test_clean_removes_duplicates_and_sorts() -> None:
    raw = {"pr": ("merged", "", "merged")}
    assert clean_column_filters(raw) == {"pr": ("", "merged")}


def test_clean_accepts_mapping_proxy() -> None:
    raw = MappingProxyType({"repo": ("b", "a")})
    assert clean_column_filters(raw) == {"repo": ("a", "b")}


def test_column_filters_key() -> None:
    assert COLUMN_FILTERS_KEY == "column_filters"


# --- merge_column_filters --------------------------------------------------


def test_merge_replaces_registered_and_keeps_dormant() -> None:
    old = {"repo": ["a"], "status": ["x"], "gone": ["z"]}
    new = {"repo": ["b", "a"], "unregistered": ["y"]}
    merged = merge_column_filters(old, new, {"repo", "status"})
    assert merged == {"repo": ["a", "b"], "gone": ["z"]}


def test_merge_with_old_none() -> None:
    assert merge_column_filters(None, {"repo": ["a"]}, {"repo"}) == {"repo": ["a"]}


def test_merge_clear_all_keeps_dormant() -> None:
    old = MappingProxyType({"repo": ("a",), "gone": ("z",)})
    assert merge_column_filters(old, {}, {"repo"}) == {"gone": ["z"]}


# --- apply_column_filters --------------------------------------------------


def test_apply_column_filters_without_filters_keeps_all_rows() -> None:
    rows = [_row("a", 1), _row("", 2)]
    assert apply_column_filters(rows) == tuple(rows)
    result = apply_column_filters(rows, column_filters={}, columns=COLUMNS_BY_TITLE)
    assert result == tuple(rows)


def test_apply_column_filters_drops_excluded_rows() -> None:
    rows = [_row("a", 1), _row("b", 2), _row("a,b", 3)]
    result = apply_column_filters(
        rows, column_filters={"tags": ["a"]}, columns=COLUMNS_BY_TITLE
    )
    assert [row.key[1] for row in result] == [2, 3]


def test_apply_column_filters_ignores_dormant_and_empty_entries() -> None:
    rows = [_row("a", 1)]
    result = apply_column_filters(
        rows,
        column_filters={"gone": ["a"], "tags": []},
        columns=COLUMNS_BY_TITLE,
    )
    assert result == tuple(rows)


def test_apply_column_filters_has_no_favourites_exception() -> None:
    favourite = _row(
        "a", 1, status=_STATUS_02, category="bot_pickup", selected_by=("pinned",)
    )
    plain = _row("b", 2, status=_STATUS_02, category="bot_pickup")
    result = apply_column_filters(
        [favourite, plain],
        column_filters={"tags": ["a"]},
        columns=COLUMNS_BY_TITLE,
    )
    assert result == (plain,)


def test_apply_column_filters_ignores_show_toggles() -> None:
    hidden_by_show = _row("b", 1, status=_STATUS_02, category="bot_pickup")
    assert apply_show([hidden_by_show], Filters(show_bot=False)) == ()
    result = apply_column_filters(
        [hidden_by_show], column_filters={"tags": ["a"]}, columns=COLUMNS_BY_TITLE
    )
    assert result == (hidden_by_show,)


def test_filterable_columns_of_registry() -> None:
    columns = filterable_columns(COLUMNS)
    assert set(columns) == {
        "repo",
        "status",
        "blocked_by",
        "pr",
        "jenkins",
        "session",
        "turn",
        "assigned_to",
        "author",
        "labels",
    }
    for spec in COLUMNS:
        if spec.id in columns:
            assert columns[spec.id] is spec.filter_values


def test_filterable_columns_custom_spec() -> None:
    specs: list[ColumnSpec] = [
        TAGS_SPEC,
        dataclasses.replace(REPO_COLUMN, filter_values=None),
    ]
    assert filterable_columns(specs) == {"tags": _title_values}
