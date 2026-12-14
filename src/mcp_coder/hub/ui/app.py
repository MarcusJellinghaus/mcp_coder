"""Qt entry point of the hub: builds the engine and runs the window."""

from __future__ import annotations

import logging
import signal
import sys
from collections.abc import Mapping
from types import FrameType

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from ..core.app import build_engine
from ..core.instance import FileLockTimeout
from ..core.log_buffer import parse_log_level, set_log_level
from ..core.model import Attention
from ..core.options import HubOptions
from . import theme, tray
from .adapter import QtSnapshotBridge
from .app_identity import APP_NAME, register_windows_identity
from .base import HubEngineLike
from .main_window import HubMainWindow
from .stall import StallWatch
from .window_chrome import current_about

__all__ = [
    "ALREADY_RUNNING",
    "BOT_QUIET_LOGGERS",
    "GIL_SWITCH_SECONDS",
    "SIGINT_POLL_MS",
    "run_hub",
]

logger = logging.getLogger(__name__)

SIGINT_POLL_MS = 200
"""How often the Qt loop hands control back to Python so Ctrl+C is handled."""

ALREADY_RUNNING = "hub already running"
"""Printed to stderr when another hub holds the single-instance lock."""

BOT_QUIET_LOGGERS: tuple[str, ...] = (
    "mcp_coder.workflows.coordinator",
    "mcp_coder.jenkins_operations.executor",
    "mcp_coder.workflows.pr_health.checks",
    "mcp_coder.workflow_utils.branch_linkage",
)
"""Coordinator-side loggers of the every-minute bot cycle; WARNING while running."""

GIL_SWITCH_SECONDS = 0.0005
"""GIL switch interval while the hub runs (Python's default is 0.005).

A Qt → Python call on the UI thread waits up to one interval for the GIL
while a hub worker runs Python; measured on a contended 17-row repaint:
771 ms at the default, 466 ms at 0.5 ms (#1849).
"""


def _quiet_bot_loggers() -> dict[str, int]:
    """Set the BOT_QUIET_LOGGERS to WARNING.

    Returns:
        The previous level of each logger, for ``_restore_levels``.
    """
    levels = {name: logging.getLogger(name).level for name in BOT_QUIET_LOGGERS}
    for name in BOT_QUIET_LOGGERS:
        logging.getLogger(name).setLevel(logging.WARNING)
    return levels


def _restore_levels(levels: Mapping[str, int]) -> None:
    """Set each named logger back to its recorded level."""
    for name, level in levels.items():
        logging.getLogger(name).setLevel(level)


def _apply_saved_log_level(engine: HubEngineLike) -> None:
    """Set ``hub.log`` and the log buffer to the saved ``log.level``.

    The saved level wins over ``--log-level``, which keeps the console level.
    An invalid saved value means INFO and one warning; it is logged after
    ``engine.start()`` so it reaches ``hub.log`` and the buffer.
    """
    saved = engine.settings.get("log.level")
    level = parse_log_level(saved)
    if level is None:
        logger.warning("Invalid hub log level %r in hub.json, using INFO", saved)
        level = logging.INFO
    set_log_level(engine.log_handlers, level)


def _warn_invalid_theme(engine: HubEngineLike) -> None:
    """Log one warning when the saved ``ui.theme`` is not a known theme.

    The theme itself is applied before the window is built; the warning is
    logged after ``engine.start()`` so it reaches ``hub.log`` and the buffer.
    """
    saved = engine.settings.get(theme.THEME_KEY)
    if theme.resolve_theme(saved) != saved:
        logger.warning(
            "Invalid hub theme %r in hub.json, using %s", saved, theme.DEFAULT_THEME
        )


def run_hub(options: HubOptions) -> int:
    """Build the engine and the hub window, then run the Qt event loop.

    With ``options.minimized`` and a system tray the window starts hidden in
    the tray; without a tray it is shown and one line is logged. The Windows
    identity is registered before the ``QApplication`` exists, which then gets
    the name ``APP_NAME`` and the tray's idle icon as window icon. The saved
    ``ui.theme`` is applied before the window is built. After the saved log
    level is applied, the version and environment lines are logged at INFO.

    Quitting (window close, tray Quit, Ctrl+C, or ``QApplication.quit`` while
    the window is hidden) saves the window state and stops the engine through
    ``aboutToQuit``. Tray Quit and Ctrl+C go through ``app.quit()``: with
    close-to-tray on, the close hook only hides the window, and with no visible
    window left the quit proceeds. The previous SIGINT handler and the levels
    of the ``BOT_QUIET_LOGGERS`` are restored on return. A ``StallWatch`` logs
    UI-thread stalls while the event loop runs and is stopped on return. The
    GIL switch interval is ``GIL_SWITCH_SECONDS`` while the hub runs and is
    restored on return.

    Returns:
        The exit code of the Qt event loop (0 on a normal quit); 1 without a
        window when another hub holds the single-instance lock.
    """
    register_windows_identity()
    app = QApplication.instance()
    if not isinstance(app, QApplication):
        app = QApplication(sys.argv[:1])
    app.setApplicationName(APP_NAME)
    app.setWindowIcon(tray.paint_icon(Attention.NONE, 0))
    bridge = QtSnapshotBridge()
    try:
        engine = build_engine(options, bridge.on_snapshot, single_instance=True)
    except FileLockTimeout:
        print(ALREADY_RUNNING, file=sys.stderr)
        return 1
    # Before engine.start(), so the first bot cycle is already quiet; restored
    # on every exit because run_hub runs several times in one process (tests).
    levels = _quiet_bot_loggers()
    # Process-wide; restored on every exit for the same reason.
    switch = sys.getswitchinterval()
    sys.setswitchinterval(GIL_SWITCH_SECONDS)
    try:
        try:
            theme.apply_theme(
                app, theme.resolve_theme(engine.settings.get(theme.THEME_KEY))
            )
            window = HubMainWindow(engine, bridge, options)
            engine.start()
            _apply_saved_log_level(engine)
            for line in current_about().log_lines:
                logger.info("%s", line)
            _warn_invalid_theme(engine)
            hidden = options.minimized and tray.tray_available()
            if options.minimized and not hidden:
                logger.info("No system tray: --minimized ignored, showing the window")
            if not hidden:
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
        stall = StallWatch(engine.log_handlers, loop_code=run_hub.__code__)
        try:
            stall.start()
            return app.exec()
        finally:
            if previous is not None:
                signal.signal(signal.SIGINT, previous)
            timer.stop()
            # run_hub runs several times in one process (tests): no watcher
            # thread or heartbeat timer may outlive it.
            stall.stop()
            # The QApplication outlives this call (tests share one instance).
            app.aboutToQuit.disconnect(on_quit)
    finally:
        sys.setswitchinterval(switch)
        _restore_levels(levels)
