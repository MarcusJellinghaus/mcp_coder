"""Tests for hub.core.view_modes: mode lookup and the highlight stage."""

from __future__ import annotations

import dataclasses

import pytest

from mcp_coder.hub.core.model import Highlight, IssueKey, LinkIndex, RowView, ViewMode
from mcp_coder.hub.core.view_modes import (
    ACTIVE,
    ACTIVE_GROUPS,
    ALL,
    NEXT_IN_GROUPS,
    VIEW_MODES,
    apply_highlight,
    resolve_view_mode,
)
from tests.hub.conftest import make_row

PICK = ("owner/repo", 1)
OTHER = ("owner/repo", 2)


def _mode(highlight: Highlight) -> ViewMode:
    return ViewMode(highlight, highlight.title(), 0, "all", highlight)


def test_registered_modes() -> None:
    assert VIEW_MODES == [ACTIVE, ACTIVE_GROUPS, NEXT_IN_GROUPS, ALL]
    assert [(m.id, m.scope, m.highlight) for m in VIEW_MODES] == [
        ("active", "active", "colours"),
        ("active_groups", "groups", "colours"),
        ("next_in_groups", "groups", "next"),
        ("all", "all", "colours"),
    ]
    assert ACTIVE_GROUPS.label == "Active groups"
    assert NEXT_IN_GROUPS.label == "Next tasks in groups"
    orders = [m.order for m in VIEW_MODES]
    assert orders == sorted(orders)
    assert len(set(orders)) == len(orders)


@pytest.mark.parametrize(
    "mode_id", ["active", "active_groups", "next_in_groups", "all"]
)
def test_resolve_known(mode_id: str) -> None:
    assert resolve_view_mode(VIEW_MODES, mode_id).id == mode_id


@pytest.mark.parametrize("mode_id", [None, "", "groups", "unknown"])
def test_resolve_unknown_falls_back_to_active(mode_id: str | None) -> None:
    assert resolve_view_mode(VIEW_MODES, mode_id) is ACTIVE


def test_resolve_searches_the_given_modes() -> None:
    extra = ViewMode("next", "Next", 30, "groups", "next")
    assert resolve_view_mode([ACTIVE, extra], "next") is extra


@pytest.mark.parametrize(
    ("highlight", "key", "context", "dimmed"),
    [
        ("colours", PICK, False, False),
        ("colours", OTHER, True, False),
        ("active", PICK, False, False),
        ("active", OTHER, False, False),
        ("active", PICK, True, True),
        ("active", OTHER, True, True),
        ("next", PICK, False, False),
        ("next", PICK, True, False),
        ("next", OTHER, False, True),
        ("next", OTHER, True, True),
    ],
)
def test_apply_highlight(
    highlight: Highlight, key: tuple[str, int], context: bool, dimmed: bool
) -> None:
    links = LinkIndex(next_to_pick=frozenset({PICK}))
    row = make_row(key=key, context=context, dimmed=not dimmed)
    (result,) = apply_highlight([row], _mode(highlight), links)
    assert result.dimmed is dimmed
    assert result.key == key
    assert result.context is context


@pytest.mark.parametrize("mode", VIEW_MODES, ids=[mode.id for mode in VIEW_MODES])
def test_kept_merged_rows_are_dimmed_in_every_mode(mode: ViewMode) -> None:
    links = LinkIndex(next_to_pick=frozenset({PICK}))
    row = make_row(key=PICK, selected_by=("kept_merged",), context=True)
    (result,) = apply_highlight([row], mode, links)
    assert result.dimmed is True


@pytest.mark.parametrize(
    ("key", "dimmed"), [(PICK, False), (OTHER, True)], ids=["next", "not next"]
)
def test_active_and_kept_merged_row_follows_the_normal_rules(
    key: IssueKey, dimmed: bool
) -> None:
    links = LinkIndex(next_to_pick=frozenset({PICK}))
    row = make_row(key=key, selected_by=("active", "kept_merged"), context=False)
    for mode in (ACTIVE, ACTIVE_GROUPS, ALL, _mode("active")):
        (result,) = apply_highlight([row], mode, links)
        assert result.dimmed is False
    (next_result,) = apply_highlight([row], NEXT_IN_GROUPS, links)
    assert next_result.dimmed is dimmed


def test_apply_highlight_passes_dimmed_to_the_finisher() -> None:
    links = LinkIndex(next_to_pick=frozenset({PICK}))
    rows = [make_row(key=PICK), make_row(key=OTHER)]
    calls: list[tuple[IssueKey, bool]] = []

    def finish(row: RowView, dimmed: bool) -> RowView:
        calls.append((row.key, dimmed))
        return dataclasses.replace(row, dimmed=dimmed, title="finished")

    result = apply_highlight(rows, _mode("next"), links, finish=finish)
    assert calls == [(PICK, False), (OTHER, True)]
    assert [(row.dimmed, row.title) for row in result] == [
        (False, "finished"),
        (True, "finished"),
    ]


def test_apply_highlight_keeps_order_and_returns_tuple() -> None:
    rows = [make_row(key=("owner/repo", n)) for n in (3, 1, 2)]
    result = apply_highlight(rows, ACTIVE, LinkIndex())
    assert isinstance(result, tuple)
    assert [row.key[1] for row in result] == [3, 1, 2]
    assert apply_highlight([], ACTIVE, LinkIndex()) == ()
