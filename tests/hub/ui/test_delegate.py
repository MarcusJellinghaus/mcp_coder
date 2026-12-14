"""The tree delegates: row height tree-wide, chips and painting per custom column."""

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

    from mcp_coder.hub.ui.delegate import install_delegates

    model = _model(_row(1), _row(2))
    view = QTreeView()
    qtbot.addWidget(view)
    view.setUniformRowHeights(True)
    view.setModel(model)
    delegate = install_delegates(view, ORDERED_COLUMNS)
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
    hint = view.itemDelegate().sizeHint(_option(view, index), index)
    assert hint.height() >= view.fontMetrics().height() + 10


def test_rows_keep_the_padding_with_every_custom_column_hidden(qtbot: Any) -> None:
    from mcp_coder.hub.ui.delegate import custom_columns

    view, model, _ = _view(qtbot)
    for column in custom_columns(ORDERED_COLUMNS):
        view.setColumnHidden(column, True)
    view.doItemsLayout()
    font_height = view.fontMetrics().height()
    index = model.index(0, COL["title"])
    assert view.visualRect(index).height() >= font_height + 10


def test_custom_columns_are_the_chip_link_and_marker_columns() -> None:
    from mcp_coder.hub.ui.delegate import custom_columns

    ids = {ORDERED_COLUMNS[i].id for i in custom_columns(ORDERED_COLUMNS)}
    assert ids == {"issue", "status", "jenkins", "pr", "next_action"}


def test_window_paints_custom_columns_only_with_the_cell_delegate(
    make_hub_window: Any,
) -> None:
    from mcp_coder.hub.ui.delegate import CellDelegate, RowHeightDelegate

    window = make_hub_window()
    tree_wide = window.tree.itemDelegate()
    assert isinstance(tree_wide, RowHeightDelegate)
    assert not isinstance(tree_wide, CellDelegate)
    cell = window._delegate  # pylint: disable=protected-access
    assert isinstance(cell, CellDelegate)
    custom = {"issue", "status", "jenkins", "pr", "next_action"}
    columns = sorted(window.engine.columns, key=lambda spec: spec.order)
    for column, spec in enumerate(columns):
        expected = cell if spec.id in custom else None
        assert window.tree.itemDelegateForColumn(column) is expected, spec.id


def _status_view(qtbot: Any) -> tuple[Any, Any, Any]:
    from PySide6.QtWidgets import QTreeView

    from mcp_coder.hub.ui.delegate import install_delegates

    status = make_catalogue().status("status-04:plan-review")
    model = _model(_row(1, status=status))
    view = QTreeView()
    qtbot.addWidget(view)
    view.setModel(model)
    delegate = install_delegates(view, ORDERED_COLUMNS)
    view.resize(1200, 300)
    view.show()
    qtbot.waitExposed(view)
    return view, model, delegate


def test_delegate_paints_a_status_chip_into_an_image(qtbot: Any) -> None:
    from PySide6.QtGui import QImage, QPainter

    from mcp_coder.hub.ui.tree_model import PAINT_ROLE

    view, model, delegate = _status_view(qtbot)
    index = model.index(0, COL["status"])
    colour = index.data(PAINT_ROLE).chip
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
