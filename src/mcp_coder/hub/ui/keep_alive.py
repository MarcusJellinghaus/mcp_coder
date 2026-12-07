"""Keeps parentless dialogs referenced while they are open.

A dialog without a Qt parent is owned by its Python reference alone; when the
handler that opened it returns, it would be collected and vanish. Never
imports ``extensions``: the dialog modules ``extensions`` imports use it.
"""

from __future__ import annotations

from functools import partial

from PySide6.QtWidgets import QDialog

__all__ = ["keep_until_finished"]

_open: list[QDialog] = []
"""Parentless dialogs that have not finished yet."""


def keep_until_finished(dialog: QDialog) -> None:
    """Hold a reference to ``dialog`` until it emits ``finished``."""
    _open.append(dialog)
    dialog.finished.connect(partial(_release, dialog))  # pylint: disable=no-member


def _release(dialog: QDialog, _result: int) -> None:
    """Drop the reference to a dialog once it has finished."""
    if dialog in _open:
        _open.remove(dialog)
