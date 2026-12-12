"""QtSnapshotBridge: snapshots and callables cross to the UI thread."""

from __future__ import annotations

import threading
from typing import Any

import pytest

from mcp_coder.hub.core.model import HubSnapshot
from tests.hub.builders import make_snapshot

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")


def _run_in_thread(fn: Any) -> None:
    worker = threading.Thread(target=fn)
    worker.start()
    worker.join()


def test_snapshot_from_worker_arrives_on_ui_thread(qtbot: Any, qapp: Any) -> None:
    from PySide6.QtCore import QThread

    from mcp_coder.hub.ui.adapter import QtSnapshotBridge

    bridge = QtSnapshotBridge()
    snapshot = make_snapshot()
    received: list[HubSnapshot] = []
    on_ui_thread: list[bool] = []

    def slot(value: HubSnapshot) -> None:
        received.append(value)
        on_ui_thread.append(QThread.currentThread() == qapp.thread())

    bridge.snapshot_ready.connect(slot)
    with qtbot.waitSignal(bridge.snapshot_ready, timeout=5000):
        _run_in_thread(lambda: bridge.on_snapshot(snapshot))

    assert len(received) == 1
    assert received[0] is snapshot
    assert on_ui_thread == [True]


def test_latest_snapshot_wins(qtbot: Any) -> None:
    from mcp_coder.hub.ui.adapter import QtSnapshotBridge

    bridge = QtSnapshotBridge()
    first, second, third = make_snapshot(), make_snapshot(), make_snapshot()
    received: list[HubSnapshot] = []
    bridge.snapshot_ready.connect(received.append)

    with qtbot.waitSignal(bridge.snapshot_ready, timeout=5000):
        bridge.on_snapshot(first)
        bridge.on_snapshot(second)
        bridge.on_snapshot(third)
    qtbot.wait(50)

    assert len(received) == 1
    assert received[0] is third


def test_snapshot_after_delivery_is_delivered_again(qtbot: Any) -> None:
    from mcp_coder.hub.ui.adapter import QtSnapshotBridge

    bridge = QtSnapshotBridge()
    first, second = make_snapshot(), make_snapshot()
    received: list[HubSnapshot] = []
    bridge.snapshot_ready.connect(received.append)

    with qtbot.waitSignal(bridge.snapshot_ready, timeout=5000):
        bridge.on_snapshot(first)
    with qtbot.waitSignal(bridge.snapshot_ready, timeout=5000):
        bridge.on_snapshot(second)

    assert len(received) == 2
    assert received[0] is first
    assert received[1] is second


def test_invoke_from_worker_runs_on_ui_thread(qtbot: Any, qapp: Any) -> None:
    from PySide6.QtCore import QThread

    from mcp_coder.hub.ui.adapter import QtSnapshotBridge

    bridge = QtSnapshotBridge()
    on_ui_thread: list[bool] = []

    def record() -> None:
        on_ui_thread.append(QThread.currentThread() == qapp.thread())

    _run_in_thread(lambda: bridge.invoke.emit(record))
    qtbot.waitUntil(lambda: bool(on_ui_thread), timeout=5000)

    assert on_ui_thread == [True]
