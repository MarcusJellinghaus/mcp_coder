"""Tests for hub.core.columns.tasks: the Tasks column render functions."""

from __future__ import annotations

import pytest

from mcp_coder.hub.core.assess.tasks import TASKS
from mcp_coder.hub.core.columns.tasks import TASKS_COLUMN
from mcp_coder.hub.core.model import CellMap, RowView
from mcp_coder.hub.core.tasks import TaskCount
from tests.hub.conftest import make_row


def _row(count: TaskCount | None) -> RowView:
    values: dict[str, object] = {} if count is None else {TASKS.name: count}
    return make_row(cells=CellMap(values))


def _count(open_items: tuple[str, ...], total: int) -> TaskCount:
    return TaskCount(len(open_items), total, open_items)


NO_CELL = _row(None)
DONE = _row(_count((), 12))
FIVE_OPEN = _row(_count(("a", "b", "c", "d", "e"), 12))
SEVEN_OPEN = _row(_count(tuple("abcdefg"), 9))


def test_column_spec() -> None:
    assert TASKS_COLUMN.id == "tasks"
    assert TASKS_COLUMN.header == "Tasks"
    assert TASKS_COLUMN.order == 60
    assert TASKS_COLUMN.default_visible is False
    assert TASKS_COLUMN.parts == {"issue"}
    assert TASKS_COLUMN.double_click is None


@pytest.mark.parametrize(
    ("row", "expected"),
    [(FIVE_OPEN, "5 open / 12"), (DONE, "done / 12"), (NO_CELL, "")],
)
def test_text(row: RowView, expected: str) -> None:
    assert TASKS_COLUMN.text(row) == expected


def test_sort_puts_blank_first_ascending_and_last_descending() -> None:
    rows = [FIVE_OPEN, NO_CELL, DONE]
    assert sorted(rows, key=TASKS_COLUMN.sort_key)[0] is NO_CELL
    assert sorted(rows, key=TASKS_COLUMN.sort_key, reverse=True)[-1] is NO_CELL


def test_sort_orders_by_open_count() -> None:
    rows = [SEVEN_OPEN, FIVE_OPEN, DONE]
    ordered = sorted(rows, key=TASKS_COLUMN.sort_key)
    assert [TASKS_COLUMN.text(row) for row in ordered] == [
        "done / 12",
        "5 open / 12",
        "7 open / 9",
    ]
    assert TASKS_COLUMN.sort_key(FIVE_OPEN) == (1, 5, 12)
    assert TASKS_COLUMN.sort_key(NO_CELL) == (0, 0, 0)


@pytest.mark.parametrize("row", [NO_CELL, DONE])
def test_tooltip_none_without_open_tasks(row: RowView) -> None:
    assert TASKS_COLUMN.tooltip(row) is None


def test_tooltip_lists_five_items_without_more() -> None:
    assert TASKS_COLUMN.tooltip(FIVE_OPEN) == "<qt>a<br>b<br>c<br>d<br>e"


def test_tooltip_caps_at_five_lines_and_counts_the_rest() -> None:
    assert TASKS_COLUMN.tooltip(SEVEN_OPEN) == "<qt>a<br>b<br>c<br>d<br>e<br>… 2 more"


def test_tooltip_cuts_long_task_to_80_chars() -> None:
    tooltip = TASKS_COLUMN.tooltip(_row(_count(("x" * 100,), 1)))
    assert tooltip is not None
    line = tooltip.removeprefix("<qt>")
    assert len(line) == 80
    assert line == "x" * 79 + "…"


def test_tooltip_escapes_html() -> None:
    tooltip = TASKS_COLUMN.tooltip(_row(_count(("<b>x</b>",), 1)))
    assert tooltip == "<qt>&lt;b&gt;x&lt;/b&gt;"


@pytest.mark.parametrize("row", [NO_CELL, DONE, FIVE_OPEN, SEVEN_OPEN])
def test_background_is_none(row: RowView) -> None:
    assert TASKS_COLUMN.background(row) is None
