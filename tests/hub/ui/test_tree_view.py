"""``HubTreeView``: one DEBUG line with wall and CPU time per tree repaint."""

from __future__ import annotations

import logging
import re
from collections.abc import Callable
from typing import Any

import pytest

from mcp_coder.hub.core.columns import COLUMNS
from tests.hub.builders import make_row, make_snapshot

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")

LOGGER = "mcp_coder.hub.ui.tree_view"
REPAINT_LINE = re.compile(r"Tree repaint \d+\.\d ms wall, \d+\.\d ms CPU")


def _view(qtbot: Any) -> Any:
    from PySide6.QtWidgets import QApplication

    from mcp_coder.hub.ui.tree_model import HubTreeModel
    from mcp_coder.hub.ui.tree_view import HubTreeView

    model = HubTreeModel(sorted(COLUMNS, key=lambda c: c.order))
    model.apply_snapshot(make_snapshot(rows=[make_row()]))
    view = HubTreeView()
    qtbot.addWidget(view)
    view.setModel(model)
    view.show()
    qtbot.waitExposed(view)
    QApplication.processEvents()
    return view


def _records(caplog: pytest.LogCaptureFixture) -> list[logging.LogRecord]:
    return [record for record in caplog.records if record.name == LOGGER]


def test_repaint_logs_wall_and_cpu_time_at_debug(
    qtbot: Any, caplog: pytest.LogCaptureFixture
) -> None:
    view = _view(qtbot)
    caplog.set_level(logging.DEBUG, logger=LOGGER)
    caplog.clear()

    view.viewport().repaint()

    records = _records(caplog)
    assert records
    assert all(record.levelno == logging.DEBUG for record in records)
    assert any(REPAINT_LINE.fullmatch(record.getMessage()) for record in records)


def test_repaint_logs_nothing_at_info(
    qtbot: Any, caplog: pytest.LogCaptureFixture
) -> None:
    view = _view(qtbot)
    caplog.set_level(logging.INFO, logger=LOGGER)
    caplog.clear()

    view.viewport().repaint()

    assert not _records(caplog)


def test_hub_window_tree_is_a_hub_tree_view(
    make_hub_window: Callable[..., Any],
) -> None:
    from mcp_coder.hub.ui.tree_view import HubTreeView

    assert isinstance(make_hub_window().tree, HubTreeView)
