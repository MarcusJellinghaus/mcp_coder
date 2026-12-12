"""Tests for hub.core.columns.assignees: the Assigned to column."""

from __future__ import annotations

import pytest

from mcp_coder.hub.core.assess.status import ASSIGNEES
from mcp_coder.hub.core.columns.assignees import ASSIGNED_TO_COLUMN
from mcp_coder.hub.core.model import CellMap, RowView
from tests.hub.builders import make_row


def _row(names: tuple[str, ...] | None) -> RowView:
    values: dict[str, object] = {} if names is None else {ASSIGNEES.name: names}
    return make_row(cells=CellMap(values))


NO_CELL = _row(None)
UNASSIGNED = _row(())
ME_AND_BOB = _row(("me", "bob"))
BOB = _row(("Bob",))


def test_column_spec() -> None:
    assert ASSIGNED_TO_COLUMN.id == "assigned_to"
    assert ASSIGNED_TO_COLUMN.header == "Assigned to"
    assert ASSIGNED_TO_COLUMN.order == 55
    assert ASSIGNED_TO_COLUMN.default_visible is False
    assert ASSIGNED_TO_COLUMN.parts == {"issue", "me"}
    assert ASSIGNED_TO_COLUMN.double_click == ()


@pytest.mark.parametrize(
    ("row", "expected"),
    [(ME_AND_BOB, "me, bob"), (BOB, "Bob"), (UNASSIGNED, ""), (NO_CELL, "")],
)
def test_text(row: RowView, expected: str) -> None:
    assert ASSIGNED_TO_COLUMN.text(row) == expected


def test_sort_key_is_casefolded_text() -> None:
    assert ASSIGNED_TO_COLUMN.sort_key(BOB) == "bob"
    assert ASSIGNED_TO_COLUMN.sort_key(UNASSIGNED) == ""


@pytest.mark.parametrize(
    ("row", "expected"),
    [(ME_AND_BOB, "me, bob"), (UNASSIGNED, None), (NO_CELL, None)],
)
def test_tooltip(row: RowView, expected: str | None) -> None:
    assert ASSIGNED_TO_COLUMN.tooltip(row) == expected


@pytest.mark.parametrize(
    ("row", "expected"),
    [(ME_AND_BOB, ("me", "bob")), (UNASSIGNED, ("",)), (NO_CELL, ("",))],
)
def test_filter_values_one_per_login(row: RowView, expected: tuple[str, ...]) -> None:
    assert ASSIGNED_TO_COLUMN.filter_values is not None
    assert tuple(ASSIGNED_TO_COLUMN.filter_values(row)) == expected


def test_no_background() -> None:
    assert ASSIGNED_TO_COLUMN.background(ME_AND_BOB) is None
