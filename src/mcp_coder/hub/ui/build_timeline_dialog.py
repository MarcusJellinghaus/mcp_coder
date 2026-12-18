"""The build timeline dialog: workflow phases of one Jenkins build.

One non-modal dialog per build, kept in ``BUILD_DIALOGS``: opening an open
build again reloads it and raises the same dialog. The dialog opens at once
with "loading…"; the engine loads off the UI thread and the finished future
comes back through the queued ``loaded`` signal. The table is a flat list,
nesting shows as indentation of the What cell. Never imports ``extensions``.
"""

from __future__ import annotations

from concurrent.futures import Future
from contextlib import suppress
from functools import partial

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QDialogButtonBox,
    QLabel,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from mcp_coder.services.issue_timeline.build_phases import (
    COLUMNS,
    BuildPhases,
    build_phases_text,
    header_lines,
    row_cells,
)

from .base import HubEngineLike
from .keep_alive import keep_until_finished
from .zoom import follow_zoom, set_zoomed_font

__all__ = [
    "BUILD_DIALOGS",
    "BuildKey",
    "BuildTimelineDialog",
    "open_build_timeline_dialog",
]

BuildKey = tuple[str, int]
"""``(job_path, number)`` of a Jenkins build."""

BUILD_DIALOGS: dict[BuildKey, BuildTimelineDialog] = {}
"""Open build timeline dialogs by build; tests clear it."""

LOADING = "loading…"


class BuildTimelineDialog(QDialog):
    """Non-modal, read-only phase timeline of one build; deletes itself when closed."""

    loaded = Signal(object)
    """Emitted with the finished ``Future`` from any thread; queued, so
    ``_on_loaded`` runs on the UI thread."""

    def __init__(
        self, build: BuildKey, engine: HubEngineLike, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self._build = build
        self._engine = engine
        self._pending: Future[BuildPhases] | None = None
        self.setWindowTitle(f"Build timeline — {build[0]} #{build[1]}")
        self.setModal(False)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.text = ""
        self.notes = QLabel(self)
        self.notes.setTextFormat(Qt.TextFormat.PlainText)
        self.notes.setStyleSheet("color: grey")
        self.notes.setWordWrap(True)
        self.tree = QTreeWidget(self)
        self.tree.setColumnCount(len(COLUMNS))
        self.tree.setHeaderLabels(list(COLUMNS))
        self.tree.setRootIsDecorated(False)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close, self)
        copy = buttons.addButton("Copy as text", QDialogButtonBox.ButtonRole.ActionRole)
        copy.clicked.connect(self._copy)  # pylint: disable=no-member
        buttons.rejected.connect(self.reject)  # pylint: disable=no-member
        layout = QVBoxLayout(self)
        layout.addWidget(self.notes)
        layout.addWidget(self.tree)
        layout.addWidget(buttons)
        self.resize(900, 600)
        # Queued: the future may finish on an engine thread, and the slot
        # touches widgets.
        self.loaded.connect(self._on_loaded, Qt.ConnectionType.QueuedConnection)
        follow_zoom(self, self._apply_zoom)

    def load(self) -> None:
        """Show "loading…" and start loading the build's timeline."""
        self.notes.setText(LOADING)
        self.tree.clear()
        self.text = ""
        self._pending = self._engine.load_build_phases(*self._build)
        self._pending.add_done_callback(self._done)

    def set_phases(self, phases: BuildPhases) -> None:
        """Replace the shown timeline with ``phases``."""
        self.notes.setText("\n".join(header_lines(phases)))
        self.tree.clear()
        self.tree.addTopLevelItems(
            [QTreeWidgetItem(list(row_cells(row))) for row in phases.rows]
        )
        self.text = build_phases_text(phases)
        self._fit_columns()

    def _apply_zoom(self, level: float) -> None:
        """Show the dialog at zoom ``level``; the columns fit the new font."""
        set_zoomed_font(self, level)
        self._fit_columns()

    def _fit_columns(self) -> None:
        """Size every column to its contents."""
        for column in range(len(COLUMNS)):
            self.tree.resizeColumnToContents(column)

    def _done(self, future: Future[BuildPhases]) -> None:
        """Hand the finished future to the UI thread."""
        # RuntimeError: the dialog was closed (and deleted) while loading.
        with suppress(RuntimeError):
            self.loaded.emit(future)

    def _on_loaded(self, future: Future[BuildPhases]) -> None:
        """Show the loaded timeline, or the load's error; ignore older loads."""
        if future is not self._pending:
            return
        exc = future.exception()
        if exc is not None:
            self.notes.setText(str(exc))
            return
        self.set_phases(future.result())

    def _copy(self) -> None:
        """Put the timeline text on the clipboard."""
        QApplication.clipboard().setText(self.text)


def open_build_timeline_dialog(
    build: BuildKey, engine: HubEngineLike, parent: QWidget | None
) -> BuildTimelineDialog:
    """Open (or reuse) the build's dialog, load the timeline and raise it.

    ``parent`` must not be a ``HistoryDialog``: closing it (``WA_DeleteOnClose``)
    would destroy this dialog too; pass the History dialog's parent instead.

    Returns:
        The shown dialog.
    """
    dialog = BUILD_DIALOGS.get(build)
    if dialog is None:
        dialog = BuildTimelineDialog(build, engine, parent)
        BUILD_DIALOGS[build] = dialog
        forget = partial(_forget, build, dialog)
        dialog.finished.connect(forget)  # pylint: disable=no-member
        dialog.destroyed.connect(forget)  # pylint: disable=no-member
        if parent is None:
            keep_until_finished(dialog)
    dialog.load()
    # raise_() alone leaves a minimized dialog minimized.
    dialog.setWindowState(dialog.windowState() & ~Qt.WindowState.WindowMinimized)
    dialog.show()
    dialog.raise_()
    dialog.activateWindow()
    return dialog


def _forget(build: BuildKey, dialog: BuildTimelineDialog, *_args: object) -> None:
    """Drop ``dialog`` from ``BUILD_DIALOGS`` unless a newer dialog took its place."""
    if BUILD_DIALOGS.get(build) is dialog:
        del BUILD_DIALOGS[build]
