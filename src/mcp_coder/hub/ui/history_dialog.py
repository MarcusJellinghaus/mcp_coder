"""The issue timeline dialog and the ``history`` UI handler.

One non-modal dialog per issue, kept in ``DIALOGS``: running History again
for an open issue replaces its content and raises it. The timeline is a tree:
one row per period, the builds of a period as its collapsed children. Issue
comments are rows too: children of their build or period, else top level.
Double-clicking a build opens its console, a comment opens it on GitHub, a PR
row its pull request, all with the desktop's browser. Build rows have a
context menu: "Build timeline…" opens the build's phase timeline dialog,
"Open console" its console. Copy as text puts the full-detail text on the
clipboard. Never imports ``extensions``: ``extensions`` imports this module.
"""

from __future__ import annotations

import html
from functools import partial

from PySide6.QtCore import QPoint, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QDialogButtonBox,
    QLabel,
    QMenu,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from mcp_coder.services.issue_timeline.render import (
    COLUMNS,
    TableRow,
    notes,
    table_rows,
    timeline_text,
)
from mcp_coder.services.issue_timeline.timeline import IssueTimeline

from ..core.model import IssueKey, RepoName
from ..core.results import ActionResult
from .base import HubEngineLike, RunAction
from .build_timeline_dialog import BuildTimelineDialog, open_build_timeline_dialog
from .keep_alive import keep_until_finished
from .zoom import follow_zoom, set_zoomed_font

__all__ = ["DIALOGS", "HistoryDialog", "open_history_dialog"]

DIALOGS: dict[IssueKey, HistoryDialog] = {}
"""Open history dialogs by issue; tests clear it."""

_URL_ROLE = Qt.ItemDataRole.UserRole
_BUILD_ROLE = Qt.ItemDataRole.UserRole + 1
"""``(job_path, number)`` of a build row, in column 0."""


class HistoryDialog(QDialog):
    """Non-modal, read-only timeline of one issue; deletes itself when closed."""

    def __init__(
        self, key: IssueKey, engine: HubEngineLike, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self._engine = engine
        self.setWindowTitle(f"History — {key[0]}#{key[1]}")
        self.setModal(False)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.text = ""
        self.notes = QLabel(self)
        self.notes.setTextFormat(Qt.TextFormat.PlainText)
        self.notes.setStyleSheet("color: grey")
        self.notes.setWordWrap(True)
        self.notes.setVisible(False)
        self.tree = QTreeWidget(self)
        self.tree.setColumnCount(len(COLUMNS))
        self.tree.setHeaderLabels(list(COLUMNS))
        # pylint: disable-next=no-member  # inherited Qt signal
        self.tree.itemDoubleClicked.connect(_open_item)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        # pylint: disable-next=no-member  # inherited Qt signal
        self.tree.customContextMenuRequested.connect(self._show_menu)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close, self)
        copy = buttons.addButton("Copy as text", QDialogButtonBox.ButtonRole.ActionRole)
        copy.clicked.connect(self._copy)  # pylint: disable=no-member
        buttons.rejected.connect(self.reject)  # pylint: disable=no-member
        layout = QVBoxLayout(self)
        layout.addWidget(self.notes)
        layout.addWidget(self.tree)
        layout.addWidget(buttons)
        self.resize(900, 600)
        follow_zoom(self, self._apply_zoom)

    def set_payload(self, timeline: IssueTimeline) -> None:
        """Replace the shown timeline with ``timeline``."""
        lines = notes(timeline)
        self.notes.setText("\n".join(lines))
        self.notes.setVisible(bool(lines))
        self.tree.clear()
        self.tree.addTopLevelItems([_item(row) for row in table_rows(timeline)])
        self.text = timeline_text(timeline)
        self._fit_columns()

    def _apply_zoom(self, level: float) -> None:
        """Show the dialog at zoom ``level``; the columns fit the new font."""
        set_zoomed_font(self, level)
        self._fit_columns()

    def _fit_columns(self) -> None:
        """Size every column to its contents."""
        for column in range(len(COLUMNS)):
            self.tree.resizeColumnToContents(column)

    def build_menu(self, item: QTreeWidgetItem | None) -> QMenu | None:
        """Return the context menu of a build row; ``None`` for any other row."""
        if item is None:
            return None
        build = item.data(0, _BUILD_ROLE)
        if not build:
            return None
        job_path, number = build  # Qt may hand the tuple back as a list
        menu = QMenu(self)
        timeline = menu.addAction("Build timeline…")
        # pylint: disable-next=no-member  # inherited Qt signal
        timeline.triggered.connect(
            lambda: open_build_timeline_dialog(
                (job_path, number), self._engine, self.parentWidget()
            )
        )
        console = menu.addAction("Open console")
        # pylint: disable-next=no-member  # inherited Qt signal
        console.triggered.connect(lambda: _open_item(item, 0))
        return menu

    def _show_menu(self, pos: QPoint) -> None:
        """Show the context menu of the row at ``pos``, if it has one."""
        menu = self.build_menu(self.tree.itemAt(pos))
        if menu is not None:
            menu.exec(self.tree.viewport().mapToGlobal(pos))

    def _copy(self) -> None:
        """Put the full-detail timeline text on the clipboard."""
        QApplication.clipboard().setText(self.text)


def _item(row: TableRow) -> QTreeWidgetItem:
    """Return the tree item of ``row``, with its children.

    The cells are plain text. The tooltip is escaped and forced to rich text
    (``<qt>``) so Qt never guesses the format of the plain text; ``<br>``
    keeps the line breaks of a multi-line tooltip. The row's URL (a build's
    console or a comment on GitHub) is stored in ``UserRole`` of column 0, a
    build row's ``(job_path, number)`` in ``_BUILD_ROLE``.
    """
    item = QTreeWidgetItem(list(row.cells))
    tooltip = "<qt>" + html.escape(row.tooltip).replace("\n", "<br>")
    for column in range(len(row.cells)):
        item.setToolTip(column, tooltip)
    if row.url:
        item.setData(0, _URL_ROLE, row.url)
    if row.build:
        item.setData(0, _BUILD_ROLE, row.build)
    item.addChildren([_item(child) for child in row.children])
    return item


def _open_item(item: QTreeWidgetItem, column: int) -> None:
    """Open a double-clicked row's URL (build console, comment or PR) in the browser."""
    del column
    url = item.data(0, _URL_ROLE)
    if url:
        QDesktopServices.openUrl(QUrl(url))


def open_history_dialog(
    result: ActionResult,
    key: IssueKey | None,
    repo: RepoName | None,
    engine: HubEngineLike,
    run_action: RunAction,
) -> None:
    """``UI_ACTIONS`` handler of ``history``: show the issue's timeline dialog.

    A failed result opens nothing: the status bar already shows its message.
    An issue that already has a dialog gets the new content in that dialog.

    Raises:
        TypeError: An ok result carries no ``IssueTimeline``.
    """
    del repo, run_action
    if not result.ok or key is None:
        return
    payload = result.payload
    if not isinstance(payload, IssueTimeline):
        raise TypeError(f"history result without an IssueTimeline: {payload!r}")
    dialog = DIALOGS.get(key)
    if dialog is None:
        # Read after the load: a build timeline dialog may be active by now.
        parent = QApplication.activeWindow()
        # Never parent to a history or build timeline dialog: closing it
        # (WA_DeleteOnClose) would destroy this one too, and parent chains
        # would keep growing.
        if isinstance(parent, (HistoryDialog, BuildTimelineDialog)):
            parent = parent.parentWidget()
        dialog = HistoryDialog(key, engine, parent)
        DIALOGS[key] = dialog
        forget = partial(_forget, key, dialog)
        dialog.finished.connect(forget)  # pylint: disable=no-member
        dialog.destroyed.connect(forget)  # pylint: disable=no-member
        if parent is None:
            keep_until_finished(dialog)
    dialog.set_payload(payload)
    # raise_() alone leaves a minimized dialog minimized: the rerun would show nothing.
    dialog.setWindowState(dialog.windowState() & ~Qt.WindowState.WindowMinimized)
    dialog.show()
    dialog.raise_()
    dialog.activateWindow()


def _forget(key: IssueKey, dialog: HistoryDialog, *_args: object) -> None:
    """Drop ``dialog`` from ``DIALOGS`` unless a newer dialog took its place."""
    if DIALOGS.get(key) is dialog:
        del DIALOGS[key]
