"""Tests for hub.core.columns.blocked_by: the Blocked by column render functions."""

from __future__ import annotations

from collections.abc import Sequence

import pytest

from mcp_coder.hub.core.assess.hold import LabelHold, blocker_holds
from mcp_coder.hub.core.columns.blocked_by import BLOCKED_BY_COLUMN
from mcp_coder.hub.core.model import ISSUE, HoldReason, IssueKey, RowView
from tests.hub.builders import DEFAULT_REPO, make_row

K12: IssueKey = (DEFAULT_REPO, 12)
K111: IssueKey = (DEFAULT_REPO, 111)
K42: IssueKey = ("owner/x", 42)


def _row(reasons: Sequence[HoldReason] = ()) -> RowView:
    return make_row(hold_reasons=tuple(reasons), held=bool(reasons))


def _sort(row: RowView) -> object:
    return BLOCKED_BY_COLUMN.sort_key(row)


def _filter(row: RowView) -> tuple[str, ...]:
    assert BLOCKED_BY_COLUMN.filter_values is not None
    return tuple(BLOCKED_BY_COLUMN.filter_values(row))


@pytest.mark.parametrize(
    ("reasons", "text", "sort_key", "values", "tooltip"),
    [
        ((), "", (0, ()), ("",), None),
        ([LabelHold("wait")], "", (0, ()), ("",), None),
        (
            blocker_holds(2, (K111, K42)),
            "#111, #42 (owner/x)",
            (2, (K111, K42)),
            ("#111", "#42 (owner/x)"),
            "blocked by #111 (owner/repo)\nblocked by #42 (owner/x)",
        ),
        (
            blocker_holds(3, (K111,)),
            "#111, +2 more",
            (3, (K111,)),
            ("#111",),
            "blocked by #111 (owner/repo)\n+2 more",
        ),
        (
            blocker_holds(2, ()),
            "2 open",
            (2, ()),
            ("2 open",),
            "blocked by 2",
        ),
    ],
    ids=["none", "label only", "refs", "refs and more", "count only"],
)
def test_cell(
    reasons: Sequence[HoldReason],
    text: str,
    sort_key: object,
    values: tuple[str, ...],
    tooltip: str | None,
) -> None:
    row = _row(reasons)
    assert BLOCKED_BY_COLUMN.text(row) == text
    assert _sort(row) == sort_key
    assert _filter(row) == values
    assert BLOCKED_BY_COLUMN.tooltip(row) == tooltip
    assert BLOCKED_BY_COLUMN.background(row) is None


def test_blocker_numbers_sort_numerically() -> None:
    row12 = _row(blocker_holds(1, (K12,)))
    row111 = _row(blocker_holds(1, (K111,)))
    assert sorted([row111, row12], key=BLOCKED_BY_COLUMN.sort_key) == [row12, row111]


def test_unblocked_row_sorts_first_ascending() -> None:
    blocked = _row(blocker_holds(1, (K12,)))
    count_only = _row(blocker_holds(1, ()))
    free = _row()
    ordered = sorted([blocked, count_only, free], key=BLOCKED_BY_COLUMN.sort_key)
    assert ordered[0] is free


def test_column_spec() -> None:
    spec = BLOCKED_BY_COLUMN
    assert (spec.id, spec.header, spec.order, spec.width) == (
        "blocked_by",
        "Blocked by",
        42,
        110,
    )
    assert spec.default_visible is True
    assert spec.parts == frozenset({ISSUE})
    assert spec.filter_values is not None


def test_blocker_of_another_repo_shows_its_repo() -> None:
    holds = blocker_holds(2, (("owner/other", 111), (DEFAULT_REPO, 42)))
    row = make_row(key=("owner/other", 5), hold_reasons=tuple(holds), held=True)
    assert BLOCKED_BY_COLUMN.text(row) == "#111, #42 (owner/repo)"
