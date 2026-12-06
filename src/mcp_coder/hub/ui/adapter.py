"""Bridge from the engine's worker threads to the Qt UI thread."""

from __future__ import annotations

import threading
from collections.abc import Callable
from typing import cast

from PySide6.QtCore import QObject, Qt, Signal, Slot

from ..core.model import HubSnapshot

__all__ = ["QtSnapshotBridge"]


class QtSnapshotBridge(QObject):
    """Hands engine snapshots and callables to the UI thread.

    Create it on the UI thread. ``on_snapshot`` may be called from any thread;
    only the newest pending snapshot is emitted through ``snapshot_ready``
    (latest-wins, no backlog). ``invoke.emit(fn)`` runs ``fn`` on the UI
    thread.
    """

    snapshot_ready = Signal(object)
    invoke = Signal(object)
    _wake = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._lock = threading.Lock()
        self._pending: HubSnapshot | None = None
        self._wake.connect(self._deliver, Qt.ConnectionType.QueuedConnection)
        self.invoke.connect(self._run, Qt.ConnectionType.QueuedConnection)

    def on_snapshot(self, snapshot: HubSnapshot) -> None:
        """Store ``snapshot`` as the newest one; wake the UI thread once."""
        with self._lock:
            wake = self._pending is None
            self._pending = snapshot
        if wake:
            self._wake.emit()

    @Slot()
    def _deliver(self) -> None:
        with self._lock:
            snapshot, self._pending = self._pending, None
        if snapshot is not None:
            self.snapshot_ready.emit(snapshot)

    @Slot(object)
    def _run(self, fn: object) -> None:
        cast(Callable[[], None], fn)()
