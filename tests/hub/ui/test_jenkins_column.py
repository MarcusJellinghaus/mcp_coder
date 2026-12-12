"""HubMainWindow Jenkins column: text, tooltip, row menu and double-click."""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.hub.core.assess.jenkins_cell import JENKINS_CELL, JenkinsCell
from mcp_coder.hub.core.columns import COLUMNS
from mcp_coder.hub.core.model import CellMap
from tests.hub.builders import DEFAULT_REPO, NOW, make_row, make_snapshot
from tests.hub.conftest import FakeActionRunner, FakeEngine

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")

ORDERED_COLUMNS = sorted(COLUMNS, key=lambda c: c.order)
COL = {c.id: i for i, c in enumerate(ORDERED_COLUMNS)}
KEY = (DEFAULT_REPO, 1)

CELL = JenkinsCell(
    number=412,
    status="running",
    url="http://jenkins/job/A/412/",
    waiting=False,
    running_minutes=7,
    step="implement",
    start=NOW - timedelta(minutes=7),
    duration_ms=None,
    label="mcp_coder - #1 - implement - #412",
)


def test_jenkins_column_renders_and_opens_console(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    from PySide6.QtCore import QModelIndex, Qt

    row = make_row(key=KEY, cells=CellMap({JENKINS_CELL.name: CELL}))
    snapshot = make_snapshot(rows=[row])
    engine = FakeEngine(
        [snapshot], FakeActionRunner(), settings_path=tmp_path / "hub.json"
    )
    window = make_hub_window(engine)
    engine.emit_next()
    qtbot.waitUntil(lambda: window.model.rowCount(QModelIndex()) == 1, timeout=2000)

    index = window.model.index(0, COL["jenkins"])
    assert window.model.data(index, Qt.ItemDataRole.DisplayRole) == "#412 · 7 min"
    assert "step:" in window.model.data(index, Qt.ItemDataRole.ToolTipRole)

    menu = window.row_menu(index)
    assert menu is not None
    assert "Open Jenkins console" in [entry.text() for entry in menu.actions()]

    window.tree.doubleClicked.emit(index)
    assert engine.runner.calls == [("open_console", KEY, None)]
