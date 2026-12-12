"""HubMainWindow Tasks column: hidden by default, shown and saved from the chooser."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.hub.core.assess.tasks import TASKS
from mcp_coder.hub.core.columns import COLUMNS
from mcp_coder.hub.core.model import CellMap
from mcp_coder.hub.core.tasks import TaskCount
from tests.hub.builders import make_row, make_snapshot
from tests.hub.conftest import FakeEngine

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")

COL = {c.id: i for i, c in enumerate(sorted(COLUMNS, key=lambda c: c.order))}


def _saved(path: Path) -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return loaded


def _tasks_saved_visible(path: Path) -> bool:
    columns = _saved(path).get("table", {}).get("columns", {})
    return columns.get("tasks", {}).get("visible") is True


def test_tasks_column_hidden_then_shown_from_header_menu(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    from PySide6.QtCore import QModelIndex, Qt

    # A saved table without a "tasks" entry: the column keeps its spec default.
    path = tmp_path / "hub.json"
    path.write_text(
        json.dumps({"table": {"columns": {"title": {"visible": True, "width": 300}}}}),
        encoding="utf-8",
    )
    row = make_row(cells=CellMap({TASKS.name: TaskCount(2, 3, ("a", "b"))}))
    engine = FakeEngine([make_snapshot(rows=[row])], settings_path=path)
    window = make_hub_window(engine)
    engine.emit_next()
    qtbot.waitUntil(lambda: window.model.rowCount(QModelIndex()) == 1, timeout=2000)

    column = COL["tasks"]
    assert window.tree.isColumnHidden(column)
    assert not window._header_menu().actions()[column].isChecked()

    window._header_menu().actions()[column].setChecked(True)
    assert not window.tree.isColumnHidden(column)

    index = window.model.index(0, column)
    assert window.model.data(index, Qt.ItemDataRole.DisplayRole) == "2 open / 3"
    qtbot.waitUntil(lambda: _tasks_saved_visible(path), timeout=3000)
    assert _saved(path)["table"]["columns"]["tasks"]["visible"] is True
