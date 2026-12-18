"""Read-only text dialog and Settings → Run verify."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.hub.core.results import ActionResult
from tests.hub.fakes import FakeActionRunner, FakeEngine

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")


def _dialog_texts() -> list[str]:
    """Return the text of every open top-level dialog's text edit."""
    from PySide6.QtWidgets import QApplication, QDialog, QPlainTextEdit

    texts: list[str] = []
    for widget in QApplication.topLevelWidgets():
        if isinstance(widget, QDialog) and widget.isVisible():
            edit = widget.findChild(QPlainTextEdit)
            if edit is not None:
                texts.append(edit.toPlainText())
    return texts


def test_show_text_dialog_shows_read_only_text(qtbot: Any) -> None:
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QPlainTextEdit

    from mcp_coder.hub.ui.text_dialog import show_text_dialog

    dialog = show_text_dialog("T", "line")
    qtbot.addWidget(dialog)
    edit = dialog.findChild(QPlainTextEdit)
    assert dialog.windowTitle() == "T"
    assert dialog.isVisible()
    assert not dialog.isModal()
    assert dialog.testAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    assert edit is not None
    assert edit.isReadOnly()
    assert edit.toPlainText() == "line"


def test_parentless_dialog_is_kept_until_closed(qtbot: Any) -> None:
    from mcp_coder.hub.ui import keep_alive, text_dialog

    dialog = text_dialog.show_text_dialog("T", "line")
    qtbot.addWidget(dialog)
    assert dialog in keep_alive._open  # pylint: disable=protected-access
    dialog.close()
    assert dialog not in keep_alive._open  # pylint: disable=protected-access


def test_copy_button_puts_text_on_clipboard(qtbot: Any) -> None:
    from PySide6.QtWidgets import QApplication, QPushButton

    from mcp_coder.hub.ui.text_dialog import show_text_dialog

    dialog = show_text_dialog("T", "a\nb", copy=True)
    qtbot.addWidget(dialog)
    button = next(b for b in dialog.findChildren(QPushButton) if b.text() == "Copy")
    button.click()
    assert QApplication.clipboard().text() == "a\nb"
    assert dialog.isVisible()


def test_no_copy_button_by_default(qtbot: Any) -> None:
    from PySide6.QtWidgets import QPushButton

    from mcp_coder.hub.ui.text_dialog import show_text_dialog

    dialog = show_text_dialog("T", "x")
    qtbot.addWidget(dialog)
    assert not [b for b in dialog.findChildren(QPushButton) if b.text() == "Copy"]


def test_show_verify_output_without_payload_opens_nothing(
    qtbot: Any, tmp_path: Path
) -> None:
    del qtbot
    from mcp_coder.hub.ui.text_dialog import show_verify_output

    engine = FakeEngine(settings_path=tmp_path / "hub.json")
    before = _dialog_texts()
    show_verify_output(
        ActionResult(ok=False, message="verify timed out after 300 s"),
        None,
        None,
        engine,
        _no_run,
    )
    assert _dialog_texts() == before


def test_settings_run_verify_opens_dialog_with_output(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    from PySide6.QtWidgets import QApplication, QDialog

    engine = FakeEngine(settings_path=tmp_path / "hub.json")
    engine.runner = FakeActionRunner(
        {"run_verify": ActionResult(ok=True, payload="verify output")}
    )
    window = make_hub_window(engine)

    entry = next(
        a for a in window.menu("Settings").actions() if a.text() == "Run verify"
    )
    entry.trigger()
    qtbot.waitUntil(lambda: "verify output" in _dialog_texts(), timeout=2000)
    assert engine.runner.calls == [("run_verify", None, None)]
    for widget in QApplication.topLevelWidgets():
        if isinstance(widget, QDialog) and widget.windowTitle() == "Verify":
            widget.close()


def _no_run(action_id: str, key: Any, repo: Any) -> None:
    del action_id, key, repo


def test_text_dialog_zooms_its_monospace_font(qtbot: Any) -> None:
    from PySide6.QtGui import QFontDatabase
    from PySide6.QtWidgets import QPlainTextEdit, QWidget

    from mcp_coder.hub.ui.text_dialog import show_text_dialog
    from mcp_coder.hub.ui.zoom import ZoomController

    parent = QWidget()
    qtbot.addWidget(parent)
    zoom = ZoomController(parent)
    zoom.announce(1.5)
    fixed = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)

    dialog = show_text_dialog("t", "x", parent)
    try:
        edit = dialog.findChild(QPlainTextEdit)
        assert edit is not None
        assert edit.font().pointSizeF() == pytest.approx(fixed.pointSizeF() * 1.5)
        assert edit.font().family() == fixed.family()
    finally:
        dialog.close()
