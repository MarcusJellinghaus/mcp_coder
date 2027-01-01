"""``open_path`` and Settings → Open config."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.hub.core.model import CONFIG_ERROR_ACTION, ConfigProblem, FooterItem
from mcp_coder.hub.core.results import ActionResult
from tests.hub.builders import make_snapshot
from tests.hub.fakes import FakeActionRunner, FakeEngine

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")


def test_open_path_opens_a_file_and_a_folder(
    opened_urls: list[Any], tmp_path: Path
) -> None:
    from PySide6.QtCore import QUrl

    from mcp_coder.hub.ui.desktop import open_path

    assert open_path(tmp_path / "f.toml") is True
    assert open_path(tmp_path) is True
    assert opened_urls == [
        QUrl.fromLocalFile(str(tmp_path / "f.toml")),
        QUrl.fromLocalFile(str(tmp_path)),
    ]


def test_open_path_returns_qt_failure(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from PySide6.QtGui import QDesktopServices

    from mcp_coder.hub.ui.desktop import open_path

    monkeypatch.setattr(QDesktopServices, "openUrl", staticmethod(lambda url: False))
    assert open_path(tmp_path) is False


def test_settings_open_config_opens_the_config_file(
    qtbot: Any,
    opened_urls: list[Any],
    make_hub_window: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    from PySide6.QtCore import QUrl

    from mcp_coder.hub.ui import desktop

    config = tmp_path / "config.toml"
    monkeypatch.setattr(desktop, "get_config_file_path", lambda: config)
    engine = FakeEngine(settings_path=tmp_path / "hub.json")
    engine.runner = FakeActionRunner({"open_config": ActionResult(ok=True)})
    window = make_hub_window(engine)

    entry = next(
        a for a in window.menu("Settings").actions() if a.text() == "Open config"
    )
    entry.trigger()
    qtbot.waitUntil(lambda: len(opened_urls) == 1, timeout=2000)
    assert engine.runner.calls == [("open_config", None, None)]
    assert opened_urls == [QUrl.fromLocalFile(str(config))]


def test_open_config_logs_when_nothing_opens(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    from mcp_coder.hub.ui import desktop

    config = tmp_path / "config.toml"
    monkeypatch.setattr(desktop, "get_config_file_path", lambda: config)
    monkeypatch.setattr(desktop, "open_path", lambda path: False)
    engine = FakeEngine(settings_path=tmp_path / "hub.json")
    with caplog.at_level("WARNING", logger=desktop.__name__):
        desktop.open_config(ActionResult(ok=True), None, None, engine, _no_run)
    assert f"Could not open {config}" in caplog.text


def test_open_config_failed_result_opens_nothing(
    opened_urls: list[Any], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from mcp_coder.hub.ui import desktop

    monkeypatch.setattr(desktop, "get_config_file_path", lambda: tmp_path / "c.toml")
    engine = FakeEngine(settings_path=tmp_path / "hub.json")

    desktop.open_config(
        ActionResult(ok=False, message="hub is stopping"), None, None, engine, _no_run
    )

    assert not opened_urls


def _config_error_dialogs() -> list[Any]:
    from PySide6.QtWidgets import QApplication, QDialog

    return [
        widget
        for widget in QApplication.topLevelWidgets()
        if isinstance(widget, QDialog)
        and widget.windowTitle() == "Config error"
        and widget.isVisible()
    ]


def _button(dialog: Any, text: str) -> Any:
    from PySide6.QtWidgets import QPushButton

    return next(b for b in dialog.findChildren(QPushButton) if b.text() == text)


def test_config_error_click_opens_a_window_with_the_message(
    qtbot: Any,
    opened_urls: list[Any],
    make_hub_window: Callable[..., Any],
    tmp_path: Path,
) -> None:
    from PySide6.QtCore import Qt, QUrl
    from PySide6.QtWidgets import QApplication, QPlainTextEdit

    config = tmp_path / "config.toml"
    problem = ConfigProblem(config, 3, "TOML parse error\nsecond line")
    item = FooterItem(
        "config error", id="engine_state", zone="left", action=CONFIG_ERROR_ACTION
    )
    engine = FakeEngine(
        [make_snapshot(footer=(item,), config_error=problem)],
        settings_path=tmp_path / "hub.json",
    )
    engine.runner = FakeActionRunner(
        {CONFIG_ERROR_ACTION: ActionResult(ok=True, payload=problem)}
    )
    window = make_hub_window(engine)
    engine.emit_next()
    qtbot.waitUntil(lambda: "engine_state" in window.footer.labels, timeout=2000)

    qtbot.mouseClick(window.footer.labels["engine_state"], Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: len(_config_error_dialogs()) == 1, timeout=2000)
    (dialog,) = _config_error_dialogs()
    assert dialog.findChild(QPlainTextEdit).toPlainText() == problem.message

    QApplication.clipboard().clear()
    _button(dialog, "Copy").click()
    assert QApplication.clipboard().text() == problem.message

    _button(dialog, "Open config.toml").click()
    assert opened_urls == [QUrl.fromLocalFile(str(config))]

    qtbot.mouseClick(window.footer.labels["engine_state"], Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: len(_config_error_dialogs()) == 2, timeout=2000)
    for opened in _config_error_dialogs():
        opened.close()


def test_config_error_without_a_problem_opens_nothing(tmp_path: Path) -> None:
    from mcp_coder.hub.ui.desktop import show_config_error

    engine = FakeEngine(settings_path=tmp_path / "hub.json")

    show_config_error(ActionResult(ok=True), None, None, engine, _no_run)

    assert not _config_error_dialogs()


def test_config_error_open_logs_when_nothing_opens(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    qtbot: Any,
) -> None:
    from mcp_coder.hub.ui import desktop

    config = tmp_path / "config.toml"
    monkeypatch.setattr(desktop, "open_path", lambda path: False)
    engine = FakeEngine(settings_path=tmp_path / "hub.json")
    result = ActionResult(ok=True, payload=ConfigProblem(config, None, "broken"))
    desktop.show_config_error(result, None, None, engine, _no_run)
    (dialog,) = _config_error_dialogs()
    qtbot.addWidget(dialog)

    with caplog.at_level("WARNING", logger=desktop.__name__):
        _button(dialog, "Open config.toml").click()

    assert f"Could not open {config}" in caplog.text
    dialog.close()


def _no_run(action_id: str, key: Any, repo: Any) -> None:
    del action_id, key, repo
