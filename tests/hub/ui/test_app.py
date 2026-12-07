"""Tests for ``run_hub``: engine, bridge and window wiring, Ctrl+C, quit."""

from __future__ import annotations

import json
import logging
import signal
import threading
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.hub.core import instance
from mcp_coder.hub.core.model import HubSnapshot
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.mcp_workspace import file_lock
from tests.hub.conftest import FakeEngine, make_row, make_snapshot

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")

_POLL_MS = 20
_POLL_LIMIT = 250


def _hub_windows() -> list[Any]:
    from PySide6.QtWidgets import QApplication

    from mcp_coder.hub.ui.main_window import HubMainWindow

    return [w for w in QApplication.topLevelWidgets() if isinstance(w, HubMainWindow)]


@pytest.fixture(name="run_engine")
def fixture_run_engine(
    qapp: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Iterator[FakeEngine]:
    """A ``FakeEngine`` that the patched ``build_engine`` returns to ``run_hub``.

    The engine records the ``on_snapshot`` callback it was built with. Hub
    windows left by ``run_hub`` are closed and deleted at teardown.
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
        assert options == HubOptions()
        assert single_instance
        engine.on_snapshot = on_snapshot
        return engine

    monkeypatch.setattr(app_module, "build_engine", fake_build_engine)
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
