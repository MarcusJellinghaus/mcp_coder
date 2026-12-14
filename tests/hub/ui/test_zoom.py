"""Zoom: View menu shortcuts, Ctrl+wheel, base widths, persistence, Repos dialog."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.hub.core.actions.menu import ReposPayload
from mcp_coder.hub.core.columns import COLUMNS
from tests.hub.builders import make_snapshot
from tests.hub.fakes import FakeEngine

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")

ORDERED = sorted(COLUMNS, key=lambda c: c.order)
IDS = [c.id for c in ORDERED]
TITLE_COL = IDS.index("title")
STATUS_COL = IDS.index("status")

Builder = Callable[..., Any]


def _app_point_size() -> float:
    from PySide6.QtWidgets import QApplication

    size: float = QApplication.font().pointSizeF()
    return size


def _widths(window: Any) -> list[int]:
    return [
        window.tree.columnWidth(column)
        for column in range(len(ORDERED))
        if column != TITLE_COL
    ]


def _shown(qtbot: Any, window: Any) -> Any:
    window.show()
    qtbot.waitExposed(window)
    return window


def _entry(window: Any, label: str) -> Any:
    return next(a for a in window.menu("View").actions() if a.text() == label)


# ------------------------------------------------------------------ helpers


@pytest.mark.parametrize(
    ("level", "direction", "expected"),
    [
        (1.0, 1, 1.1),
        (1.0, -1, 0.9),
        (1.25, 1, 1.5),
        (2.0, 1, 2.0),
        (0.8, -1, 0.8),
        (1.3, 1, 1.5),
        (1.3, -1, 1.25),
        (1.1, 0, 1.1),
    ],
)
def test_step_zoom_moves_one_step_and_clamps(
    level: float, direction: int, expected: float
) -> None:
    from mcp_coder.hub.ui.zoom import step_zoom

    assert step_zoom(level, direction) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [(1.25, 1.25), (2, 2.0), (5.0, 2.0), (0.1, 0.8), (0, 1.0), (True, 1.0), ("x", 1.0)],
)
def test_zoom_level_validates_a_saved_value(value: Any, expected: float) -> None:
    from mcp_coder.hub.ui.zoom import zoom_level

    assert zoom_level(value) == expected


def test_zoomed_font_scales_the_point_size(qapp: Any) -> None:
    from PySide6.QtGui import QFont

    from mcp_coder.hub.ui.zoom import zoomed_font

    del qapp
    base = QFont()
    base.setPointSizeF(10.0)

    font = zoomed_font(base, 1.5)

    assert font.pointSizeF() == pytest.approx(15.0)
    assert base.pointSizeF() == pytest.approx(10.0)


# ------------------------------------------------------------- main window


def test_keyboard_shortcuts_zoom_the_tree_font(make_hub_window: Builder) -> None:
    from PySide6.QtGui import QKeySequence

    window = make_hub_window()
    base = _app_point_size()

    def press(key: str) -> None:
        """Trigger the View entry bound to ``key``.

        Offscreen windows never become active, so a key press cannot reach
        the shortcut map; the entry owning the sequence is triggered instead.
        """
        sequence = QKeySequence(key)
        action = next(
            a for a in window.menu("View").actions() if sequence in a.shortcuts()
        )
        action.trigger()

    press("Ctrl+=")
    assert window.zoom == pytest.approx(1.1)
    assert window.tree.font().pointSizeF() == pytest.approx(base * 1.1)
    assert window.footer.font().pointSizeF() == pytest.approx(base * 1.1)

    press("Ctrl++")
    assert window.tree.font().pointSizeF() == pytest.approx(base * 1.25)

    press("Ctrl+-")
    press("Ctrl+-")
    press("Ctrl+-")
    assert window.tree.font().pointSizeF() == pytest.approx(base * 0.9)

    press("Ctrl+0")
    assert window.zoom == 1.0
    assert window.tree.font().pointSizeF() == pytest.approx(base)


def test_view_menu_has_zoom_entries_with_shortcuts(make_hub_window: Builder) -> None:
    from PySide6.QtGui import QKeySequence

    window = make_hub_window()

    def keys(label: str) -> list[str]:
        return [
            s.toString(QKeySequence.SequenceFormat.PortableText)
            for s in _entry(window, label).shortcuts()
        ]

    assert keys("Zoom in") == ["Ctrl++", "Ctrl+="]
    assert keys("Zoom out") == ["Ctrl+-"]
    assert keys("Reset zoom") == ["Ctrl+0"]
    assert window.menu("View").actions()[-1].text() == "Reset layout"


def test_zoom_in_then_out_restores_the_exact_widths(make_hub_window: Builder) -> None:
    window = make_hub_window()
    window.tree.setColumnWidth(STATUS_COL, 137)  # a user resize
    before = _widths(window)

    for label in ("Zoom in", "Zoom in", "Zoom in", "Zoom out", "Zoom out", "Zoom out"):
        _entry(window, label).trigger()

    assert window.zoom == 1.0
    assert _widths(window) == before


def test_zoom_scales_the_widths_from_the_base_widths(make_hub_window: Builder) -> None:
    window = make_hub_window()
    window.tree.setColumnWidth(STATUS_COL, 137)

    window.set_zoom(1.5)

    assert window.tree.columnWidth(STATUS_COL) == round(137 * 1.5)
    assert window._base_widths["status"] == 137


def test_user_resize_while_zoomed_sets_the_base_width(
    make_hub_window: Builder,
) -> None:
    window = make_hub_window()
    window.set_zoom(1.25)

    window.tree.setColumnWidth(STATUS_COL, 150)
    window.set_zoom(1.0)

    assert window._base_widths["status"] == 120
    assert window.tree.columnWidth(STATUS_COL) == 120


def test_ctrl_wheel_zooms_and_is_consumed(qtbot: Any, make_hub_window: Builder) -> None:
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtGui import QWheelEvent
    from PySide6.QtWidgets import QApplication

    window = _shown(qtbot, make_hub_window())
    viewport = window.tree.viewport()

    def wheel(modifiers: Any, delta: int) -> bool:
        event = QWheelEvent(
            QPointF(10, 10),
            QPointF(viewport.mapToGlobal(QPoint(10, 10))),
            QPoint(0, 0),
            QPoint(0, delta),
            Qt.MouseButton.NoButton,
            modifiers,
            Qt.ScrollPhase.NoScrollPhase,
            False,
        )
        handled: bool = QApplication.sendEvent(viewport, event)
        return handled

    assert wheel(Qt.KeyboardModifier.ControlModifier, 120) is True
    assert window.zoom == pytest.approx(1.1)
    assert wheel(Qt.KeyboardModifier.ControlModifier, -120) is True
    assert window.zoom == 1.0

    wheel(Qt.KeyboardModifier.NoModifier, 120)
    assert window.zoom == 1.0


def test_set_zoom_updates_the_scroll_range_without_recording_resizes(
    qtbot: Any, make_hub_window: Builder
) -> None:
    window = _shown(qtbot, make_hub_window())
    window.resize(400, 400)
    bar = window.tree.horizontalScrollBar()
    qtbot.waitUntil(lambda: bar.maximum() > 0, timeout=2000)
    before = bar.maximum()
    bases = dict(window._base_widths)

    window.set_zoom(1.5)

    qtbot.waitUntil(lambda: bar.maximum() > before, timeout=2000)
    assert window._base_widths == bases


def test_zoom_is_saved_after_the_debounce(qtbot: Any, make_hub_window: Builder) -> None:
    window = make_hub_window()
    settings = window.engine.settings

    window.set_zoom(1.25)

    assert settings.get("zoom") is None
    assert window._save_timer.isActive()
    qtbot.waitUntil(lambda: settings.get("zoom") == 1.25, timeout=2000)


def test_startup_applies_the_saved_zoom_and_keeps_saved_widths(
    make_hub_window: Builder, tmp_path: Path
) -> None:
    engine = FakeEngine(settings_path=tmp_path / "zoom_hub.json")
    table = {"columns": {"status": {"visible": True, "width": 173}}}
    engine.settings.update("table", lambda _old: table, notify=False)
    engine.settings.update("zoom", lambda _old: 1.25, notify=False)

    window = make_hub_window(engine)

    assert window.zoom == 1.25
    assert window.tree.font().pointSizeF() == pytest.approx(_app_point_size() * 1.25)
    assert window.tree.columnWidth(STATUS_COL) == 173
    assert window._base_widths["status"] == pytest.approx(173 / 1.25)
    assert not window._save_timer.isActive()


def test_reset_layout_returns_to_zoom_one(make_hub_window: Builder) -> None:
    window = make_hub_window()
    window.set_zoom(1.5)
    window.save_table()

    _entry(window, "Reset layout").trigger()

    assert window.zoom == 1.0
    assert window.engine.settings.get("zoom") is None
    assert window.tree.font().pointSizeF() == pytest.approx(_app_point_size())
    assert window.tree.columnWidth(STATUS_COL) == ORDERED[STATUS_COL].width


def test_indentation_follows_the_zoom(make_hub_window: Builder, tmp_path: Path) -> None:
    window = make_hub_window()

    window.set_zoom(1.5)
    assert window.tree.indentation() == 24
    window.set_zoom(2.0)
    assert window.tree.indentation() == 32
    _entry(window, "Reset layout").trigger()
    assert window.tree.indentation() == 16

    engine = FakeEngine(settings_path=tmp_path / "zoom_hub.json")
    engine.settings.update("zoom", lambda _old: 1.5, notify=False)
    assert make_hub_window(engine).tree.indentation() == 24


# ------------------------------------------------------------- Repos dialog


def test_repo_dialog_uses_the_saved_zoom(qtbot: Any, tmp_path: Path) -> None:
    from mcp_coder.hub.ui.repo_dialog import RepoDialog

    engine = FakeEngine(settings_path=tmp_path / "zoom_hub.json")
    engine.settings.update("zoom", lambda _old: 1.5, notify=False)
    payload = ReposPayload(repos=(), no_launch=False, snapshot=make_snapshot())

    dialog = RepoDialog(payload, engine, lambda *_args: None)
    qtbot.addWidget(dialog)

    assert dialog.font().pointSizeF() == pytest.approx(_app_point_size() * 1.5)


def _dialog_shortcut(dialog: Any, key: str) -> Any:
    from PySide6.QtGui import QKeySequence, QShortcut

    sequence = QKeySequence(key)
    return next(s for s in dialog.findChildren(QShortcut) if s.key() == sequence)


def _dialog_wheel(dialog: Any, delta: int) -> bool:
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtGui import QWheelEvent
    from PySide6.QtWidgets import QApplication

    viewport = dialog.table.viewport()
    event = QWheelEvent(
        QPointF(5, 5),
        QPointF(viewport.mapToGlobal(QPoint(5, 5))),
        QPoint(0, 0),
        QPoint(0, delta),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.ControlModifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )
    handled: bool = QApplication.sendEvent(viewport, event)
    return handled


def _repo_dialog(qtbot: Any, engine: Any, zoom: Any = None) -> Any:
    from mcp_coder.hub.ui.repo_dialog import RepoDialog

    payload = ReposPayload(repos=(), no_launch=False, snapshot=make_snapshot())
    dialog = RepoDialog(payload, engine, lambda *_args: None, None, zoom)
    qtbot.addWidget(dialog)
    return dialog


def test_open_repo_dialog_follows_the_main_window_zoom(
    qtbot: Any, make_hub_window: Builder
) -> None:
    window = make_hub_window()
    window.set_zoom(1.25)
    dialog = _repo_dialog(qtbot, window.engine, window.zoom_controller)
    assert dialog.font().pointSizeF() == pytest.approx(_app_point_size() * 1.25)

    window.set_zoom(1.5)

    assert dialog.zoom == 1.5
    assert dialog.font().pointSizeF() == pytest.approx(_app_point_size() * 1.5)


@pytest.mark.parametrize(
    ("key", "expected"), [("Ctrl+=", 1.1), ("Ctrl++", 1.1), ("Ctrl+-", 0.9)]
)
def test_repo_dialog_shortcuts_zoom_window_and_dialog(
    qtbot: Any, make_hub_window: Builder, key: str, expected: float
) -> None:
    window = make_hub_window()
    dialog = _repo_dialog(qtbot, window.engine, window.zoom_controller)

    _dialog_shortcut(dialog, key).activated.emit()

    assert window.zoom == pytest.approx(expected)
    assert dialog.zoom == pytest.approx(expected)
    assert window._save_timer.isActive()


def test_repo_dialog_reset_shortcut_returns_to_zoom_one(
    qtbot: Any, make_hub_window: Builder
) -> None:
    window = make_hub_window()
    window.set_zoom(1.5)
    dialog = _repo_dialog(qtbot, window.engine, window.zoom_controller)

    _dialog_shortcut(dialog, "Ctrl+0").activated.emit()

    assert window.zoom == 1.0
    assert dialog.font().pointSizeF() == pytest.approx(_app_point_size())


def test_repo_dialog_ctrl_wheel_zooms(qtbot: Any, make_hub_window: Builder) -> None:
    window = make_hub_window()
    dialog = _repo_dialog(qtbot, window.engine, window.zoom_controller)

    assert _dialog_wheel(dialog, 120) is True

    assert window.zoom == pytest.approx(1.1)
    assert dialog.zoom == pytest.approx(1.1)


def test_repo_dialog_without_controller_zooms_itself(
    qtbot: Any, tmp_path: Path
) -> None:
    engine = FakeEngine(settings_path=tmp_path / "zoom_hub.json")
    dialog = _repo_dialog(qtbot, engine)

    _dialog_shortcut(dialog, "Ctrl+=").activated.emit()

    assert dialog.zoom == pytest.approx(1.1)
    assert dialog.font().pointSizeF() == pytest.approx(_app_point_size() * 1.1)


def test_find_zoom_controller_from_a_widget_of_the_window(
    make_hub_window: Builder,
) -> None:
    from mcp_coder.hub.ui.zoom import find_zoom_controller

    window = make_hub_window()

    assert find_zoom_controller(window.tree) is window.zoom_controller
