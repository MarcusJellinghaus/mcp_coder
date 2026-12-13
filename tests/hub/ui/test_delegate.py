"""The tree-wide cell delegate: row height, chips and painting."""

from __future__ import annotations

from typing import Any

import pytest

from mcp_coder.hub.core.columns import COLUMNS
from mcp_coder.hub.core.model import RowView
from tests.hub.builders import DEFAULT_REPO, make_catalogue, make_row, make_snapshot

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")

ORDERED_COLUMNS = sorted(COLUMNS, key=lambda c: c.order)
COL = {c.id: i for i, c in enumerate(ORDERED_COLUMNS)}


def _row(number: int = 1, **overrides: Any) -> RowView:
    return make_row(
        key=(DEFAULT_REPO, number),
        title=f"Issue {number}",
        url=f"https://github.com/{DEFAULT_REPO}/issues/{number}",
        **overrides,
    )


def _model(*rows: RowView) -> Any:
    from mcp_coder.hub.ui.tree_model import HubTreeModel

    model = HubTreeModel(ORDERED_COLUMNS)
    model.apply_snapshot(make_snapshot(rows=rows))
    return model


def _view(qtbot: Any) -> tuple[Any, Any, Any]:
    from PySide6.QtWidgets import QTreeView

    from mcp_coder.hub.ui.delegate import CellDelegate

    model = _model(_row(1), _row(2))
    view = QTreeView()
    qtbot.addWidget(view)
    view.setUniformRowHeights(True)
    view.setModel(model)
    delegate = CellDelegate(view)
    view.setItemDelegate(delegate)
    view.setColumnWidth(COL["next_action"], 240)
    view.resize(1200, 300)
    view.show()
    qtbot.waitExposed(view)
    return view, model, delegate


def _option(view: Any, index: Any) -> Any:
    from PySide6.QtWidgets import QStyleOptionViewItem

    option = QStyleOptionViewItem()
    option.initFrom(view)
    option.rect = view.visualRect(index)
    return option


def test_delegate_paints_without_error(qtbot: Any) -> None:
    view, _, _ = _view(qtbot)
    pixmap = view.grab()
    assert not pixmap.isNull()


def test_rows_are_taller_than_the_font_in_every_column(qtbot: Any) -> None:
    view, model, _ = _view(qtbot)
    font_height = view.fontMetrics().height()
    for column in COL.values():
        if view.isColumnHidden(column):
            continue
        height = view.visualRect(model.index(0, column)).height()
        assert height >= font_height + 8, column


def test_size_hint_adds_the_row_padding(qtbot: Any) -> None:
    view, model, delegate = _view(qtbot)
    index = model.index(0, COL["title"])
    hint = delegate.sizeHint(_option(view, index), index)
    assert hint.height() >= view.fontMetrics().height() + 10


def test_window_uses_one_cell_delegate_for_the_whole_tree(
    make_hub_window: Any,
) -> None:
    from mcp_coder.hub.ui.delegate import CellDelegate

    window = make_hub_window()
    delegate = window.tree.itemDelegate()
    assert isinstance(delegate, CellDelegate)
    assert delegate is window._delegate  # pylint: disable=protected-access
    for column in range(window.model.columnCount()):
        assert window.tree.itemDelegateForColumn(column) is None


def _status_view(qtbot: Any) -> tuple[Any, Any, Any]:
    from PySide6.QtWidgets import QTreeView

    from mcp_coder.hub.ui.delegate import CellDelegate

    status = make_catalogue().status("status-04:plan-review")
    model = _model(_row(1, status=status))
    view = QTreeView()
    qtbot.addWidget(view)
    view.setModel(model)
    delegate = CellDelegate(view)
    view.setItemDelegate(delegate)
    view.resize(1200, 300)
    view.show()
    qtbot.waitExposed(view)
    return view, model, delegate


def test_delegate_paints_a_status_chip_into_an_image(qtbot: Any) -> None:
    from PySide6.QtGui import QImage, QPainter

    from mcp_coder.hub.ui.tree_model import CHIP_ROLE

    view, model, delegate = _status_view(qtbot)
    index = model.index(0, COL["status"])
    colour = index.data(CHIP_ROLE)
    assert colour is not None
    option = _option(view, index)
    image = QImage(view.viewport().size(), QImage.Format.Format_ARGB32)
    image.fill(0)
    painter = QPainter(image)
    try:
        delegate.paint(painter, option, index)
    finally:
        painter.end()
    cell = option.rect
    pixels = {
        image.pixelColor(x, y).name()
        for x in range(cell.left(), cell.right() + 1)
        for y in range(cell.top(), cell.bottom() + 1)
    }
    assert colour.name() in pixels


@pytest.mark.parametrize("point_size", [8, 16])
def test_chip_size_follows_the_font(qapp: Any, point_size: int) -> None:
    from PySide6.QtCore import QRect
    from PySide6.QtGui import QFont, QFontMetrics

    from mcp_coder.hub.ui.delegate import CellDelegate

    del qapp
    font = QFont()
    font.setPointSize(point_size)
    metrics = QFontMetrics(font)
    text_rect = QRect(10, 20, 200, metrics.height() + 10)
    chip = CellDelegate.chip_rect(text_rect, metrics)
    side = round(metrics.height() * 0.6)
    assert (chip.width(), chip.height()) == (side, side)
    assert chip.left() == text_rect.left() + 3
    assert abs(chip.center().y() - text_rect.center().y()) <= 1
