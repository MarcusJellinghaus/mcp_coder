"""HubMainWindow Order column: visible by default, shows the work-order position."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.hub.core.assess.work_order import WORK_ORDER, WorkOrderCell
from mcp_coder.hub.core.columns import COLUMNS
from mcp_coder.hub.core.model import CellMap, WorkOrder
from tests.hub.builders import make_row, make_snapshot
from tests.hub.fakes import FakeEngine

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")

COL = {c.id: i for i, c in enumerate(sorted(COLUMNS, key=lambda c: c.order))}


def test_order_column_visible_without_saved_entry(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    from PySide6.QtCore import QModelIndex, Qt

    # A saved table without a "work_order" entry: the column keeps its spec default.
    path = tmp_path / "hub.json"
    path.write_text(
        json.dumps({"table": {"columns": {"title": {"visible": True, "width": 300}}}}),
        encoding="utf-8",
    )
    cell = WorkOrderCell(WorkOrder(1, 0, False, False), (), ())
    row = make_row(cells=CellMap({WORK_ORDER.name: cell}))
    engine = FakeEngine([make_snapshot(rows=[row])], settings_path=path)
    window = make_hub_window(engine)
    engine.emit_next()
    qtbot.waitUntil(lambda: window.model.rowCount(QModelIndex()) == 1, timeout=2000)

    column = COL["work_order"]
    assert not window.tree.isColumnHidden(column)
    index = window.model.index(0, column)
    assert window.model.data(index, Qt.ItemDataRole.DisplayRole) == "#1"
