"""Read-only text dialog and the ``run_verify`` UI handler.

``show_text_dialog`` is the one non-modal viewer for long text (verify
output, logs). Never imports ``extensions``: ``extensions`` imports this
module.
"""

from __future__ import annotations

from functools import partial

from PySide6.QtCore import Qt
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QDialogButtonBox,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)

from ..core.model import IssueKey, RepoName
from ..core.results import ActionResult
from .base import HubEngineLike, RunAction

__all__ = ["show_text_dialog", "show_verify_output"]

_open_parentless: list[QDialog] = []
"""Dialogs shown without a parent; kept referenced until they finish."""


def show_text_dialog(title: str, text: str, parent: QWidget | None = None) -> QDialog:
    """Show ``text`` in a non-modal, read-only, monospace dialog.

    The dialog deletes itself when closed. Without a parent, a module-level
    reference keeps it alive until it finishes.

    Returns:
        The shown dialog.
    """
    dialog = QDialog(parent)
    dialog.setWindowTitle(title)
    dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    dialog.setModal(False)
    edit = QPlainTextEdit(dialog)
    edit.setReadOnly(True)
    edit.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
    edit.setPlainText(text)
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close, dialog)
    buttons.rejected.connect(dialog.reject)  # pylint: disable=no-member
    layout = QVBoxLayout(dialog)
    layout.addWidget(edit)
    layout.addWidget(buttons)
    dialog.resize(800, 600)
    if parent is None:
        _open_parentless.append(dialog)
        dialog.finished.connect(  # pylint: disable=no-member
            partial(_release, dialog)
        )
    dialog.show()
    return dialog


def _release(dialog: QDialog, _result: int) -> None:
    """Drop the reference to a parentless dialog once it has finished."""
    if dialog in _open_parentless:
        _open_parentless.remove(dialog)


def show_verify_output(
    result: ActionResult,
    key: IssueKey | None,
    repo: RepoName | None,
    engine: HubEngineLike,
    run_action: RunAction,
) -> None:
    """Show the verify output; without a payload, the status bar already told."""
    del key, repo, engine, run_action
    if result.payload is None:
        return
    show_text_dialog("Verify", str(result.payload), QApplication.activeWindow())
