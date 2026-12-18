"""Link cells: ``LINK_ROLE``, painting, and the viewport click handling."""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.hub.core.assess.jenkins_cell import JENKINS_CELL, JenkinsCell
from mcp_coder.hub.core.assess.pr_cell import PR_CELL, PrCell
from mcp_coder.hub.core.columns import COLUMNS
from mcp_coder.hub.core.model import CellMap, HoldReason, RowView
from tests.hub.builders import DEFAULT_REPO, NOW, make_row, make_snapshot
from tests.hub.fakes import FakeEngine

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")

COL = {c.id: i for i, c in enumerate(sorted(COLUMNS, key=lambda c: c.order))}
KEY = (DEFAULT_REPO, 7)

PR = PrCell(number=518, url=f"https://github.com/{DEFAULT_REPO}/pull/518")
BUILD = JenkinsCell(
    number=412,
    status="running",
    url="http://jenkins/job/A/412/",
    waiting=False,
    running_minutes=7,
    step="implement",
    start=NOW - timedelta(minutes=7),
    duration_ms=None,
    label="mcp_coder - #7 - implement - #412",
)


def _row(**overrides: Any) -> RowView:
    values: dict[str, Any] = {
        "key": KEY,
        "url": f"https://github.com/{DEFAULT_REPO}/issues/7",
        "cells": CellMap({PR_CELL.name: PR, JENKINS_CELL.name: BUILD}),
    }
    values.update(overrides)
    return make_row(**values)


def _window(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path, row: RowView
) -> Any:
    from PySide6.QtCore import QModelIndex

    engine = FakeEngine(
        [make_snapshot(rows=[row])], settings_path=tmp_path / "hub.json"
    )
    window = make_hub_window(engine)
    window.resize(1600, 400)
    window.show()
    qtbot.waitExposed(window)
    engine.emit_next()
    qtbot.waitUntil(lambda: window.model.rowCount(QModelIndex()) == 1, timeout=2000)
    return window


def _send(viewport: Any, kind: Any, pos: Any, buttons: Any) -> None:
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtWidgets import QApplication

    event = QMouseEvent(
        kind,
        QPointF(pos),
        QPointF(viewport.mapToGlobal(pos)),
        Qt.MouseButton.LeftButton,
        buttons,
        Qt.KeyboardModifier.NoModifier,
    )
    QApplication.sendEvent(viewport, event)


def _click(viewport: Any, pos: Any) -> None:
    from PySide6.QtCore import QEvent, Qt

    _send(viewport, QEvent.Type.MouseButtonPress, pos, Qt.MouseButton.LeftButton)
    _send(viewport, QEvent.Type.MouseButtonRelease, pos, Qt.MouseButton.NoButton)


def _double_click(viewport: Any, pos: Any) -> None:
    """Send the event sequence of a real double-click: click, double-click, release."""
    from PySide6.QtCore import QEvent, Qt

    _click(viewport, pos)
    _send(viewport, QEvent.Type.MouseButtonDblClick, pos, Qt.MouseButton.LeftButton)
    _send(viewport, QEvent.Type.MouseButtonRelease, pos, Qt.MouseButton.NoButton)


def _link_centre(window: Any, column: str) -> Any:
    rect = window._delegate.link_rect(window.model.index(0, COL[column]))
    assert rect is not None
    assert window.tree.visualRect(window.model.index(0, COL[column])).contains(rect)
    return rect.center()


def _outside_link(window: Any, column: str) -> Any:
    from PySide6.QtCore import QPoint

    index = window.model.index(0, COL[column])
    link = window._delegate.link_rect(index)
    cell = window.tree.visualRect(index)
    assert link is not None
    point = QPoint(cell.right() - 3, cell.center().y())
    assert not link.contains(point)
    return point


# ------------------------------------------------------------------ model


def test_link_role_per_column(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    from mcp_coder.hub.ui.tree_model import LINK_ROLE

    window = _window(qtbot, make_hub_window, tmp_path, _row())
    data = {
        column: window.model.data(window.model.index(0, i), LINK_ROLE)
        for column, i in COL.items()
    }
    assert data["issue"] == "#7"
    assert data["pr"] == "#518"
    assert data["jenkins"] == "#412"
    assert data["title"] is None
    assert data["status"] is None


def test_link_role_empty_without_pr_or_build(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    from mcp_coder.hub.ui.tree_model import LINK_ROLE

    window = _window(qtbot, make_hub_window, tmp_path, _row(cells=CellMap({})))
    model = window.model
    assert model.data(model.index(0, COL["pr"]), LINK_ROLE) is None
    assert model.data(model.index(0, COL["jenkins"]), LINK_ROLE) is None
    assert window._delegate.link_rect(model.index(0, COL["pr"])) is None


def test_held_row_link_rect_matches_an_unheld_row(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    for name in ("plain", "held"):
        (tmp_path / name).mkdir()
    plain = _window(qtbot, make_hub_window, tmp_path / "plain", _row())
    held = _window(
        qtbot,
        make_hub_window,
        tmp_path / "held",
        _row(hold_reasons=(HoldReason("wait"),)),
    )
    rects = [
        window._delegate.link_rect(window.model.index(0, COL["issue"]))
        for window in (plain, held)
    ]
    assert rects[0] is not None
    assert rects[1] == rects[0]
    assert rects[1].width() == held.tree.fontMetrics().horizontalAdvance("#7")


# ------------------------------------------------------------------ paint


def test_link_cells_paint_the_link_colour(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    from PySide6.QtGui import QImage, QPainter, QPalette
    from PySide6.QtWidgets import QStyleOptionViewItem

    window = _window(qtbot, make_hub_window, tmp_path, _row())
    tree = window.tree
    index = window.model.index(0, COL["issue"])
    option = QStyleOptionViewItem()
    option.initFrom(tree)
    option.rect = tree.visualRect(index)
    image = QImage(tree.viewport().size(), QImage.Format.Format_ARGB32)
    image.fill(0xFFFFFFFF)
    painter = QPainter(image)
    try:
        window._delegate.paint(painter, option, index)
    finally:
        painter.end()
    link = window._delegate.link_rect(index)
    assert link is not None
    colours = {
        image.pixelColor(x, y).rgb()
        for x in range(link.left(), link.right() + 1)
        for y in range(link.top(), link.bottom() + 1)
    }
    assert tree.palette().color(QPalette.ColorRole.Link).rgb() in colours


# ------------------------------------------------------------------- mouse


def test_tree_tracks_the_mouse(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    window = _window(qtbot, make_hub_window, tmp_path, _row())
    assert window.tree.viewport().hasMouseTracking()


def test_hand_cursor_over_a_link_only(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    from PySide6.QtCore import QEvent, Qt

    window = _window(qtbot, make_hub_window, tmp_path, _row())
    viewport = window.tree.viewport()
    move = QEvent.Type.MouseMove
    _send(viewport, move, _link_centre(window, "issue"), Qt.MouseButton.NoButton)
    assert viewport.cursor().shape() == Qt.CursorShape.PointingHandCursor
    _send(viewport, move, _outside_link(window, "issue"), Qt.MouseButton.NoButton)
    assert viewport.cursor().shape() != Qt.CursorShape.PointingHandCursor


def test_click_on_the_issue_link_opens_the_issue_once(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    window = _window(qtbot, make_hub_window, tmp_path, _row())
    _click(window.tree.viewport(), _link_centre(window, "issue"))
    assert window.engine.runner.calls == [("open_issue", KEY, None)]


def test_click_outside_the_link_only_selects(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    window = _window(qtbot, make_hub_window, tmp_path, _row())
    _click(window.tree.viewport(), _outside_link(window, "issue"))
    assert not window.engine.runner.calls
    selected = window.tree.selectionModel().selectedRows()
    assert [index.row() for index in selected] == [0]


@pytest.mark.parametrize(
    ("press_on", "release_on"),
    [("outside", "issue"), ("pr", "issue")],
    ids=["drag_onto_link", "drag_from_another_link"],
)
def test_release_on_a_link_the_press_missed_opens_nothing(
    qtbot: Any,
    make_hub_window: Callable[..., Any],
    tmp_path: Path,
    press_on: str,
    release_on: str,
) -> None:
    from PySide6.QtCore import QEvent, Qt

    window = _window(qtbot, make_hub_window, tmp_path, _row())
    viewport = window.tree.viewport()
    start = (
        _outside_link(window, "issue")
        if press_on == "outside"
        else _link_centre(window, press_on)
    )
    _send(viewport, QEvent.Type.MouseButtonPress, start, Qt.MouseButton.LeftButton)
    _send(
        viewport,
        QEvent.Type.MouseButtonRelease,
        _link_centre(window, release_on),
        Qt.MouseButton.NoButton,
    )
    assert not window.engine.runner.calls


def test_double_click_on_the_link_opens_once_in_total(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    window = _window(qtbot, make_hub_window, tmp_path, _row())
    double_clicked: list[Any] = []
    window.tree.doubleClicked.connect(double_clicked.append)
    _double_click(window.tree.viewport(), _link_centre(window, "issue"))
    assert window.engine.runner.calls == [("open_issue", KEY, None)]
    assert not double_clicked


def test_double_click_outside_the_link_opens_once(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    window = _window(qtbot, make_hub_window, tmp_path, _row())
    _double_click(window.tree.viewport(), _outside_link(window, "issue"))
    assert window.engine.runner.calls == [("open_issue", KEY, None)]


@pytest.mark.parametrize(
    ("column", "action_id"), [("pr", "open_pr"), ("jenkins", "open_console")]
)
def test_pr_and_jenkins_links_run_their_action(
    qtbot: Any,
    make_hub_window: Callable[..., Any],
    tmp_path: Path,
    column: str,
    action_id: str,
) -> None:
    window = _window(qtbot, make_hub_window, tmp_path, _row())
    _click(window.tree.viewport(), _link_centre(window, column))
    assert window.engine.runner.calls == [(action_id, KEY, None)]
