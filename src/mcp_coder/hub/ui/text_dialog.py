"""Read-only text dialog and the ``run_verify`` UI handler.

``show_text_dialog`` is the one non-modal viewer for long text (verify
output, logs). Never imports ``extensions``: ``extensions`` imports this
module.
"""

from __future__ import annotations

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
from .keep_alive import keep_until_finished
from .zoom import follow_zoom, set_zoomed_font, zoomed_font

__all__ = ["show_text_dialog", "show_verify_output"]


def show_text_dialog(
    title: str, text: str, parent: QWidget | None = None, *, copy: bool = False
) -> QDialog:
    """Show ``text`` in a non-modal, read-only, monospace dialog.

    The dialog deletes itself when closed. Without a parent, a module-level
    reference keeps it alive until it finishes. With ``copy``, a Copy button
    puts ``text`` on the clipboard; the dialog stays open.

    Returns:
        The shown dialog.
    """
    dialog = QDialog(parent)
    dialog.setWindowTitle(title)
    dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    dialog.setModal(False)
    edit = QPlainTextEdit(dialog)
    edit.setReadOnly(True)
    fixed = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
    edit.setFont(fixed)
    edit.setPlainText(text)
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close, dialog)
    buttons.rejected.connect(dialog.reject)  # pylint: disable=no-member
    if copy:
        copy_button = buttons.addButton("Copy", QDialogButtonBox.ButtonRole.ActionRole)
        copy_button.clicked.connect(lambda: QApplication.clipboard().setText(text))
    layout = QVBoxLayout(dialog)
    layout.addWidget(edit)
    layout.addWidget(buttons)
    dialog.resize(800, 600)

    def apply(level: float) -> None:
        # The edit's own monospace font blocks the dialog font: zoom it too.
        set_zoomed_font(dialog, level)
        edit.setFont(zoomed_font(fixed, level))

    follow_zoom(dialog, apply)
    if parent is None:
        keep_until_finished(dialog)
    dialog.show()
    return dialog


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
