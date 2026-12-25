"""Tests for ``run_hub``: engine, bridge and window wiring, Ctrl+C, quit."""

from __future__ import annotations

import json
import logging
import signal
import sys
import threading
from collections.abc import Callable, Iterator, Mapping
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.hub.core import instance
from mcp_coder.hub.core.about import AboutInfo
from mcp_coder.hub.core.log_buffer import RingBufferHandler, set_log_level
from mcp_coder.hub.core.model import HubSnapshot
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.settings import SETTINGS_VERSION, SETTINGS_VERSION_KEY
from mcp_coder.mcp_workspace import file_lock
from tests.hub.builders import make_row, make_snapshot
from tests.hub.fakes import FakeEngine

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")

_POLL_MS = 20
_POLL_LIMIT = 250

_STUB_ABOUT = AboutInfo(
    text="",
    log_lines=(
        "mcp-coder hub 9.9.9 (Python 3.0.0, Qt 6.0.0)",
        "environment: stub-prefix, mcp-coder installed → stub-dir",
    ),
)


def _hub_windows() -> list[Any]:
    from PySide6.QtWidgets import QApplication

    from mcp_coder.hub.ui.main_window import HubMainWindow

    return [w for w in QApplication.topLevelWidgets() if isinstance(w, HubMainWindow)]


@pytest.fixture(autouse=True)
def _restore_root_level() -> Iterator[None]:
    """Restore the root logger level, which ``run_hub`` sets globally."""
    root = logging.getLogger()
    level = root.level
    yield
    root.setLevel(level)


@pytest.fixture(name="identity_calls", autouse=True)
def fixture_identity_calls(
    qapp: Any, monkeypatch: pytest.MonkeyPatch
) -> Iterator[list[None]]:
    """Replace ``register_windows_identity`` by a recorder; yield its calls.

    No ``run_hub`` test writes HKCU or sets the test process's AppUserModelID.
    The shared application's name and window icon are restored at teardown.
    """
    from mcp_coder.hub.ui import app as app_module

    calls: list[None] = []
    monkeypatch.setattr(
        app_module, "register_windows_identity", lambda: calls.append(None)
    )
    name = qapp.applicationName()
    icon = qapp.windowIcon()
    try:
        yield calls
    finally:
        qapp.setApplicationName(name)
        qapp.setWindowIcon(icon)


@pytest.fixture(name="applied_themes", autouse=True)
def fixture_applied_themes(
    monkeypatch: pytest.MonkeyPatch,
) -> list[tuple[Any, str, int]]:
    """Replace ``theme.apply_theme`` by a recorder; return its calls.

    Each call is ``(app, theme, hub windows at call time)``. No ``run_hub``
    test changes the shared application's style or colour scheme.
    """
    from mcp_coder.hub.ui import theme

    calls: list[tuple[Any, str, int]] = []

    def record(app: Any, name: str) -> None:
        calls.append((app, name, len(_hub_windows())))

    monkeypatch.setattr(theme, "apply_theme", record)
    return calls


@pytest.fixture(name="run_engine")
def fixture_run_engine(
    qapp: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Iterator[FakeEngine]:
    """A ``FakeEngine`` that the patched ``build_engine`` returns to ``run_hub``.

    The engine records the ``on_snapshot`` callback it was built with. The
    About lookup returns ``_STUB_ABOUT``, so no package metadata or git HEAD is
    read. Hub windows left by ``run_hub`` are closed and deleted at teardown.
    """
    from PySide6.QtCore import QCoreApplication, QEvent

    from mcp_coder.hub.ui import app as app_module

    engine = FakeEngine(settings_path=tmp_path / "hub.json")

    def fake_build_engine(
        options: HubOptions,
        on_snapshot: Callable[[HubSnapshot], None],
        *,
        single_instance: bool = False,
    ) -> FakeEngine:
        assert isinstance(options, HubOptions)
        assert single_instance
        engine.on_snapshot = on_snapshot
        return engine

    monkeypatch.setattr(app_module, "build_engine", fake_build_engine)
    monkeypatch.setattr(app_module, "current_about", lambda: _STUB_ABOUT)
    # Closing the hub window after exec() returns would call quit() outside the
    # event loop; Qt then keeps the thread's quit flag set and every later
    # QEventLoop.exec() (qtbot.wait / waitUntil) returns at once.
    quit_on_close = qapp.quitOnLastWindowClosed()
    qapp.setQuitOnLastWindowClosed(False)
    try:
        yield engine
        for window in _hub_windows():
            window.close()
            window.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    finally:
        qapp.setQuitOnLastWindowClosed(quit_on_close)


@pytest.mark.usefixtures("qapp")
def test_second_hub_exits_when_lock_is_held(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from mcp_coder.hub.ui.app import run_hub

    lock_path = tmp_path / "hub.lock"
    monkeypatch.setattr(instance, "default_lock_path", lambda: lock_path)
    windows_before = len(_hub_windows())

    with file_lock(lock_path, 0):
        result = run_hub(HubOptions())

    assert result == 1
    assert "hub already running" in capsys.readouterr().err
    assert len(_hub_windows()) == windows_before
    assert not (tmp_path / "logs" / "hub.log").exists()


def test_failed_window_build_stops_the_engine(
    run_engine: FakeEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    from mcp_coder.hub.ui import app as app_module

    def broken_window(*_args: Any) -> Any:
        raise RuntimeError("window build failed")

    monkeypatch.setattr(app_module, "HubMainWindow", broken_window)

    with pytest.raises(RuntimeError, match="window build failed"):
        app_module.run_hub(HubOptions())

    assert run_engine.stopped
    assert not run_engine.started


@pytest.fixture(name="bot_logger_levels")
def fixture_bot_logger_levels() -> Iterator[dict[str, int]]:
    """Set the first quiet bot logger to DEBUG; yield every quiet logger's level.

    All levels are restored at teardown.
    """
    from mcp_coder.hub.ui.app import BOT_QUIET_LOGGERS

    original = {name: logging.getLogger(name).level for name in BOT_QUIET_LOGGERS}
    logging.getLogger(BOT_QUIET_LOGGERS[0]).setLevel(logging.DEBUG)
    try:
        yield {name: logging.getLogger(name).level for name in BOT_QUIET_LOGGERS}
    finally:
        for name, level in original.items():
            logging.getLogger(name).setLevel(level)


def test_bot_loggers_are_quiet_while_running_and_restored(
    run_engine: FakeEngine,
    bot_logger_levels: dict[str, int],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    from mcp_coder.hub.ui.app import run_hub

    at_start: list[dict[str, int]] = []
    start = run_engine.start

    def recording_start() -> None:
        at_start.append(
            {name: logging.getLogger(name).level for name in bot_logger_levels}
        )
        start()

    monkeypatch.setattr(run_engine, "start", recording_start)
    QTimer.singleShot(100, QApplication.quit)

    assert run_hub(HubOptions()) == 0

    assert at_start == [dict.fromkeys(bot_logger_levels, logging.WARNING)]
    assert bot_logger_levels[next(iter(bot_logger_levels))] == logging.DEBUG
    assert {
        name: logging.getLogger(name).level for name in bot_logger_levels
    } == bot_logger_levels


def test_bot_logger_levels_restored_when_window_build_fails(
    run_engine: FakeEngine,
    bot_logger_levels: dict[str, int],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from mcp_coder.hub.ui import app as app_module

    def broken_window(*_args: Any) -> Any:
        raise RuntimeError("window build failed")

    monkeypatch.setattr(app_module, "HubMainWindow", broken_window)

    with pytest.raises(RuntimeError, match="window build failed"):
        app_module.run_hub(HubOptions())

    assert run_engine.stopped
    assert {
        name: logging.getLogger(name).level for name in bot_logger_levels
    } == bot_logger_levels


def test_ctrl_c_quits_and_restores_sigint_handler(run_engine: FakeEngine) -> None:
    from PySide6.QtCore import QTimer

    from mcp_coder.hub.ui.app import run_hub

    previous = signal.getsignal(signal.SIGINT)
    QTimer.singleShot(100, lambda: signal.raise_signal(signal.SIGINT))

    result = run_hub(HubOptions())

    assert result == 0
    assert run_engine.started
    assert run_engine.stopped
    assert signal.getsignal(signal.SIGINT) is previous


def test_quit_while_hidden_saves_state_and_stops_engine(
    run_engine: FakeEngine, tmp_path: Path
) -> None:
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    from mcp_coder.hub.ui.app import run_hub

    hidden: list[bool] = []

    def hide_and_quit() -> None:
        for window in _hub_windows():
            window.hide()
            hidden.append(window.isHidden())
        QApplication.quit()

    QTimer.singleShot(100, hide_and_quit)

    assert run_hub(HubOptions()) == 0

    assert hidden == [True]
    saved = json.loads((tmp_path / "hub.json").read_text(encoding="utf-8"))
    assert saved[SETTINGS_VERSION_KEY] == SETTINGS_VERSION
    assert "window" in saved
    assert "table" in saved
    assert run_engine.stopped


def test_snapshot_from_worker_thread_renders(run_engine: FakeEngine) -> None:
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    from mcp_coder.hub.ui.app import run_hub

    row = make_row()
    snapshot = make_snapshot(rows=[row])
    listed: list[bool] = []
    polls = [0]

    def check() -> None:
        windows = _hub_windows()
        found = bool(windows) and windows[0].model.index_of(row.key).isValid()
        polls[0] += 1
        if found or polls[0] >= _POLL_LIMIT:
            listed.append(found)
            QApplication.quit()
        else:
            QTimer.singleShot(_POLL_MS, check)

    def send() -> None:
        callback = run_engine.on_snapshot
        assert callback is not None
        worker = threading.Thread(target=callback, args=(snapshot,))
        worker.start()
        worker.join()
        QTimer.singleShot(_POLL_MS, check)

    QTimer.singleShot(100, send)

    assert run_hub(HubOptions()) == 0

    assert listed == [True]
    assert run_engine.stopped


def _hub_handlers(engine: FakeEngine) -> dict[str, logging.Handler]:
    handlers: dict[str, logging.Handler] = {
        "hub_file": logging.NullHandler(),
        "log_buffer": RingBufferHandler(),
    }
    engine.log_handlers = handlers
    return handlers


def _run_and_quit() -> int:
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    from mcp_coder.hub.ui.app import run_hub

    QTimer.singleShot(100, QApplication.quit)
    return run_hub(HubOptions())


def test_stall_watch_runs_with_the_hub_and_stops_with_it(
    run_engine: FakeEngine,
) -> None:
    from mcp_coder.hub.ui.app import run_hub
    from mcp_coder.hub.ui.stall import THREAD_NAME

    running: list[bool] = []

    def record() -> None:
        running.append(any(t.name == THREAD_NAME for t in threading.enumerate()))

    _quit_after(100, record)

    assert run_hub(HubOptions()) == 0

    assert running == [True]
    assert not [t for t in threading.enumerate() if t.name == THREAD_NAME]
    assert run_engine.stopped


@pytest.mark.usefixtures("run_engine")
def test_gil_switch_interval_is_lowered_while_running_and_restored() -> None:
    from mcp_coder.hub.ui.app import GIL_SWITCH_SECONDS, run_hub

    before = sys.getswitchinterval()
    seen: list[float] = []

    _quit_after(100, lambda: seen.append(sys.getswitchinterval()))

    assert run_hub(HubOptions()) == 0

    assert seen == [pytest.approx(GIL_SWITCH_SECONDS)]
    assert sys.getswitchinterval() == pytest.approx(before)


def test_saved_log_level_is_applied_after_start(
    run_engine: FakeEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    from mcp_coder.hub.ui import app as app_module

    handlers = _hub_handlers(run_engine)
    run_engine.settings.update("log.level", lambda _: "WARNING")
    started_at_call: list[bool] = []

    def recording_set_log_level(
        hub_handlers: Mapping[str, logging.Handler], level: int
    ) -> None:
        started_at_call.append(run_engine.started)
        set_log_level(hub_handlers, level)

    monkeypatch.setattr(app_module, "set_log_level", recording_set_log_level)

    assert _run_and_quit() == 0

    assert handlers["hub_file"].level == logging.WARNING
    assert handlers["log_buffer"].level == logging.WARNING
    assert started_at_call == [True]


def test_invalid_saved_log_level_means_info_and_one_warning(
    run_engine: FakeEngine, caplog: pytest.LogCaptureFixture
) -> None:
    handlers = _hub_handlers(run_engine)
    run_engine.settings.update("log.level", lambda _: "OUTPUT")

    assert _run_and_quit() == 0

    assert handlers["hub_file"].level == logging.INFO
    assert handlers["log_buffer"].level == logging.INFO
    warnings = [
        record
        for record in caplog.records
        if record.name == "mcp_coder.hub.ui.app" and record.levelno == logging.WARNING
    ]
    assert len(warnings) == 1
    assert "log level" in warnings[0].getMessage()


def test_missing_saved_log_level_means_info_without_warning(
    run_engine: FakeEngine, caplog: pytest.LogCaptureFixture
) -> None:
    handlers = _hub_handlers(run_engine)

    assert _run_and_quit() == 0

    assert handlers["hub_file"].level == logging.INFO
    assert handlers["log_buffer"].level == logging.INFO
    assert not [
        record
        for record in caplog.records
        if record.name == "mcp_coder.hub.ui.app" and record.levelno >= logging.WARNING
    ]


@pytest.mark.usefixtures("run_engine")
def test_app_identity_name_and_window_icon(identity_calls: list[None]) -> None:
    from PySide6.QtWidgets import QApplication

    from mcp_coder.hub.ui.app import run_hub
    from mcp_coder.hub.ui.icon import APP_SIZES

    seen: list[tuple[str, str, list[tuple[int, int]]]] = []

    def record() -> None:
        sizes = QApplication.windowIcon().availableSizes()
        seen.append(
            (
                QApplication.applicationName(),
                QApplication.applicationDisplayName(),
                sorted((s.width(), s.height()) for s in sizes),
            )
        )

    _quit_after(100, record)

    assert run_hub(HubOptions()) == 0

    assert identity_calls == [None]
    app_sizes = [(s, s) for s in APP_SIZES]
    assert seen == [("mcp-coder hub", "mcp-coder hub", app_sizes)]


@pytest.mark.usefixtures("run_engine")
def test_startup_logs_version_and_environment_once(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO, logger="mcp_coder.hub.ui.app")

    assert _run_and_quit() == 0

    about_records = [
        record
        for record in caplog.records
        if record.name == "mcp_coder.hub.ui.app"
        and record.getMessage() in _STUB_ABOUT.log_lines
    ]
    assert [r.getMessage() for r in about_records] == list(_STUB_ABOUT.log_lines)
    assert [r.levelno for r in about_records] == [logging.INFO, logging.INFO]


def test_saved_theme_is_applied_before_the_window_exists(
    run_engine: FakeEngine,
    applied_themes: list[tuple[Any, str, int]],
    qapp: Any,
) -> None:
    run_engine.settings.update("ui.theme", lambda _: "dark")
    windows_before = len(_hub_windows())

    assert _run_and_quit() == 0

    assert applied_themes == [(qapp, "dark", windows_before)]


def test_invalid_saved_theme_means_system_and_one_warning(
    run_engine: FakeEngine,
    applied_themes: list[tuple[Any, str, int]],
    caplog: pytest.LogCaptureFixture,
) -> None:
    run_engine.settings.update("ui.theme", lambda _: "blue")

    assert _run_and_quit() == 0

    assert [name for _app, name, _windows in applied_themes] == ["system"]
    warnings = [
        record
        for record in caplog.records
        if record.name == "mcp_coder.hub.ui.app" and record.levelno == logging.WARNING
    ]
    assert len(warnings) == 1
    assert "'blue'" in warnings[0].getMessage()


def _quit_after(delay_ms: int, action: Callable[[], None]) -> None:
    """Run ``action`` then quit the application, ``delay_ms`` into the run."""
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    def run() -> None:
        try:
            action()
        finally:
            QApplication.quit()

    QTimer.singleShot(delay_ms, run)


def test_minimized_with_tray_keeps_the_window_hidden(
    run_engine: FakeEngine, fake_tray: Any, tmp_path: Path
) -> None:
    from mcp_coder.hub.ui.app import run_hub

    seen: list[tuple[bool, bool]] = []

    def record() -> None:
        windows = _hub_windows()
        assert len(windows) == 1
        seen.append((windows[0].isVisible(), fake_tray.instances[-1].visible))

    _quit_after(100, record)

    assert run_hub(HubOptions(minimized=True)) == 0

    assert seen == [(False, True)]
    assert run_engine.started
    assert run_engine.stopped
    assert "minimized" not in (tmp_path / "hub.json").read_text(encoding="utf-8")


def test_minimized_without_tray_shows_the_window_and_logs_once(
    run_engine: FakeEngine, caplog: pytest.LogCaptureFixture
) -> None:
    from mcp_coder.hub.ui.app import run_hub

    caplog.set_level(logging.INFO, logger="mcp_coder.hub.ui.app")
    visible: list[bool] = []

    _quit_after(100, lambda: visible.extend(w.isVisible() for w in _hub_windows()))

    assert run_hub(HubOptions(minimized=True)) == 0

    assert visible == [True]
    lines = [
        record.getMessage()
        for record in caplog.records
        if record.name == "mcp_coder.hub.ui.app"
        and "No system tray" in record.getMessage()
    ]
    assert len(lines) == 1
    assert run_engine.stopped


def _visible_with_close_to_tray(
    state: list[bool], act: Callable[[Any], None]
) -> Callable[[], None]:
    """Return a timer slot appending window visibility and close-to-tray to ``state``.

    The slot then calls ``act`` with the window's ``HubTray``; it quits the
    application itself when the tray is missing, so a failing test never hangs.
    """
    from PySide6.QtWidgets import QApplication

    from mcp_coder.hub.ui import tray

    def slot() -> None:
        windows = _hub_windows()
        hub_tray = windows[0].findChild(tray.HubTray) if windows else None
        action = None if hub_tray is None else hub_tray.close_to_tray_action
        if hub_tray is None or action is None:
            QApplication.quit()
            return
        state.extend([windows[0].isVisible(), action.isChecked()])
        act(hub_tray)

    return slot


@pytest.mark.usefixtures("fake_tray")
def test_tray_quit_with_window_visible_saves_state_and_stops_engine(
    run_engine: FakeEngine, tmp_path: Path
) -> None:
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    from mcp_coder.hub.ui.app import run_hub

    def trigger_quit(hub_tray: Any) -> None:
        if hub_tray.quit_action is None:
            QApplication.quit()
        else:
            hub_tray.quit_action.trigger()

    state: list[bool] = []
    QTimer.singleShot(100, _visible_with_close_to_tray(state, trigger_quit))

    assert run_hub(HubOptions()) == 0

    assert state == [True, True]
    saved = json.loads((tmp_path / "hub.json").read_text(encoding="utf-8"))
    assert "window" in saved
    assert "table" in saved
    assert run_engine.stopped


@pytest.mark.usefixtures("fake_tray")
def test_file_exit_with_window_visible_saves_state_and_stops_engine(
    run_engine: FakeEngine, tmp_path: Path
) -> None:
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    from mcp_coder.hub.ui.app import run_hub

    exited: list[bool] = []

    def trigger_exit(_hub_tray: Any) -> None:
        file_menu = _hub_windows()[0].menu("File")
        exit_act = next((a for a in file_menu.actions() if a.text() == "Exit"), None)
        if exit_act is None:
            QApplication.quit()
        else:
            exited.append(True)
            exit_act.trigger()

    state: list[bool] = []
    QTimer.singleShot(100, _visible_with_close_to_tray(state, trigger_exit))

    assert run_hub(HubOptions()) == 0

    assert exited == [True]
    assert state == [True, True]
    saved = json.loads((tmp_path / "hub.json").read_text(encoding="utf-8"))
    assert "window" in saved
    assert "table" in saved
    assert run_engine.stopped


@pytest.mark.usefixtures("fake_tray")
def test_ctrl_c_with_window_visible_and_tray_quits(run_engine: FakeEngine) -> None:
    from PySide6.QtCore import QTimer

    from mcp_coder.hub.ui.app import run_hub

    state: list[bool] = []
    QTimer.singleShot(
        100,
        _visible_with_close_to_tray(
            state, lambda _tray: signal.raise_signal(signal.SIGINT)
        ),
    )

    assert run_hub(HubOptions()) == 0

    assert state == [True, True]
    assert run_engine.started
    assert run_engine.stopped
