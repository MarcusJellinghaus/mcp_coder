"""UI extension: the hub's system tray icon, its menu and close-to-tray.

The icon shows the worst attention level over the rows the window lists as its
colour and the number of red and dark red rows (issues plus PRs) as its text;
the tooltip carries the sentence split into issues and PRs, then the reasons.
While "Close to tray" is on, closing the window hides it and the hub keeps
running; the action is in the tray menu and the window's File menu. Without a
system tray nothing of this is created and the window closes as usual.

Rows rising to red or dark red raise one tray message per publish once the
start-up gate is open; clicking it shows the window and selects the first
such row. Every notification is also logged, the only output without a tray.

``TRAY_CLASS`` and ``tray_available`` are module attributes looked up at call
time, so tests replace them with a fake tray.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from datetime import datetime
from typing import TYPE_CHECKING, Any

from PySide6.QtCore import QObject, Qt
from PySide6.QtGui import QAction, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from ..core.model import Attention, HubSnapshot, IssueKey
from ..core.notify import (
    attention_counts,
    diff,
    format_notification,
    gate_open,
    top_reasons,
    worst_level,
)
from .base import HubEngineLike
from .tree_model import ATTENTION_COLOURS, GREY

if TYPE_CHECKING:
    from .adapter import QtSnapshotBridge
    from .main_window import HubMainWindow

__all__ = [
    "NOTIFY_TITLE",
    "TEXT_MAX",
    "TITLE_MAX",
    "TOOLTIP_MAX",
    "TRAY_CLASS",
    "HubTray",
    "install",
    "attention_text",
    "paint_icon",
    "tooltip_text",
    "tray_available",
]

logger = logging.getLogger(__name__)

TRAY_CLASS: Any = QSystemTrayIcon
"""Tray icon class; tests replace it with a fake."""

TOOLTIP_MAX = 127
"""Windows truncates longer tray tooltips."""

TITLE_MAX = 64
"""Longest Windows balloon title."""

TEXT_MAX = 256
"""Longest Windows balloon text."""

NOTIFY_TITLE = "mcp-coder hub"
"""Title of every tray message: the start-up summary and the rows that turned red."""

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


def attention_text(issues: int, prs: int) -> str:
    """Return e.g. ``"3 issues, 10 PRs need attention"``; zero parts are left out."""
    parts = []
    if issues:
        parts.append(f"{issues} issue{'s' if issues != 1 else ''}")
    if prs:
        parts.append(f"{prs} PR{'s' if prs != 1 else ''}")
    if not parts:
        return "nothing needs attention"
    verb = "needs" if issues + prs == 1 else "need"
    return f"{', '.join(parts)} {verb} attention"


def tooltip_text(issues: int, prs: int, reasons: Sequence[str] = ()) -> str:
    """Return the tray tooltip: the attention text, then the reasons that fit.

    One reason per line, in order, stopping at the first that would pass
    ``TOOLTIP_MAX``; the whole text never exceeds it.
    """
    text = "mcp-coder hub: " + attention_text(issues, prs)
    for reason in reasons:
        if len(text) + 1 + len(reason) > TOOLTIP_MAX:
            break
        text += "\n" + reason
    return text[:TOOLTIP_MAX]


def _clip(text: str, limit: int) -> str:
    """Return ``text`` cut to ``limit`` characters, ending in ``…`` when cut."""
    return text if len(text) <= limit else text[: limit - 1] + "…"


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
        # The window's model still holds the old snapshot when this runs first,
        # so the extension keeps the previous delivered snapshot itself.
        self._prev: HubSnapshot | None = None
        self._level = Attention.NONE
        """Worst level of ``self._prev``."""
        self._counts: tuple[int, int] = (0, 0)
        """``(issues, prs)`` needing attention in ``self._prev``."""
        self._reasons: tuple[str, ...] = ()
        """Attention reasons of the rows needing attention in ``self._prev``."""
        self._icon_state: tuple[Attention, str] | None = None
        """``(level, tooltip)`` last painted from a snapshot."""
        self._first_taken_at: datetime | None = None
        self._gate_open = False
        self._target: IssueKey | None = None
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
        # One action in both menus, so their checked states never diverge.
        # Inserted before Exit, so Exit stays the last File entry.
        file_menu = window.menu("File")
        file_menu.insertAction(window.exit_action, close_action)
        file_menu.insertSeparator(window.exit_action)
        menu.addSeparator()
        quit_action = menu.addAction("Quit")
        quit_action.triggered.connect(app.quit)
        self.close_to_tray_action = close_action
        self.quit_action = quit_action

        icon = TRAY_CLASS(window)
        icon.setIcon(paint_icon(Attention.NONE, 0))
        icon.setToolTip(tooltip_text(0, 0))
        icon.setContextMenu(menu)
        icon.activated.connect(self._on_activated)  # pylint: disable=no-member
        icon.messageClicked.connect(  # pylint: disable=no-member
            self._on_message_clicked
        )
        icon.show()
        self.icon = icon

        window.close_hooks.append(self._keep_open)
        app.setQuitOnLastWindowClosed(not close_to_tray)
        # No ghost icon left in the Windows tray after the hub exits.
        app.aboutToQuit.connect(icon.hide)

    def on_snapshot(self, snapshot: HubSnapshot) -> None:
        """Paint the icon from ``snapshot`` and notify the rows that turned red.

        Until the start-up gate opens nothing is notified; the snapshot that
        opens it notifies one summary of the rows needing attention, titled
        ``NOTIFY_TITLE`` with the summary and reasons in the body. After that,
        each snapshot notifies the rows that rose since the previous delivered
        one, coalesced into one message.

        A snapshot sharing ``rows`` with the previous one (a footer-only
        publish) reuses the previous level, counts and reasons and notifies no
        rows; the icon is repainted only when ``(level, tooltip)`` changes.
        """
        same_rows = self._prev is not None and snapshot.rows is self._prev.rows
        if not same_rows:
            self._level = worst_level(snapshot)
            self._counts = attention_counts(snapshot)
            self._reasons = top_reasons(snapshot)
        level, counts, reasons = self._level, self._counts, self._reasons
        tooltip = tooltip_text(*counts, reasons)
        if self.icon is not None and (level, tooltip) != self._icon_state:
            self.icon.setIcon(paint_icon(level, sum(counts)))
            self.icon.setToolTip(tooltip)
            self._icon_state = (level, tooltip)
        if self._first_taken_at is None:
            self._first_taken_at = snapshot.taken_at
        if not self._gate_open:
            if gate_open(snapshot, self._first_taken_at):
                self._gate_open = True
                if sum(counts):
                    summary = attention_text(*counts)
                    self._notify(NOTIFY_TITLE, [summary, *reasons], None)
        elif self._prev is not None and not same_rows:
            notes = diff(self._prev, snapshot)
            if notes:
                self._notify(
                    NOTIFY_TITLE,
                    [format_notification(note) for note in notes],
                    notes[0].issue,
                )
        self._prev = snapshot

    def _notify(self, title: str, lines: list[str], target: IssueKey | None) -> None:
        """Log each line; with a tray show one message and remember ``target``."""
        for line in lines:
            logger.info("%s", line)
        if self.icon is None:
            return
        self.icon.showMessage(
            _clip(title, TITLE_MAX), _clip("\n".join(lines), TEXT_MAX)
        )
        self._target = target

    def _on_message_clicked(self) -> None:
        """Show the window and select the notified row when it is listed."""
        self._window.show_and_raise()
        if self._target is not None:
            self._window.select_issue(self._target)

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
