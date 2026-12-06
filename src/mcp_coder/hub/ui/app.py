"""Qt entry point of the hub: builds the engine and runs the window."""

from __future__ import annotations

import signal
import sys
from types import FrameType

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from ..core.app import build_engine
from ..core.instance import FileLockTimeout
from ..core.options import HubOptions
from .adapter import QtSnapshotBridge
from .main_window import HubMainWindow

__all__ = ["ALREADY_RUNNING", "SIGINT_POLL_MS", "run_hub"]

SIGINT_POLL_MS = 200
"""How often the Qt loop hands control back to Python so Ctrl+C is handled."""

ALREADY_RUNNING = "hub already running"
"""Printed to stderr when another hub holds the single-instance lock."""


def run_hub(options: HubOptions) -> int:
    """Build the engine and the hub window, then run the Qt event loop.

    Quitting (window close, Ctrl+C, or ``QApplication.quit`` while the window
    is hidden) saves the window state and stops the engine through
    ``aboutToQuit``. The previous SIGINT handler is restored on return.

    Returns:
        The exit code of the Qt event loop (0 on a normal quit); 1 without a
        window when another hub holds the single-instance lock.
    """
    app = QApplication.instance()
    if not isinstance(app, QApplication):
        app = QApplication(sys.argv[:1])
    bridge = QtSnapshotBridge()
    try:
        engine = build_engine(options, bridge.on_snapshot, single_instance=True)
    except FileLockTimeout:
        print(ALREADY_RUNNING, file=sys.stderr)
        return 1
    try:
        window = HubMainWindow(engine, bridge, options)
        engine.start()
        window.show()
    except BaseException:
        # Releases what the engine holds, the single-instance lock included.
        engine.stop()
        raise

    def on_quit() -> None:
        window.save_state()
        engine.stop()

    def quit_on_sigint(_signum: int, _frame: FrameType | None) -> None:
        app.quit()

    # Python signal handlers only run when the interpreter has control; the
    # timer's empty slot hands it back from the Qt loop every SIGINT_POLL_MS.
    timer = QTimer()
    timer.timeout.connect(lambda: None)  # pylint: disable=no-member

    app.aboutToQuit.connect(on_quit)
    previous = signal.signal(signal.SIGINT, quit_on_sigint)
    timer.start(SIGINT_POLL_MS)
    try:
        return app.exec()
    finally:
        if previous is not None:
            signal.signal(signal.SIGINT, previous)
        timer.stop()
        # The QApplication outlives this call (tests share one instance).
        app.aboutToQuit.disconnect(on_quit)
