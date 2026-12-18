"""HubMainWindow: tree, footer, column chooser, selection and close hooks."""

from __future__ import annotations

import dataclasses
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.hub.core.columns import COLUMNS
from mcp_coder.hub.core.groups import leaf
from mcp_coder.hub.core.model import Attention, FooterItem, GroupNode, RowView
from tests.hub.builders import DEFAULT_REPO, make_row, make_snapshot
from tests.hub.fakes import FakeEngine

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")

ORDERED_COLUMNS = sorted(COLUMNS, key=lambda c: c.order)
TITLE_COL = [c.id for c in ORDERED_COLUMNS].index("title")


def _row(number: int) -> RowView:
    return make_row(
        key=(DEFAULT_REPO, number),
        title=f"Issue {number}",
        url=f"https://github.com/{DEFAULT_REPO}/issues/{number}",
    )


def _top_count(window: Any) -> int:
    from PySide6.QtCore import QModelIndex

    count: int = window.model.rowCount(QModelIndex())
    return count


def _emit(qtbot: Any, window: Any, top_level: int) -> None:
    window.engine.emit_next()
    qtbot.waitUntil(lambda: _top_count(window) == top_level, timeout=2000)


def _engine(tmp_path: Path, *snapshots: Any, **kwargs: Any) -> FakeEngine:
    return FakeEngine(snapshots, settings_path=tmp_path / "hub.json", **kwargs)


def test_window_opens_with_title_and_columns(qtbot: Any, hub_window: Any) -> None:
    hub_window.show()
    qtbot.waitExposed(hub_window)
    assert hub_window.windowTitle() == "mcp-coder hub"
    assert hub_window.tree.model() is hub_window.model
    assert hub_window.model.columnCount() == len(COLUMNS)
    assert hub_window.tree.header().sortIndicatorSection() == -1
    assert not hub_window.tree.header().sectionsMovable()


def test_view_menu_has_theme_submenu_before_zoom(hub_window: Any) -> None:
    labels = [a.text() for a in hub_window.menu("View").actions()]

    assert "Theme" in labels
    assert labels.index("Theme") < labels.index("Zoom in")
    theme_entry = hub_window.menu("View").actions()[labels.index("Theme")]
    assert theme_entry.menu() is not None


def test_emitted_snapshot_renders_rows_and_label_only_groups(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    from PySide6.QtCore import QModelIndex

    plain, member_a, member_b = _row(1), _row(2), _row(3)
    header = GroupNode(
        key=(DEFAULT_REPO, 9),
        label="Epic",
        row=None,
        children=[leaf(member_a), leaf(member_b)],
        summary=None,
    )
    plain_node = leaf(plain)
    snapshot = make_snapshot(
        rows=[plain, member_a, member_b], groups=(plain_node, header)
    )
    window = make_hub_window(_engine(tmp_path, snapshot))

    _emit(qtbot, window, 2)

    model = window.model
    group = model.index(1, TITLE_COL, QModelIndex())
    assert model.data(group) == "Epic — 2"
    parent = model.index(1, 0, QModelIndex())
    assert model.rowCount(parent) == 2
    children = [model.data(model.index(r, TITLE_COL, parent)) for r in range(2)]
    assert children == ["Issue 2", "Issue 3"]


def test_footer_labels_show_text_tooltip_and_attention(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    from PySide6.QtWidgets import QLabel

    from mcp_coder.hub.ui.tree_model import ATTENTION_COLOURS

    first = make_snapshot(
        rows=[_row(1)],
        footer=(FooterItem("Last fetch 12:00", "repo: 12:00", Attention.RED, "fetch"),),
    )
    second = make_snapshot(rows=[_row(1)], footer=(FooterItem("Plain", id="fetch"),))
    window = make_hub_window(_engine(tmp_path, first, second))

    _emit(qtbot, window, 1)
    labels = window.statusBar().findChildren(QLabel)
    red = [label for label in labels if label.text() == "Last fetch 12:00"]
    assert len(red) == 1
    assert red[0].toolTip() == "repo: 12:00"
    assert ATTENTION_COLOURS[Attention.RED].name() in red[0].styleSheet()

    window.engine.emit_next()
    qtbot.waitUntil(
        lambda: window.footer.labels["fetch"].text() == "Plain", timeout=2000
    )
    assert window.footer.labels["fetch"] is red[0]
    assert window.footer.labels["fetch"].styleSheet() == ""


def test_footer_click_runs_the_item_action_on_the_engine(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    from PySide6.QtCore import Qt

    snapshot = make_snapshot(
        rows=[_row(1)],
        footer=(FooterItem("alerts", id="alerts", action="open_alerts"),),
    )
    window = make_hub_window(_engine(tmp_path, snapshot))
    _emit(qtbot, window, 1)

    qtbot.mouseClick(window.footer.labels["alerts"], Qt.MouseButton.LeftButton)

    qtbot.waitUntil(lambda: bool(window.engine.runner.calls), timeout=2000)
    assert window.engine.runner.calls == [("open_alerts", None, None)]


def test_column_chooser_lists_every_header_and_hides_columns(
    hub_window: Any,
) -> None:
    menu = hub_window._header_menu()
    entries = menu.actions()
    assert [entry.text() for entry in entries] == [c.header for c in ORDERED_COLUMNS]
    assert all(entry.isCheckable() for entry in entries)
    assert [entry.isChecked() for entry in entries] == [
        c.default_visible for c in ORDERED_COLUMNS
    ]

    entries[TITLE_COL].setChecked(False)
    assert hub_window.tree.isColumnHidden(TITLE_COL)
    assert not hub_window._header_menu().actions()[TITLE_COL].isChecked()

    entries[TITLE_COL].setChecked(True)
    assert not hub_window.tree.isColumnHidden(TITLE_COL)


def test_column_chooser_is_deleted_after_use(qtbot: Any, hub_window: Any) -> None:
    from PySide6.QtCore import QPoint, QTimer
    from PySide6.QtWidgets import QApplication

    shown: list[int] = []
    destroyed: list[bool] = []

    def close_popup() -> None:
        menu = QApplication.activePopupWidget()
        try:
            shown.append(len(menu.actions()))
            menu.destroyed.connect(lambda *_: destroyed.append(True))
        finally:
            menu.close()

    QTimer.singleShot(50, close_popup)
    hub_window._on_header_menu_requested(QPoint(0, 0))

    assert shown == [len(ORDERED_COLUMNS)]
    qtbot.waitUntil(lambda: destroyed == [True], timeout=2000)


def test_view_menu_has_columns_submenu_after_theme(hub_window: Any) -> None:
    actions = hub_window.menu("View").actions()
    labels = [a.text() for a in actions]

    columns_entry = actions[labels.index("Theme") + 1]
    assert columns_entry.text() == "Columns"
    assert columns_entry.menu() is hub_window.columns_menu
    assert labels[-1] == "Reset layout"


def test_view_columns_menu_lists_headers_with_visibility(hub_window: Any) -> None:
    hub_window.columns_menu.aboutToShow.emit()

    entries = hub_window.columns_menu.actions()
    assert [entry.text() for entry in entries] == [c.header for c in ORDERED_COLUMNS]
    assert all(entry.isCheckable() for entry in entries)
    assert [entry.isChecked() for entry in entries] == [
        c.default_visible for c in ORDERED_COLUMNS
    ]


def test_view_columns_menu_hides_column_like_header_menu(hub_window: Any) -> None:
    hub_window.columns_menu.aboutToShow.emit()

    hub_window.columns_menu.actions()[TITLE_COL].setChecked(False)

    assert hub_window.tree.isColumnHidden(TITLE_COL)
    assert not hub_window._header_menu().actions()[TITLE_COL].isChecked()


def test_view_columns_menu_follows_header_menu_on_show(hub_window: Any) -> None:
    hub_window._header_menu().actions()[TITLE_COL].setChecked(False)

    hub_window.columns_menu.aboutToShow.emit()

    assert not hub_window.columns_menu.actions()[TITLE_COL].isChecked()


def test_column_hidden_by_default_and_initial_widths(
    make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    columns = [
        (
            dataclasses.replace(spec, default_visible=False, width=77)
            if spec.id == "repo"
            else spec
        )
        for spec in COLUMNS
    ]
    window = make_hub_window(_engine(tmp_path, columns=columns))
    repo_col = [c.id for c in ORDERED_COLUMNS].index("repo")
    assert window.tree.isColumnHidden(repo_col)
    entry = window._header_menu().actions()[repo_col]
    assert not entry.isChecked()
    status_col = [c.id for c in ORDERED_COLUMNS].index("status")
    assert window.tree.columnWidth(status_col) == ORDERED_COLUMNS[status_col].width

    entry.setChecked(True)
    assert window.tree.columnWidth(repo_col) == 77


def test_select_issue_selects_the_row(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    window = make_hub_window(_engine(tmp_path, make_snapshot(rows=[_row(1), _row(2)])))
    _emit(qtbot, window, 2)

    assert window.select_issue((DEFAULT_REPO, 2)) is True
    current = window.tree.currentIndex()
    assert window.model.row_view(current).key == (DEFAULT_REPO, 2)
    assert window.select_issue((DEFAULT_REPO, 404)) is False


def test_show_and_raise_shows_the_window(qtbot: Any, hub_window: Any) -> None:
    hub_window.show_and_raise()
    qtbot.waitExposed(hub_window)
    assert hub_window.isVisible()


def test_close_hook_returning_true_hides_instead_of_closing(
    qtbot: Any, hub_window: Any
) -> None:
    hub_window.show()
    qtbot.waitExposed(hub_window)
    calls: list[str] = []

    def keep() -> bool:
        calls.append("keep")
        return True

    hub_window.close_hooks.append(keep)
    assert hub_window.close() is False
    assert calls == ["keep"]
    assert not hub_window.isVisible()
    assert hub_window.engine.stopped is False


def test_close_hook_returning_false_closes(qtbot: Any, hub_window: Any) -> None:
    hub_window.show()
    qtbot.waitExposed(hub_window)
    hub_window.close_hooks.append(lambda: False)
    assert hub_window.close() is True
    assert not hub_window.isVisible()
    assert hub_window.engine.stopped is False


def _dark_palette() -> Any:
    from PySide6.QtGui import QColor, QPalette

    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor("#2d2d2d"))
    palette.setColor(QPalette.ColorRole.Base, QColor("#2a2a2a"))
    palette.setColor(QPalette.ColorRole.Mid, QColor("#505050"))
    return palette


@pytest.fixture
def restore_app_palette(qapp: Any) -> Iterator[None]:
    """Restore the application palette a test changed, at teardown."""
    from PySide6.QtGui import QGuiApplication

    del qapp
    saved = QGuiApplication.palette()
    yield
    QGuiApplication.setPalette(saved)


def test_palette_change_reapplies_the_chrome(qtbot: Any, hub_window: Any) -> None:
    from mcp_coder.hub.ui.chrome import chrome_colours

    dark = _dark_palette()
    tint = chrome_colours(dark)[0].name()
    assert tint not in hub_window.toolbar.styleSheet()

    hub_window.setPalette(dark)

    qtbot.waitUntil(lambda: tint in hub_window.toolbar.styleSheet(), timeout=2000)


def test_palette_change_reapplies_the_switch_colours(
    qtbot: Any, hub_window: Any
) -> None:
    from mcp_coder.hub.ui.chrome import DARK_SWITCH_COLOURS

    dark_fill = DARK_SWITCH_COLOURS[0]
    assert dark_fill not in hub_window.toolbar.styleSheet()

    hub_window.setPalette(_dark_palette())

    qtbot.waitUntil(lambda: dark_fill in hub_window.toolbar.styleSheet(), timeout=2000)


def test_palette_change_rerenders_the_footer(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    from mcp_coder.hub.ui.theme import DARK_BACKGROUNDS

    snapshot = make_snapshot(
        rows=[_row(1)],
        footer=(FooterItem("Last fetch 12:00", None, Attention.RED, "fetch"),),
    )
    window = make_hub_window(_engine(tmp_path, snapshot))
    _emit(qtbot, window, 1)
    label = window.footer.labels["fetch"]
    dark_red = DARK_BACKGROUNDS["#f9c9c9"]
    assert dark_red not in label.styleSheet()

    window.setPalette(_dark_palette())

    qtbot.waitUntil(lambda: dark_red in label.styleSheet(), timeout=2000)


def test_app_palette_change_resets_the_model_palette_cache(
    qtbot: Any,
    make_hub_window: Callable[..., Any],
    tmp_path: Path,
    restore_app_palette: None,
) -> None:
    from PySide6.QtCore import QModelIndex, Qt
    from PySide6.QtGui import QGuiApplication

    from mcp_coder.hub.ui.tree_model import header_band

    del restore_app_palette

    member = _row(2)
    group = GroupNode(
        key=(DEFAULT_REPO, 9),
        label="Epic",
        row=None,
        children=[leaf(member)],
        summary=None,
    )
    window = make_hub_window(
        _engine(tmp_path, make_snapshot(rows=[member], groups=(group,)))
    )
    _emit(qtbot, window, 1)
    model = window.model
    bg = Qt.ItemDataRole.BackgroundRole
    index = model.index(0, TITLE_COL, QModelIndex())
    light_band = model.data(index, bg)
    dark = _dark_palette()
    assert header_band(dark) != light_band

    QGuiApplication.setPalette(dark)

    qtbot.waitUntil(lambda: model.data(index, bg) == header_band(dark), timeout=2000)
