"""Tests for hub.core.columns.labels: the Labels column."""

from __future__ import annotations

import pytest

from mcp_coder.hub.core.assess.status import LABELS
from mcp_coder.hub.core.columns.labels import LABELS_COLUMN
from mcp_coder.hub.core.model import CellMap, RowView
from tests.hub.builders import make_row


def _row(names: tuple[str, ...] | None) -> RowView:
    values: dict[str, object] = {} if names is None else {LABELS.name: names}
    return make_row(cells=CellMap(values))


NO_CELL = _row(None)
NO_LABELS = _row(())
BUG_AND_HUB = _row(("bug", "hub"))
ENHANCEMENT = _row(("Enhancement",))


def test_column_spec() -> None:
    assert LABELS_COLUMN.id == "labels"
    assert LABELS_COLUMN.header == "Labels"
    assert LABELS_COLUMN.order == 58
    assert LABELS_COLUMN.default_visible is False
    assert LABELS_COLUMN.parts == {"issue"}
    assert LABELS_COLUMN.double_click == ()


@pytest.mark.parametrize(
    ("row", "expected"),
    [
        (BUG_AND_HUB, "bug, hub"),
        (ENHANCEMENT, "Enhancement"),
        (NO_LABELS, ""),
        (NO_CELL, ""),
    ],
    ids=["two", "one", "none", "no_cell"],
)
def test_text(row: RowView, expected: str) -> None:
    assert LABELS_COLUMN.text(row) == expected


def test_sort_key_is_casefolded_text() -> None:
    assert LABELS_COLUMN.sort_key(ENHANCEMENT) == "enhancement"
    assert LABELS_COLUMN.sort_key(NO_CELL) == ""


@pytest.mark.parametrize(
    ("row", "expected"),
    [(BUG_AND_HUB, "bug, hub"), (NO_LABELS, None), (NO_CELL, None)],
    ids=["two", "none", "no_cell"],
)
def test_tooltip(row: RowView, expected: str | None) -> None:
    assert LABELS_COLUMN.tooltip(row) == expected


@pytest.mark.parametrize(
    ("row", "expected"),
    [(BUG_AND_HUB, ("bug", "hub")), (NO_LABELS, ("",)), (NO_CELL, ("",))],
    ids=["two", "none", "no_cell"],
)
def test_filter_values_one_per_label(row: RowView, expected: tuple[str, ...]) -> None:
    assert LABELS_COLUMN.filter_values is not None
    assert tuple(LABELS_COLUMN.filter_values(row)) == expected


def test_no_background() -> None:
    assert LABELS_COLUMN.background(BUG_AND_HUB) is None
