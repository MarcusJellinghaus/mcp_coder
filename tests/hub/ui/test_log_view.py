"""The log dock: buffer drain, view filters, copy, open actions and log level."""

from __future__ import annotations

import json
import logging
import sys
import threading
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.hub.core.log_buffer import RingBufferHandler
from tests.hub.fakes import FakeEngine

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")


def _record(
    name: str = "mcp_coder.test", level: int = logging.INFO, msg: str = "hello"
) -> logging.LogRecord:
    return logging.makeLogRecord(
        {
            "name": name,
            "levelno": level,
            "levelname": logging.getLevelName(level),
            "msg": msg,
        }
    )


def _value_error() -> Any:
    try:
        raise ValueError("boom")
    except ValueError:
        return sys.exc_info()


def _buffer(engine: FakeEngine) -> RingBufferHandler:
    handler = engine.log_handlers["log_buffer"]
    assert isinstance(handler, RingBufferHandler)
    return handler


def _feed(buffer: RingBufferHandler, count: int) -> None:
    for i in range(count):
        buffer.handle(_record(msg=f"line {i}"))


@pytest.fixture(autouse=True)
def _restore_log_levels() -> Iterator[None]:
    """Restore the root logger level, which the level combo sets globally."""
    root = logging.getLogger()
    level = root.level
    yield
    root.setLevel(level)


@pytest.fixture(name="log_engine")
def fixture_log_engine(tmp_path: Path) -> Iterator[FakeEngine]:
    """A ``FakeEngine`` with a delayed ``hub.log`` handler and a ring buffer."""
    (tmp_path / "logs").mkdir()
    engine = FakeEngine(settings_path=tmp_path / "hub.json")
    file = logging.FileHandler(tmp_path / "logs" / "hub.log", delay=True)
    buffer = RingBufferHandler()
    engine.log_handlers = {"hub_file": file, "log_buffer": buffer}
    yield engine
    file.close()
    buffer.close()


@pytest.fixture(name="log_dock")
def fixture_log_dock(
    make_hub_window: Callable[..., Any], log_engine: FakeEngine
) -> Any:
    """The ``LogDock`` of a window over ``log_engine``."""
    window = make_hub_window(log_engine)
    return window.docks["log"].widget()


def test_log_dock_registered_hidden(hub_window: Any) -> None:
    from mcp_coder.hub.ui import extensions

    spec = next(spec for spec in extensions.DOCKS if spec.id == "log")
    assert spec.default_visible is False
    assert hub_window.docks["log"].isHidden()


def test_worker_thread_record_drains_on_ui_thread(
    qtbot: Any,
    log_dock: Any,
    log_engine: FakeEngine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ui_thread = threading.current_thread()
    threads: list[threading.Thread] = []
    append = log_dock.model.append_lines

    def recording(lines: Any) -> None:
        threads.append(threading.current_thread())
        append(lines)

    monkeypatch.setattr(log_dock.model, "append_lines", recording)
    worker = threading.Thread(target=lambda: _buffer(log_engine).handle(_record()))
    worker.start()
    worker.join()

    qtbot.waitUntil(lambda: log_dock.model.rowCount() == 1)
    assert threads
    assert all(thread is ui_thread for thread in threads)


def test_one_invoke_per_burst(
    qtbot: Any, log_dock: Any, log_engine: FakeEngine
) -> None:
    calls: list[object] = []

    def count(fn: object) -> None:
        calls.append(fn)

    log_dock.window().bridge.invoke.connect(count)
    _feed(_buffer(log_engine), 100)

    assert len(calls) == 1
    qtbot.waitUntil(lambda: log_dock.model.rowCount() == 100)


def test_cap_keeps_last_2000_lines(
    qtbot: Any, log_dock: Any, log_engine: FakeEngine
) -> None:
    _feed(_buffer(log_engine), 2050)

    qtbot.waitUntil(lambda: log_dock.model.rowCount() == 2000)
    assert log_dock.model.line(0).seq == 51


def test_minimum_level_filters_view_only(
    qtbot: Any, log_dock: Any, log_engine: FakeEngine
) -> None:
    buffer = _buffer(log_engine)
    level = buffer.level
    buffer.handle(_record(level=logging.INFO, msg="info"))
    buffer.handle(_record(level=logging.WARNING, msg="warning"))
    qtbot.waitUntil(lambda: log_dock.model.rowCount() == 2)

    log_dock.min_level_combo.setCurrentText("WARNING")

    assert log_dock.model.rowCount() == 1
    assert log_dock.model.line(0).message == "warning"
    assert buffer.level == level


def test_text_filter_and_launches_only(
    qtbot: Any, log_dock: Any, log_engine: FakeEngine
) -> None:
    buffer = _buffer(log_engine)
    buffer.handle(_record(name="mcp_coder.hub.launch", msg="alpha"))
    buffer.handle(_record(name="mcp_coder.hub.bot", msg="beta"))
    buffer.handle(_record(name="mcp_coder.hub.core.engine", msg="gamma"))
    qtbot.waitUntil(lambda: log_dock.model.rowCount() == 3)

    log_dock.launches_only.setChecked(True)
    shown = [log_dock.model.line(row).logger for row in range(2)]
    assert log_dock.model.rowCount() == 2
    assert shown == ["mcp_coder.hub.launch", "mcp_coder.hub.bot"]

    log_dock.text_filter.setText("BETA")
    assert log_dock.model.rowCount() == 1
    assert log_dock.model.line(0).logger == "mcp_coder.hub.bot"

    log_dock.launches_only.setChecked(False)
    log_dock.text_filter.setText("gamma")
    assert log_dock.model.rowCount() == 1
    assert log_dock.model.line(0).logger == "mcp_coder.hub.core.engine"


def test_launch_loggers_come_from_log_handlers() -> None:
    from mcp_coder.hub.core import log_handlers
    from mcp_coder.hub.ui import log_view

    assert "LAUNCH_LOGGERS" not in log_view.__all__
    assert log_view.LAUNCH_LOGGERS is log_handlers.LAUNCH_LOGGERS  # type: ignore[attr-defined]


def test_colours_and_tooltip(qtbot: Any, log_dock: Any, log_engine: FakeEngine) -> None:
    from PySide6.QtCore import Qt

    buffer = _buffer(log_engine)
    buffer.handle(_record(level=logging.INFO))
    buffer.handle(_record(level=logging.WARNING))
    buffer.handle(_record(level=logging.ERROR))
    failed = _record(level=logging.ERROR, msg="failed")
    failed.exc_info = _value_error()
    buffer.handle(failed)
    qtbot.waitUntil(lambda: log_dock.model.rowCount() == 4)

    model = log_dock.model
    role = Qt.ItemDataRole.ForegroundRole
    default = model.data(model.index(0), role)
    warning = model.data(model.index(1), role)
    error = model.data(model.index(2), role)
    assert warning != default
    assert error != default
    assert warning != error
    assert model.data(model.index(0), Qt.ItemDataRole.ToolTipRole) is None
    assert "ValueError" in model.data(model.index(3), Qt.ItemDataRole.ToolTipRole)


@pytest.fixture(name="app_window_colour")
def fixture_app_window_colour(qapp: Any) -> Iterator[Callable[[str], None]]:
    """Return ``set(colour)`` giving the app palette that ``Window``; restored after."""
    from PySide6.QtGui import QColor, QPalette

    saved = QPalette(qapp.palette())

    def set_window(colour: str) -> None:
        palette = QPalette(saved)
        palette.setColor(QPalette.ColorRole.Window, QColor(colour))
        qapp.setPalette(palette)

    yield set_window
    qapp.setPalette(saved)


def _level_colours() -> list[Any]:
    """Foreground of an INFO, a WARNING and an ERROR line, in that order."""
    from PySide6.QtCore import Qt

    from mcp_coder.hub.core.log_buffer import LogLine
    from mcp_coder.hub.ui.log_view import LogListModel

    model = LogListModel()
    model.reset_lines(
        [
            LogLine(
                seq=seq, time=0.0, level=level, logger="x", message="m", exc_text=None
            )
            for seq, level in enumerate(
                (logging.INFO, logging.WARNING, logging.ERROR), start=1
            )
        ]
    )
    role = Qt.ItemDataRole.ForegroundRole
    return [model.data(model.index(row), role) for row in range(3)]


@pytest.mark.parametrize(
    ("window", "variant"), [("#f0f0f0", 0), ("#2d2d2d", 1)], ids=["light", "dark"]
)
def test_level_colours_follow_the_app_palette(
    app_window_colour: Callable[[str], None], window: str, variant: int
) -> None:
    from mcp_coder.hub.ui import log_view

    app_window_colour(window)
    info, warning, error = _level_colours()
    assert info is None
    assert warning == log_view._WARNING_COLOURS[variant]
    assert error == log_view._ERROR_COLOURS[variant]


def test_copy_selected_rows(qtbot: Any, log_dock: Any, log_engine: FakeEngine) -> None:
    from PySide6.QtCore import QItemSelectionModel
    from PySide6.QtWidgets import QApplication

    from mcp_coder.hub.ui.log_view import format_line

    _feed(_buffer(log_engine), 3)
    qtbot.waitUntil(lambda: log_dock.model.rowCount() == 3)
    model = log_dock.model
    selection = log_dock.view.selectionModel()
    selection.select(model.index(2), QItemSelectionModel.SelectionFlag.Select)
    selection.select(model.index(0), QItemSelectionModel.SelectionFlag.Select)

    log_dock.copy_action.trigger()

    expected = f"{format_line(model.line(0))}\n{format_line(model.line(2))}"
    assert QApplication.clipboard().text() == expected


def test_open_actions(
    log_dock: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from mcp_coder.hub.ui import log_view

    opened: list[Path] = []

    def record(path: Path) -> bool:
        opened.append(path)
        return True

    monkeypatch.setattr(log_view, "open_path", record)
    logs = tmp_path / "logs"
    assert log_dock.open_file_action.isEnabled()
    assert log_dock.open_folder_action.isEnabled()

    log_dock.open_file_action.trigger()
    log_dock.open_folder_action.trigger()
    (logs / "hub.log").write_text("x", encoding="utf-8")
    log_dock.open_file_action.trigger()

    assert opened == [logs, logs, logs / "hub.log"]


def test_level_combo_sets_handlers_and_saves(
    log_dock: Any, log_engine: FakeEngine, tmp_path: Path
) -> None:
    assert log_dock.level_combo.isEnabled()
    assert log_dock.level_combo.currentText() == "INFO"

    log_dock.level_combo.setCurrentText("WARNING")

    assert log_engine.log_handlers["hub_file"].level == logging.WARNING
    assert log_engine.log_handlers["log_buffer"].level == logging.WARNING
    assert log_engine.settings.get("log.level") == "WARNING"
    saved = json.loads((tmp_path / "hub.json").read_text(encoding="utf-8"))
    assert saved["log"]["level"] == "WARNING"


def test_building_dock_changes_nothing(
    make_hub_window: Callable[..., Any],
    log_engine: FakeEngine,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from mcp_coder.hub.ui import log_view

    log_engine.settings.update("log.level", lambda _old: "WARNING", notify=False)
    root_level = logging.getLogger().level
    level_calls: list[tuple[Any, ...]] = []
    monkeypatch.setattr(
        log_view, "set_log_level", lambda *args: level_calls.append(args)
    )
    paths: list[str] = []
    update = log_engine.settings.update

    def recording(path: str, fn: Callable[[Any], Any], *, notify: bool = True) -> None:
        paths.append(path)
        update(path, fn, notify=notify)

    monkeypatch.setattr(log_engine.settings, "update", recording)

    window = make_hub_window(log_engine)
    dock = window.docks["log"].widget()

    assert logging.getLogger().level == root_level
    assert dock.level_combo.currentText() == "WARNING"
    assert not level_calls
    assert "log.level" not in paths
    saved = json.loads((tmp_path / "hub.json").read_text(encoding="utf-8"))
    assert saved["log"]["level"] == "WARNING"


def test_missing_handlers_disable_controls(hub_window: Any) -> None:
    from mcp_coder.hub.ui.log_view import LogDock

    dock = hub_window.docks["log"].widget()
    assert isinstance(dock, LogDock)
    assert not dock.level_combo.isEnabled()
    assert not dock.open_file_action.isEnabled()
    assert not dock.open_folder_action.isEnabled()
    assert dock.model.rowCount() == 0


def test_auto_scroll_unless_scrolled_up(
    qtbot: Any, log_dock: Any, log_engine: FakeEngine
) -> None:
    window = log_dock.window()
    window.show()
    window.docks["log"].show()
    qtbot.waitExposed(window)
    log_dock.view.setFixedHeight(80)
    buffer = _buffer(log_engine)
    scroll_bar = log_dock.view.verticalScrollBar()

    _feed(buffer, 50)
    qtbot.waitUntil(lambda: log_dock.model.rowCount() == 50)
    assert scroll_bar.maximum() > 0
    assert scroll_bar.value() == scroll_bar.maximum()

    _feed(buffer, 10)
    qtbot.waitUntil(lambda: log_dock.model.rowCount() == 60)
    assert scroll_bar.value() == scroll_bar.maximum()

    log_dock.view.scrollToTop()
    top = scroll_bar.value()
    _feed(buffer, 10)
    qtbot.waitUntil(lambda: log_dock.model.rowCount() == 70)
    assert scroll_bar.value() == top
    assert top < scroll_bar.maximum()


def test_multi_line_last_row_keeps_single_line_height(
    qtbot: Any, log_dock: Any, log_engine: FakeEngine
) -> None:
    from PySide6.QtCore import Qt

    window = log_dock.window()
    window.show()
    window.docks["log"].show()
    qtbot.waitExposed(window)
    buffer = _buffer(log_engine)
    model = log_dock.model
    view = log_dock.view

    _feed(buffer, 3)
    qtbot.waitUntil(lambda: model.rowCount() == 3)
    height = view.visualRect(model.index(0)).height()

    message = "UI stalled\nsample 1\nsample 2"
    buffer.handle(_record(msg=message))
    qtbot.waitUntil(lambda: model.rowCount() == 4)

    assert view.visualRect(model.index(0)).height() == height
    assert view.visualRect(model.index(3)).height() == height
    display = model.data(model.index(3), Qt.ItemDataRole.DisplayRole)
    assert display.endswith("UI stalled (+2 lines)")
    assert model.data(model.index(3), Qt.ItemDataRole.ToolTipRole) == message


def test_deleted_dock_ignores_queued_drain(
    qtbot: Any,
    log_dock: Any,
    log_engine: FakeEngine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from PySide6.QtCore import QCoreApplication, QEvent

    window = log_dock.window()
    gate = log_dock._gate  # pylint: disable=protected-access
    buffer = _buffer(log_engine)
    buffer.handle(_record(msg="queued"))
    wakes: list[int] = []
    monkeypatch.setattr(gate, "_wake", lambda: wakes.append(1))

    window.docks["log"].deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    qtbot.wait(50)
    buffer.handle(_record(msg="after"))
    qtbot.wait(50)

    assert not gate.take()
    assert not wakes
