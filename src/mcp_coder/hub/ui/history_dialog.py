"""The issue history dialog and the ``history`` UI handler.

One non-modal dialog per issue, kept in ``DIALOGS``: running History again
for an open issue replaces its content and raises it. Console links open
with the desktop's browser. Never imports ``extensions``: ``extensions``
imports this module.
"""

from __future__ import annotations

import html
from functools import partial

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QDialogButtonBox,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from ..core.history import BuildEntry, HistoryPayload, console_url, entry_text
from ..core.model import IssueKey, RepoName
from ..core.results import ActionResult
from .base import HubEngineLike, RunAction
from .keep_alive import keep_until_finished

__all__ = ["DIALOGS", "HistoryDialog", "history_html", "open_history_dialog"]

DIALOGS: dict[IssueKey, HistoryDialog] = {}
"""Open history dialogs by issue; tests clear it."""

_GREY = '<div style="color: grey">{}</div>'
_NOTE = '<div style="color: grey"><small>{}</small></div>'
# pre-wrap keeps the two-space column gaps of ``entry_text``.
_ENTRY = '<div style="white-space: pre-wrap">{}</div>'


class HistoryDialog(QDialog):
    """Non-modal, read-only history of one issue; deletes itself when closed."""

    def __init__(self, key: IssueKey, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"History — {key[0]}#{key[1]}")
        self.setModal(False)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.browser = QTextBrowser(self)
        self.browser.setOpenLinks(False)
        # pylint: disable-next=no-member  # inherited Qt signal
        self.browser.anchorClicked.connect(_open_link)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close, self)
        buttons.rejected.connect(self.reject)  # pylint: disable=no-member
        layout = QVBoxLayout(self)
        layout.addWidget(self.browser)
        layout.addWidget(buttons)
        self.resize(800, 600)

    def set_payload(self, payload: HistoryPayload) -> None:
        """Replace the shown history with ``payload``."""
        self.browser.setHtml(history_html(payload))


def history_html(payload: HistoryPayload) -> str:
    """Return the payload as HTML: failing parts greyed, one line per entry."""
    parts: list[str] = []
    if payload.github_error:
        parts.append(_GREY.format(html.escape(f"GitHub: {payload.github_error}")))
    if payload.jenkins_error:
        parts.append(_GREY.format(html.escape(f"Jenkins: {payload.jenkins_error}")))
    elif payload.jenkins_note:
        parts.append(_NOTE.format(html.escape(payload.jenkins_note)))
    for entry in payload.entries:
        line = html.escape(entry_text(entry))
        if isinstance(entry, BuildEntry):
            url = html.escape(console_url(entry.build), quote=True)
            line += f' <a href="{url}">console</a>'
        parts.append(_ENTRY.format(line))
    if not payload.entries and not payload.github_error and not payload.jenkins_error:
        parts.append("<div>no history</div>")
    return "\n".join(parts)


def open_history_dialog(
    result: ActionResult,
    key: IssueKey | None,
    repo: RepoName | None,
    engine: HubEngineLike,
    run_action: RunAction,
) -> None:
    """``UI_ACTIONS`` handler of ``history``: show the issue's history dialog.

    A failed result opens nothing: the status bar already shows its message.
    An issue that already has a dialog gets the new content in that dialog.

    Raises:
        TypeError: An ok result carries no ``HistoryPayload``.
    """
    del repo, engine, run_action
    if not result.ok or key is None:
        return
    payload = result.payload
    if not isinstance(payload, HistoryPayload):
        raise TypeError(f"history result without a HistoryPayload: {payload!r}")
    dialog = DIALOGS.get(key)
    if dialog is None:
        parent = QApplication.activeWindow()
        # Never parent to another history dialog: closing it (WA_DeleteOnClose)
        # would destroy this one too.
        if isinstance(parent, HistoryDialog):
            parent = parent.parentWidget()
        dialog = HistoryDialog(key, parent)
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


def _open_link(url: QUrl) -> None:
    """Open a clicked link (a build's console page) in the desktop's browser."""
    QDesktopServices.openUrl(url)
