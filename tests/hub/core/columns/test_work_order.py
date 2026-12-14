"""Tests for hub.core.columns.work_order: the Order column render functions."""

from __future__ import annotations

from mcp_coder.hub.core.assess.work_order import WORK_ORDER, WorkOrderCell
from mcp_coder.hub.core.columns.work_order import WORK_ORDER_COLUMN, order_text
from mcp_coder.hub.core.model import CellMap, RowView, WorkOrder
from tests.hub.builders import make_row


def _row(
    position: int | None,
    *,
    blocks_count: int = 0,
    on_critical_path: bool = False,
    in_cycle: bool = False,
    dependents: tuple[str, ...] = (),
    blockers: tuple[str, ...] = (),
) -> RowView:
    if position is None:
        return make_row(cells=CellMap({}))
    order = WorkOrder(position, blocks_count, on_critical_path, in_cycle)
    cell = WorkOrderCell(order, dependents, blockers)
    return make_row(cells=CellMap({WORK_ORDER.name: cell}))


NO_CELL = _row(None)


def test_column_spec() -> None:
    assert WORK_ORDER_COLUMN.id == "work_order"
    assert WORK_ORDER_COLUMN.header == "Order"
    assert WORK_ORDER_COLUMN.order == 41
    assert WORK_ORDER_COLUMN.default_visible is True
    assert WORK_ORDER_COLUMN.parts == {"issue"}
    assert WORK_ORDER_COLUMN.first_order == "asc"
    assert WORK_ORDER_COLUMN.filter_values is None


def test_text() -> None:
    assert WORK_ORDER_COLUMN.text(_row(2)) == "#2"
    assert WORK_ORDER_COLUMN.text(NO_CELL) == ""


def test_order_text() -> None:
    assert order_text(3) == "#3"


def test_sort_key() -> None:
    assert WORK_ORDER_COLUMN.sort_key(_row(2)) == (0, 2)
    assert WORK_ORDER_COLUMN.sort_key(NO_CELL) == (1, 0)


def test_sort_ascending_puts_positions_first_then_blanks() -> None:
    rows = [NO_CELL, _row(2), _row(1)]
    ordered = sorted(rows, key=WORK_ORDER_COLUMN.sort_key)
    assert [WORK_ORDER_COLUMN.text(row) for row in ordered] == ["#1", "#2", ""]


def test_tooltip_all_lines() -> None:
    row = _row(
        1,
        blocks_count=4,
        on_critical_path=True,
        in_cycle=True,
        dependents=("#3", "#5"),
        blockers=("#2",),
    )
    assert WORK_ORDER_COLUMN.tooltip(row) == (
        "blocks #3, #5 · 4 transitively\n"
        "on critical path\n"
        "blocked by #2\n"
        "in a dependency cycle"
    )


def test_tooltip_only_applicable_lines() -> None:
    row = _row(2, blockers=("other/repo#9",))
    assert WORK_ORDER_COLUMN.tooltip(row) == "blocked by other/repo#9"


def test_tooltip_none_without_lines() -> None:
    assert WORK_ORDER_COLUMN.tooltip(_row(1)) is None
    assert WORK_ORDER_COLUMN.tooltip(NO_CELL) is None


def test_tooltip_of_two_cycle_row() -> None:
    row = _row(1, blocks_count=0, in_cycle=True, dependents=("#3",))
    tooltip = WORK_ORDER_COLUMN.tooltip(row)
    assert tooltip is not None
    assert tooltip.split("\n") == ["blocks #3", "in a dependency cycle"]
    assert "0 transitively" not in tooltip


def test_background_is_none() -> None:
    assert WORK_ORDER_COLUMN.background(_row(1)) is None
    assert WORK_ORDER_COLUMN.background(NO_CELL) is None
