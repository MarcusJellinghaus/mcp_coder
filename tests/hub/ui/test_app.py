"""Tests for ``run_hub``: the engine is started, the window runs, the engine stops."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from mcp_coder.hub.core.options import HubOptions

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")


class _StubEngine:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def start(self) -> None:
        self.calls.append("start")

    def stop(self) -> None:
        self.calls.append("stop")


def test_run_hub_starts_and_stops_engine(
    qapp: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from PySide6.QtCore import QCoreApplication, QEvent, QTimer
    from PySide6.QtWidgets import QApplication

    from mcp_coder.hub.ui import app as app_module

    engine = _StubEngine()

    def fake_build_engine(
        options: HubOptions, on_snapshot: Callable[[Any], None]
    ) -> _StubEngine:
        assert options == HubOptions()
        return engine

    monkeypatch.setattr(app_module, "build_engine", fake_build_engine)
    # Closing the hub window after exec() returns would call quit() outside the
    # event loop; Qt then keeps the thread's quit flag set and every later
    # QEventLoop.exec() (qtbot.wait / waitUntil) returns at once.
    quit_on_close = qapp.quitOnLastWindowClosed()
    qapp.setQuitOnLastWindowClosed(False)
    try:
        QTimer.singleShot(0, QApplication.quit)

        result = app_module.run_hub(HubOptions())

        assert result == 0
        assert engine.calls == ["start", "stop"]
        for widget in QApplication.topLevelWidgets():
            widget.close()
            widget.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    finally:
        qapp.setQuitOnLastWindowClosed(quit_on_close)
