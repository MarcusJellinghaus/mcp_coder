"""Qt entry point of the hub: builds the engine and runs the window."""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication, QMainWindow, QTreeView

from ..core.app import build_engine
from ..core.options import HubOptions


def run_hub(options: HubOptions) -> int:
    """Build the engine, show the hub window and run the Qt event loop.

    Returns:
        The exit code of the Qt event loop.
    """
    app = QApplication.instance()
    if not isinstance(app, QApplication):
        app = QApplication(sys.argv[:1])
    engine = build_engine(options, lambda _snapshot: None)
    window = QMainWindow()
    window.setWindowTitle("mcp-coder hub")
    window.setCentralWidget(QTreeView(window))
    try:
        engine.start()
        window.show()
        code = app.exec()
    finally:
        engine.stop()
    return code
