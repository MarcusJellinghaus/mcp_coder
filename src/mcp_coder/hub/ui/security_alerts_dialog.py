"""The Security alerts dialog and the ``security_alerts_dialog`` UI handler.

One non-modal dialog, kept in ``_DIALOG``: running the action again (footer
click, View menu, Refresh) replaces its content and raises it. The table is
sortable; Severity sorts by rank, not alphabetically. One filter field hides
the rows none of whose cells contain its text. Double-clicking a row opens its
link with the desktop's browser. Refresh asks the engine for a full poll of
``repo_alerts``; the finished future comes back through the queued
``refreshed`` signal, then the action runs again. Never imports
``extensions``: ``extensions`` imports this module.
"""

from __future__ import annotations

from concurrent.futures import Future
from contextlib import suppress
from functools import partial

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QDialogButtonBox,
    QLabel,
    QLineEdit,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from mcp_coder.workflows.pr_health.repo_alerts import severity_rank

from ..core.actions.security_alerts import AlertRow, SecurityAlertsPayload
from ..core.model import IssueKey, RepoName
from ..core.results import ActionResult, RefreshOutcome
from ..core.sources.repo_alerts import ACTION_ID, SOURCE_NAME
from .base import HubEngineLike, RunAction
from .keep_alive import keep_until_finished
from .zoom import follow_zoom, set_zoomed_font

__all__ = ["COLUMNS", "SecurityAlertsDialog", "open_security_alerts_dialog"]

COLUMNS = ("Repo", "Kind", "Severity", "Title", "Link")
_SEVERITY_COLUMN = COLUMNS.index("Severity")
_URL_ROLE = Qt.ItemDataRole.UserRole

REFRESHING = "refreshing…"

NOT_READ = "alerts not read yet"
"""Status while no read succeeded: an empty table then is not "no alerts"."""

_DIALOG: SecurityAlertsDialog | None = None
"""The one open dialog; tests reset it."""


class _SeverityItem(QTableWidgetItem):
    """Severity cell: sorts by ``severity_rank``, most severe first."""

    def __lt__(self, other: QTableWidgetItem) -> bool:
        return severity_rank(self.text() or None) < severity_rank(other.text() or None)


class SecurityAlertsDialog(QDialog):
    """Non-modal table of the shown repos' security alerts; deletes itself when closed."""

    refreshed = Signal(object)
    """Emitted with the ``RefreshOutcome`` from any thread; queued, so
    ``_on_refreshed`` runs on the UI thread."""

    def __init__(
        self,
        engine: HubEngineLike,
        run_action: RunAction,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._engine = engine
        self._run_action = run_action
        self._outcome: RefreshOutcome | None = None
        self.setWindowTitle("Security alerts")
        self.setModal(False)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.filter = QLineEdit(self)
        self.filter.setPlaceholderText("Filter")
        self.filter.setClearButtonEnabled(True)
        self.filter.textChanged.connect(self._apply_filter)  # pylint: disable=no-member
        self.status = QLabel(self)
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        self.status.setVisible(False)
        self.table = QTableWidget(0, len(COLUMNS), self)
        self.table.setHorizontalHeaderLabels(list(COLUMNS))
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.verticalHeader().setVisible(False)
        # pylint: disable-next=no-member  # inherited Qt signal
        self.table.itemDoubleClicked.connect(_open_item)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close, self)
        self.refresh_button = buttons.addButton(
            "Refresh", QDialogButtonBox.ButtonRole.ActionRole
        )
        # pylint: disable-next=no-member  # inherited Qt signal
        self.refresh_button.clicked.connect(self._refresh)
        buttons.rejected.connect(self.reject)  # pylint: disable=no-member
        layout = QVBoxLayout(self)
        layout.addWidget(self.filter)
        layout.addWidget(self.status)
        layout.addWidget(self.table)
        layout.addWidget(buttons)
        self.resize(900, 500)
        # Queued: the future may finish on an engine thread, and the slot
        # touches widgets.
        self.refreshed.connect(self._on_refreshed, Qt.ConnectionType.QueuedConnection)
        follow_zoom(self, self._apply_zoom)

    def set_payload(self, payload: SecurityAlertsPayload) -> None:
        """Replace the shown rows with ``payload``'s; consume the refresh outcome."""
        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(payload.rows))
        for index, row in enumerate(payload.rows):
            for column, item in enumerate(_items(row)):
                self.table.setItem(index, column, item)
        self.table.setSortingEnabled(True)
        self._apply_filter(self.filter.text())
        notes = (
            _refresh_failure(self._outcome, payload),
            NOT_READ if payload.not_read else "",
        )
        self._set_status("; ".join(note for note in notes if note))
        self._outcome = None
        self.table.resizeColumnsToContents()

    def _set_status(self, text: str) -> None:
        """Show ``text`` above the table; hide the label when empty."""
        self.status.setText(text)
        self.status.setVisible(bool(text))

    def _apply_filter(self, text: str) -> None:
        """Hide the rows none of whose cells contain ``text`` (case-insensitive)."""
        needle = text.casefold()
        for row in range(self.table.rowCount()):
            cells = (self.table.item(row, column) for column in range(len(COLUMNS)))
            match = any(
                needle in cell.text().casefold() for cell in cells if cell is not None
            )
            self.table.setRowHidden(row, not match)

    def _refresh(self) -> None:
        """Start a full poll of ``repo_alerts``; the button stays off until done."""
        self.refresh_button.setEnabled(False)
        self._set_status(REFRESHING)
        future = self._engine.refresh(SOURCE_NAME, full=True)
        future.add_done_callback(self._refresh_done)

    def _refresh_done(self, f: Future[RefreshOutcome]) -> None:
        """Hand the refresh outcome to the UI thread; runs on any thread."""
        # RuntimeError: the dialog was closed (and deleted) while refreshing.
        with suppress(RuntimeError):
            self.refreshed.emit(f.result())

    def _on_refreshed(self, outcome: RefreshOutcome) -> None:
        """Keep the outcome for the next payload and run the action again."""
        self._outcome = outcome
        self.refresh_button.setEnabled(True)
        self._run_action(ACTION_ID, None, None)

    def _apply_zoom(self, level: float) -> None:
        """Show the dialog at zoom ``level``; the columns fit the new font."""
        set_zoomed_font(self, level)
        self.table.resizeColumnsToContents()


def _refresh_failure(
    outcome: RefreshOutcome | None, payload: SecurityAlertsPayload
) -> str:
    """Return the ``refresh failed`` status text; ``""`` when nothing failed.

    An ``ERROR`` outcome always reports a failure, also without a
    ``Fact.error`` (no fact exists before the first successful read).
    """
    if outcome is RefreshOutcome.PAUSED:
        return "refresh failed: rate-limit pause"
    if payload.refresh_error:
        return f"refresh failed: {payload.refresh_error}"
    if outcome is RefreshOutcome.ERROR:
        return "refresh failed"
    return ""


def _items(row: AlertRow) -> list[QTableWidgetItem]:
    """Return the five cells of ``row``; each carries its URL and tooltip."""
    cells = [
        QTableWidgetItem(row.repo),
        QTableWidgetItem(row.kind),
        _SeverityItem(row.severity),
        QTableWidgetItem(row.title),
        QTableWidgetItem(row.url),
    ]
    for cell in cells:
        cell.setToolTip(row.tooltip)
        if row.url:
            cell.setData(_URL_ROLE, row.url)
    return cells


def _open_item(item: QTableWidgetItem) -> None:
    """Open a double-clicked row's link in the browser; rows without one do nothing."""
    url = item.data(_URL_ROLE)
    if url:
        QDesktopServices.openUrl(QUrl(url))


def open_security_alerts_dialog(
    result: ActionResult,
    key: IssueKey | None,
    repo: RepoName | None,
    engine: HubEngineLike,
    run_action: RunAction,
) -> None:
    """``UI_ACTIONS`` handler of ``security_alerts_dialog``: show the alerts.

    A failed result opens nothing: the status bar already shows its message.
    An open dialog gets the new content.

    Raises:
        TypeError: An ok result carries no ``SecurityAlertsPayload``.
    """
    global _DIALOG  # noqa: PLW0603  # pylint: disable=global-statement
    del key, repo
    if not result.ok:
        return
    payload = result.payload
    if not isinstance(payload, SecurityAlertsPayload):
        raise TypeError(f"security_alerts_dialog result without a payload: {payload!r}")
    dialog = _DIALOG
    if dialog is None:
        parent = QApplication.activeWindow()
        dialog = SecurityAlertsDialog(engine, run_action, parent)
        _DIALOG = dialog
        forget = partial(_forget, dialog)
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


def _forget(dialog: SecurityAlertsDialog, *_args: object) -> None:
    """Drop ``dialog`` from ``_DIALOG`` unless a newer dialog took its place."""
    global _DIALOG  # noqa: PLW0603  # pylint: disable=global-statement
    if _DIALOG is dialog:
        _DIALOG = None
