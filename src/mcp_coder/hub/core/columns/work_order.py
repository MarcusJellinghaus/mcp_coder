"""Order column: the row's work-order position within its work group.

Every render function is a pure function of one ``RowView`` and reads only
the ``WORK_ORDER`` cell the ``work_order`` contributor sets. Rows without a
position (parents, lone children, PR rows) show nothing and sort after the
positioned rows ascending.
"""

from __future__ import annotations

from ..assess.work_order import WORK_ORDER
from ..model import ISSUE, RowView
from .base import ColumnSpec
from .pr import _none


def order_text(position: int) -> str:
    """Return the Order cell text ``#<position>``."""
    return f"#{position}"


def _text(row: RowView) -> str:
    """Return ``#<position>``, or ``""`` without a work order."""
    cell = row.cells.get(WORK_ORDER)
    return "" if cell is None else order_text(cell.order.position)


def _sort_key(row: RowView) -> tuple[int, int]:
    """Return ``(0, position)``; rows without a work order ``(1, 0)``."""
    cell = row.cells.get(WORK_ORDER)
    return (1, 0) if cell is None else (0, cell.order.position)


def _tooltip(row: RowView) -> str | None:
    """Return the dependency facts, one per line; ``None`` if there are none."""
    cell = row.cells.get(WORK_ORDER)
    if cell is None:
        return None
    lines: list[str] = []
    if cell.dependents:
        count = cell.order.blocks_count
        transitive = f" · {count} transitively" if count > 0 else ""
        lines.append(f"blocks {', '.join(cell.dependents)}{transitive}")
    if cell.order.on_critical_path:
        lines.append("on critical path")
    if cell.blockers:
        lines.append(f"blocked by {', '.join(cell.blockers)}")
    if cell.order.in_cycle:
        lines.append("in a dependency cycle")
    return "\n".join(lines) or None


WORK_ORDER_COLUMN = ColumnSpec(
    id="work_order",
    header="Order",
    order=41,
    width=60,
    default_visible=True,
    parts=frozenset({ISSUE}),
    text=_text,
    sort_key=_sort_key,
    background=_none,
    tooltip=_tooltip,
)
