"""UI extension: the hub's system tray icon, its menu and close-to-tray.

The icon shows the worst attention level over the compared rows as its colour
and the number of red and dark red rows as its text; the tooltip carries the
full sentence. While "Close to tray" is on, closing the window hides it and
the hub keeps running. Without a system tray nothing of this is created and
the window closes as usual.

``TRAY_CLASS`` and ``tray_available`` are module attributes looked up at call
time, so tests replace them with a fake tray.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from PySide6.QtCore import QObject, Qt
from PySide6.QtGui import QAction, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from ..core.model import Attention, HubSnapshot
from ..core.notify import attention_count, worst_level
from .base import HubEngineLike
from .tree_model import ATTENTION_COLOURS, GREY

if TYPE_CHECKING:
    from .adapter import QtSnapshotBridge
    from .main_window import HubMainWindow

__all__ = [
    "TOOLTIP_MAX",
    "TRAY_CLASS",
    "HubTray",
    "install",
    "paint_icon",
    "tooltip_text",
    "tray_available",
]

logger = logging.getLogger(__name__)

TRAY_CLASS: Any = QSystemTrayIcon
"""Tray icon class; tests replace it with a fake."""

TOOLTIP_MAX = 127
"""Windows truncates longer tray tooltips."""

CLOSE_TO_TRAY_KEY = "tray.close_to_tray"

_ICON_SIZE = 32
_MAX_SHOWN_COUNT = 99
_SHOW_REASONS = (
    QSystemTrayIcon.ActivationReason.Trigger,
    QSystemTrayIcon.ActivationReason.DoubleClick,
)


def tray_available() -> bool:
    """Return whether a system tray exists (module function: tests patch it)."""
    return QSystemTrayIcon.isSystemTrayAvailable()


def paint_icon(level: Attention, count: int) -> QIcon:
    """Return a round icon coloured by ``level`` showing ``count`` when above 0.

    Counts above 99 show as ``99+``; levels without a colour paint grey.
    """
    pixmap = QPixmap(_ICON_SIZE, _ICON_SIZE)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    try:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(ATTENTION_COLOURS.get(level, GREY))
        painter.drawEllipse(1, 1, _ICON_SIZE - 2, _ICON_SIZE - 2)
        if count > 0:
            text = f"{_MAX_SHOWN_COUNT}+" if count > _MAX_SHOWN_COUNT else str(count)
            font = painter.font()
            font.setBold(True)
            font.setPixelSize(16 if len(text) < 3 else 12)
            painter.setFont(font)
            painter.setPen(Qt.GlobalColor.black)
            painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, text)
    finally:
        painter.end()
    return QIcon(pixmap)


def tooltip_text(count: int) -> str:
    """Return the tray tooltip for ``count`` rows needing attention."""
    if count == 0:
        text = "mcp-coder hub: no issue needs attention"
    elif count == 1:
        text = "mcp-coder hub: 1 issue needs attention"
    else:
        text = f"mcp-coder hub: {count} issues need attention"
    return text[:TOOLTIP_MAX]


class HubTray(QObject):
    """Tray icon, menu and close-to-tray of one hub window; child of the window."""

    def __init__(
        self, window: HubMainWindow, app: QApplication, engine: HubEngineLike
    ) -> None:
        super().__init__(window)
        self._window = window
        self._app = app
        self._engine = engine
        self.icon: Any | None = None
        """The ``TRAY_CLASS`` instance; ``None`` without a system tray."""
        self.close_to_tray_action: QAction | None = None
        self.quit_action: QAction | None = None
        if not tray_available():
            logger.debug("No system tray: hub tray icon disabled")
            return
        self._build()

    def _build(self) -> None:
        """Create the icon and its menu; install the close hook."""
        window = self._window
        app = self._app
        close_to_tray = bool(self._engine.settings.get(CLOSE_TO_TRAY_KEY))

        menu = QMenu(window)
        show_action = menu.addAction("Show")
        show_action.triggered.connect(self._show_window)
        close_action = menu.addAction("Close to tray")
        close_action.setCheckable(True)
        close_action.setChecked(close_to_tray)
        close_action.toggled.connect(self._set_close_to_tray)
        menu.addSeparator()
        quit_action = menu.addAction("Quit")
        quit_action.triggered.connect(app.quit)
        self.close_to_tray_action = close_action
        self.quit_action = quit_action

        icon = TRAY_CLASS(window)
        icon.setIcon(paint_icon(Attention.NONE, 0))
        icon.setToolTip(tooltip_text(0))
        icon.setContextMenu(menu)
        icon.activated.connect(self._on_activated)  # pylint: disable=no-member
        icon.show()
        self.icon = icon

        window.close_hooks.append(self._keep_open)
        app.setQuitOnLastWindowClosed(not close_to_tray)
        # No ghost icon left in the Windows tray after the hub exits.
        app.aboutToQuit.connect(icon.hide)

    def on_snapshot(self, snapshot: HubSnapshot) -> None:
        """Paint the icon and tooltip from the delivered ``snapshot``."""
        if self.icon is None:
            return
        count = attention_count(snapshot)
        self.icon.setIcon(paint_icon(worst_level(snapshot), count))
        self.icon.setToolTip(tooltip_text(count))

    def _keep_open(self) -> bool:
        """Close hook of the window.

        Returns:
            ``True`` (hide instead of closing) while close-to-tray is on.
        """
        action = self.close_to_tray_action
        return action is not None and action.isChecked()

    def _set_close_to_tray(self, checked: bool) -> None:
        """Save the close-to-tray choice and apply it to the application."""
        self._engine.settings.update(
            "tray",
            lambda old: {**dict(old or {}), "close_to_tray": checked},
            notify=False,
        )
        self._app.setQuitOnLastWindowClosed(not checked)

    def _show_window(self, *_args: Any) -> None:
        """Slot of "Show"; ``triggered`` passes ``checked``."""
        self._window.show_and_raise()

    def _on_activated(self, reason: object) -> None:
        """Show the window on a tray click or double click."""
        if reason in _SHOW_REASONS:
            self._window.show_and_raise()


def install(
    window: HubMainWindow,
    bridge: QtSnapshotBridge,
    app: QApplication,
    engine: HubEngineLike,
) -> None:
    """Create the ``HubTray`` and connect it to ``bridge.snapshot_ready``."""
    hub_tray = HubTray(window, app, engine)
    bridge.snapshot_ready.connect(hub_tray.on_snapshot)
