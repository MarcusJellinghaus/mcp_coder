"""Title takes the leftover viewport width; default layout and View → Reset layout."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.hub.core.columns import COLUMNS
from tests.hub.conftest import FakeEngine

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")

ORDERED = sorted(COLUMNS, key=lambda c: c.order)
IDS = [c.id for c in ORDERED]
TITLE_COL = IDS.index("title")
REPO_COL = IDS.index("repo")
STATUS_COL = IDS.index("status")

Builder = Callable[..., Any]


def _plain_tree(qtbot: Any, width: int) -> Any:
    """A shown three-column tree; column 1 is the Title, fitted on resize."""
    from PySide6.QtGui import QStandardItemModel
    from PySide6.QtWidgets import QTreeView

    from mcp_coder.hub.ui.layout import TITLE_MIN_WIDTH, TitleFitter

    tree = QTreeView()
    qtbot.addWidget(tree)
    tree.setModel(QStandardItemModel(1, 3, tree))
    tree.header().setStretchLastSection(False)
    tree.setColumnWidth(0, 100)
    tree.setColumnWidth(2, 120)
    TitleFitter(tree, 1, lambda: TITLE_MIN_WIDTH)  # parented to the tree
    tree.resize(width, 300)
    tree.show()
    qtbot.waitExposed(tree)
    return tree


def _leftover(tree: Any, title: int) -> int:
    others = sum(
        tree.columnWidth(c)
        for c in range(tree.header().count())
        if c != title and not tree.isColumnHidden(c)
    )
    width: int = tree.viewport().width() - others
    return width


def test_title_follows_the_viewport_down_to_the_minimum(qtbot: Any) -> None:
    from mcp_coder.hub.ui.layout import TITLE_MIN_WIDTH

    tree = _plain_tree(qtbot, 800)
    qtbot.waitUntil(lambda: tree.columnWidth(1) == _leftover(tree, 1), timeout=2000)
    start = tree.columnWidth(1)
    assert start > TITLE_MIN_WIDTH

    tree.resize(1000, 300)
    qtbot.waitUntil(lambda: tree.columnWidth(1) == start + 200, timeout=2000)

    tree.resize(300, 300)
    qtbot.waitUntil(lambda: tree.columnWidth(1) == TITLE_MIN_WIDTH, timeout=2000)
    tree.resize(250, 300)
    qtbot.waitUntil(lambda: tree.viewport().width() < 250, timeout=2000)
    assert tree.columnWidth(1) == TITLE_MIN_WIDTH


def test_fit_title_keeps_the_scroll_range_in_sync(qtbot: Any) -> None:
    from PySide6.QtGui import QStandardItemModel
    from PySide6.QtWidgets import QTreeView

    from mcp_coder.hub.ui.layout import fit_title

    tree = QTreeView()
    qtbot.addWidget(tree)
    tree.setModel(QStandardItemModel(1, 3, tree))
    tree.header().setStretchLastSection(False)
    for column in range(3):
        tree.setColumnWidth(column, 500)
    tree.resize(300, 300)
    tree.show()
    qtbot.waitExposed(tree)
    bar = tree.horizontalScrollBar()
    qtbot.waitUntil(lambda: bar.maximum() > 0, timeout=2000)
    before = bar.maximum()

    fit_title(tree, 1, 200)

    assert tree.columnWidth(1) == 200
    qtbot.waitUntil(lambda: bar.maximum() == before - 300, timeout=2000)


def test_fit_title_leaves_a_hidden_title_alone(qtbot: Any) -> None:
    from mcp_coder.hub.ui.layout import fit_title

    tree = _plain_tree(qtbot, 800)
    tree.setColumnHidden(1, True)

    fit_title(tree, 1, 200)

    assert tree.isColumnHidden(1)


def _wide(qtbot: Any, window: Any, width: int) -> None:
    window.resize(width, 500)
    qtbot.waitUntil(
        lambda: window.tree.columnWidth(TITLE_COL) == _leftover(window.tree, TITLE_COL),
        timeout=2000,
    )


def _shown(qtbot: Any, make_hub_window: Builder, path: Path) -> Any:
    window = make_hub_window(FakeEngine(settings_path=path))
    window.show()
    qtbot.waitExposed(window)
    return window


def test_viewport_resize_fits_title_and_schedules_no_save(
    qtbot: Any, make_hub_window: Builder, tmp_path: Path
) -> None:
    path = tmp_path / "layout_hub.json"
    window = _shown(qtbot, make_hub_window, path)
    _wide(qtbot, window, 2400)
    start = window.tree.columnWidth(TITLE_COL)

    _wide(qtbot, window, 2600)

    assert window.tree.columnWidth(TITLE_COL) > start
    assert not window._save_timer.isActive()
    assert not path.exists() or "table" not in path.read_text(encoding="utf-8")


def test_user_resize_and_column_hide_refit_title(
    qtbot: Any, make_hub_window: Builder, tmp_path: Path
) -> None:
    window = _shown(qtbot, make_hub_window, tmp_path / "layout_hub.json")
    _wide(qtbot, window, 2400)
    tree = window.tree
    start = tree.columnWidth(TITLE_COL)

    tree.setColumnWidth(STATUS_COL, tree.columnWidth(STATUS_COL) + 40)
    assert tree.columnWidth(TITLE_COL) == start - 40
    assert window._save_timer.isActive()

    status = tree.columnWidth(STATUS_COL)
    window._header_menu().actions()[STATUS_COL].setChecked(False)
    assert tree.columnWidth(TITLE_COL) == start - 40 + status


def test_window_without_saved_layout_stays_hidden_and_fits_the_screen(
    make_hub_window: Builder,
) -> None:
    window = make_hub_window()

    assert window.isVisible() is False
    available = window.screen().availableGeometry()
    assert available.contains(window.geometry())


def test_reset_layout_restores_defaults_and_clears_saved_state(
    qtbot: Any, make_hub_window: Builder, tmp_path: Path
) -> None:
    from PySide6.QtCore import Qt

    window = _shown(qtbot, make_hub_window, tmp_path / "layout_hub.json")
    tree = window.tree
    tree.setColumnWidth(STATUS_COL, ORDERED[STATUS_COL].width + 55)
    tree.setColumnHidden(REPO_COL, True)
    tree.sortByColumn(STATUS_COL, Qt.SortOrder.DescendingOrder)
    window.docks["log"].show()
    window.save_state()
    settings = window.engine.settings
    assert settings.get("table") is not None and settings.get("window") is not None

    entry = window.menu("View").actions()[-1]
    assert entry.text() == "Reset layout"
    entry.trigger()

    assert settings.get("table") is None
    assert settings.get("window") is None
    for column, spec in enumerate(ORDERED):
        assert tree.isColumnHidden(column) is not spec.default_visible
        if spec.default_visible and spec.id != "title":
            assert tree.columnWidth(column) == spec.width
    assert tree.header().sortIndicatorSection() == -1
    assert window.docks["log"].isHidden()
    assert window.isVisible()
    assert not window._save_timer.isActive()
