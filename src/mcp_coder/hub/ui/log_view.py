"""The log dock: recent hub log lines, view filters, copy and the log level.

Lines come from the engine's ``"log_buffer"`` handler. The buffer only says
"new lines pending" (from ``emit``, on any thread); ``_DrainGate`` turns a
burst of those into one ``bridge.invoke`` and ``LogDock.drain`` pulls the new
lines on the UI thread. Never imports ``extensions``: ``extensions`` imports
this module.
"""

from __future__ import annotations

import logging
import threading
import time
from collections import deque
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

from PySide6.QtCore import (
    QAbstractListModel,
    QCoreApplication,
    QModelIndex,
    QPersistentModelIndex,
    Qt,
)
from PySide6.QtGui import QAction, QColor, QGuiApplication, QKeySequence
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QLineEdit,
    QListView,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from ..core.log_buffer import (
    HUB_FILE_ID,
    LOG_BUFFER_ID,
    LOG_LEVELS,
    LogLine,
    RingBufferHandler,
    parse_log_level,
    set_log_level,
)
from ..core.log_handlers import LAUNCH_LOGGERS
from .adapter import QtSnapshotBridge
from .base import HubEngineLike
from .desktop import open_path
from .theme import is_dark

if TYPE_CHECKING:
    from .main_window import HubMainWindow

__all__ = [
    "LogDock",
    "LogListModel",
    "format_line",
    "make_log_dock",
]

logger = logging.getLogger(__name__)

_MAX_LINES = 2000
_DEFAULT_LEVEL = "INFO"
_DEFAULT_MIN_LEVEL = "DEBUG"
_WARNING_COLOURS = (QColor(Qt.GlobalColor.darkYellow), QColor("#e0c050"))
"""Text colour of WARNING lines: (light, dark)."""
_ERROR_COLOURS = (QColor(Qt.GlobalColor.red), QColor("#ff6b6b"))
"""Text colour of ERROR lines: (light, dark)."""

_Index = QModelIndex | QPersistentModelIndex
_ROOT = QModelIndex()


def format_line(line: LogLine) -> str:
    """Return ``'HH:MM:SS LEVEL logger: message'``, used for display and Copy."""
    stamp = time.strftime("%H:%M:%S", time.localtime(line.time))
    level = logging.getLevelName(line.level)
    return f"{stamp} {level} {line.logger}: {line.message}"


class LogListModel(QAbstractListModel):
    """The filtered log lines, in ``seq`` order."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._rows: list[LogLine] = []

    def rowCount(self, parent: _Index = _ROOT) -> int:
        """Return the number of lines; a list has no children."""
        return 0 if parent.isValid() else len(self._rows)

    def data(self, index: _Index, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        """Return the line's first text line, its level colour or its full text.

        The display text is one line: the view's uniform item sizes take the
        last row's height for every row, so a multi-line row would stretch them
        all. The tooltip carries the full message and exception text.
        """
        if not index.isValid() or not 0 <= index.row() < len(self._rows):
            return None
        line = self._rows[index.row()]
        if role == Qt.ItemDataRole.DisplayRole:
            first, *rest = format_line(line).splitlines()
            return f"{first} (+{len(rest)} lines)" if rest else first
        if role == Qt.ItemDataRole.ForegroundRole:
            if line.level >= logging.ERROR:
                pair = _ERROR_COLOURS
            elif line.level >= logging.WARNING:
                pair = _WARNING_COLOURS
            else:
                return None
            # Read per call, not cached: the view repaints on a palette change.
            return pair[1] if is_dark(QGuiApplication.palette()) else pair[0]
        if role == Qt.ItemDataRole.ToolTipRole:
            if len(line.message.splitlines()) <= 1 and not line.exc_text:
                return None
            text = line.message
            if line.exc_text:
                text += "\n" + line.exc_text
            return text
        return None

    def line(self, row: int) -> LogLine:
        """Return the line shown in ``row``."""
        return self._rows[row]

    def reset_lines(self, lines: list[LogLine]) -> None:
        """Replace every row with ``lines``."""
        self.beginResetModel()
        self._rows = list(lines)
        self.endResetModel()

    def append_lines(self, lines: list[LogLine]) -> None:
        """Append ``lines`` after the last row."""
        if not lines:
            return
        first = len(self._rows)
        self.beginInsertRows(QModelIndex(), first, first + len(lines) - 1)
        self._rows.extend(lines)
        self.endInsertRows()

    def drop_before(self, seq: int) -> None:
        """Remove the leading rows whose ``seq`` is below ``seq``."""
        count = 0
        while count < len(self._rows) and self._rows[count].seq < seq:
            count += 1
        if not count:
            return
        self.beginRemoveRows(QModelIndex(), 0, count - 1)
        del self._rows[:count]
        self.endRemoveRows()


class _DrainGate:
    """The buffer's subscriber: one ``wake`` per burst until closed.

    Qt-free. ``pending`` and ``closed`` share one lock. ``on_new_lines`` runs
    inside ``emit`` with the handler lock held and then takes the gate lock,
    so ``close`` never calls ``unsubscribe`` (handler lock) under the gate lock.
    """

    def __init__(self, buffer: RingBufferHandler, wake: Callable[[], None]) -> None:
        self._buffer = buffer
        self._wake = wake
        self._lock = threading.Lock()
        self._pending = False
        self._closed = False

    def on_new_lines(self) -> None:
        """Wake the UI thread unless a drain is already pending; any thread."""
        with self._lock:
            wake = not self._pending and not self._closed
            self._pending = self._pending or wake
        if wake:
            self._wake()

    def take(self) -> bool:
        """Clear the pending flag (UI thread).

        Returns:
            ``False`` once the gate is closed.
        """
        with self._lock:
            self._pending = False
            return not self._closed

    def close(self, *_args: object) -> None:
        """Stop waking and unsubscribe; idempotent (``destroyed`` passes the object)."""
        with self._lock:
            self._closed = True
        self._buffer.unsubscribe(self.on_new_lines)


class LogDock(QWidget):  # pylint: disable=too-many-instance-attributes
    """Toolbar plus list of the recent log lines.

    Without the ``"log_buffer"`` handler the list stays empty; the level combo
    needs both it and ``"hub_file"``, the open actions need ``"hub_file"``.
    """

    def __init__(
        self,
        engine: HubEngineLike,
        bridge: QtSnapshotBridge,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._engine = engine
        handlers = engine.log_handlers
        buffer = handlers.get(LOG_BUFFER_ID)
        file = handlers.get(HUB_FILE_ID)
        self._buffer = buffer if isinstance(buffer, RingBufferHandler) else None
        self._file = file if isinstance(file, logging.FileHandler) else None
        self._lines: deque[LogLine] = deque(maxlen=_MAX_LINES)
        self._last_seq = 0

        self.model = LogListModel(self)
        self.view = QListView(self)
        self.view.setModel(self.model)
        self.view.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.view.setUniformItemSizes(True)

        toolbar = QToolBar(self)
        self.level_combo = QComboBox(toolbar)
        self.level_combo.setToolTip("Log level of hub.log and this view")
        self.min_level_combo = QComboBox(toolbar)
        self.min_level_combo.setToolTip("Lowest level shown")
        self.text_filter = QLineEdit(toolbar)
        self.text_filter.setPlaceholderText("Filter")
        self.text_filter.setClearButtonEnabled(True)
        self.launches_only = QCheckBox("Launches only", toolbar)
        self.copy_action = QAction("Copy", self)
        self.open_file_action = QAction("Open log file", self)
        self.open_folder_action = QAction("Open log folder", self)
        self._build_toolbar(toolbar)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(toolbar)
        layout.addWidget(self.view)

        self._gate: _DrainGate | None = None
        if self._buffer is not None:
            self._gate = _DrainGate(
                self._buffer, lambda: bridge.invoke.emit(self.drain)
            )
            self._buffer.subscribe(self._gate.on_new_lines)
            self.drain()
            # pylint: disable-next=no-member  # inherited Qt signal
            self.destroyed.connect(self._gate.close)
            app = QCoreApplication.instance()
            if app is not None:
                app.aboutToQuit.connect(self._on_quit)

    def _build_toolbar(self, toolbar: QToolBar) -> None:
        """Fill the combos, connect the controls and add them to ``toolbar``."""
        level = self._engine.settings.get("log.level")
        self.level_combo.addItems(list(LOG_LEVELS))
        self.level_combo.setCurrentText(
            level if parse_log_level(level) is not None else _DEFAULT_LEVEL
        )
        self.level_combo.setEnabled(self._buffer is not None and self._file is not None)
        # pylint: disable=no-member  # inherited Qt signals
        # Connected after the start value is set: building never saves a level.
        self.level_combo.currentTextChanged.connect(self._on_level_changed)

        self.min_level_combo.addItems(list(LOG_LEVELS))
        self.min_level_combo.setCurrentText(_DEFAULT_MIN_LEVEL)
        self.min_level_combo.currentTextChanged.connect(self._refilter)
        self.text_filter.textChanged.connect(self._refilter)
        self.launches_only.toggled.connect(self._refilter)

        self.copy_action.setShortcut(QKeySequence.StandardKey.Copy)
        self.copy_action.setShortcutContext(
            Qt.ShortcutContext.WidgetWithChildrenShortcut
        )
        self.copy_action.triggered.connect(lambda _checked=False: self.copy_selection())
        self.open_file_action.triggered.connect(
            lambda _checked=False: self.open_log_file()
        )
        self.open_folder_action.triggered.connect(
            lambda _checked=False: self.open_log_folder()
        )
        # pylint: enable=no-member
        self.addAction(self.copy_action)
        for action in (self.open_file_action, self.open_folder_action):
            action.setEnabled(self._file is not None)

        toolbar.addWidget(self.level_combo)
        toolbar.addWidget(self.min_level_combo)
        toolbar.addWidget(self.text_filter)
        toolbar.addWidget(self.launches_only)
        toolbar.addAction(self.copy_action)
        toolbar.addAction(self.open_file_action)
        toolbar.addAction(self.open_folder_action)

    # ---------------------------------------------------------------- filter

    def _matches(self, line: LogLine) -> bool:
        """Return whether ``line`` passes the minimum level and view filters."""
        min_level = parse_log_level(self.min_level_combo.currentText())
        if min_level is not None and line.level < min_level:
            return False
        if self.launches_only.isChecked() and line.logger not in LAUNCH_LOGGERS:
            return False
        text = self.text_filter.text().casefold()
        return text in format_line(line).casefold()

    def _refilter(self, *_args: object) -> None:
        """Rebuild the rows from the dock's lines; the controls pass their value."""
        self.model.reset_lines([line for line in self._lines if self._matches(line)])

    # ----------------------------------------------------------------- level

    def _on_level_changed(self, name: str) -> None:
        """Apply the chosen level to the hub's handlers and save it."""
        level = parse_log_level(name)
        if level is None:
            return
        set_log_level(self._engine.log_handlers, level)
        self._engine.settings.update("log.level", lambda _old: name, notify=False)

    # ----------------------------------------------------------------- drain

    def drain(self) -> None:
        """Append the buffer's new lines (UI thread); keep the view at the bottom."""
        if self._gate is None or self._buffer is None or not self._gate.take():
            return
        new = self._buffer.snapshot_since(self._last_seq)
        if not new:
            return
        self._last_seq = new[-1].seq
        self._lines.extend(new)
        scroll_bar = self.view.verticalScrollBar()
        at_bottom = scroll_bar.value() == scroll_bar.maximum()
        self.model.drop_before(self._lines[0].seq)
        self.model.append_lines([line for line in new if self._matches(line)])
        if at_bottom:
            self.view.scrollToBottom()

    def _on_quit(self) -> None:
        """Unsubscribe when the application quits."""
        if self._gate is not None:
            self._gate.close()

    # --------------------------------------------------------------- actions

    def copy_selection(self) -> None:
        """Put the selected lines, in row order, on the clipboard."""
        rows = sorted(
            {index.row() for index in self.view.selectionModel().selectedIndexes()}
        )
        text = "\n".join(format_line(self.model.line(row)) for row in rows)
        QApplication.clipboard().setText(text)

    def open_log_file(self) -> None:
        """Open ``hub.log``, or its folder while the file does not exist yet."""
        if self._file is None:
            return
        path = Path(self._file.baseFilename)
        self._open(path if path.exists() else path.parent)

    def open_log_folder(self) -> None:
        """Open the folder of ``hub.log``."""
        if self._file is None:
            return
        self._open(Path(self._file.baseFilename).parent)

    @staticmethod
    def _open(target: Path) -> None:
        if not open_path(target):
            logger.warning("Could not open %s", target)


def make_log_dock(window: HubMainWindow, bridge: QtSnapshotBridge) -> QWidget:
    """``DockSpec`` factory of the log dock.

    Returns:
        A ``LogDock`` over the window's engine, parented to the window.
    """
    return LogDock(window.engine, bridge, window)
