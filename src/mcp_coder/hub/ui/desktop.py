"""Open files and folders with the desktop's default application.

``open_path`` is the one helper for that. ``open_config`` and
``show_config_error`` are the ``UI_ACTIONS`` handlers of ``open_config`` and
``config_error_dialog``; the engine's registry loader picks up edits to the
config file by its mtime. Never imports ``extensions``: ``extensions``
imports this module.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import cast

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication, QDialogButtonBox

from mcp_coder.utils.user_config import get_config_file_path

from ..core.model import ConfigProblem, IssueKey, RepoName
from ..core.results import ActionResult
from .base import HubEngineLike, RunAction
from .text_dialog import show_text_dialog

__all__ = ["open_config", "open_path", "show_config_error"]

logger = logging.getLogger(__name__)


def open_path(path: Path) -> bool:
    """Open a file or folder with the OS default application.

    Returns:
        Qt's success flag.
    """
    return QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


def _open_or_warn(path: Path) -> None:
    """Open ``path``; log a warning when nothing opens it."""
    if not open_path(path):
        logger.warning("Could not open %s", path)


def open_config(
    result: ActionResult,
    key: IssueKey | None,
    repo: RepoName | None,
    engine: HubEngineLike,
    run_action: RunAction,
) -> None:
    """Open the user config file; log a warning when nothing opens it.

    A failed result opens nothing: the status bar already shows its message.
    """
    del key, repo, engine, run_action
    if not result.ok:
        return
    _open_or_warn(get_config_file_path())


def show_config_error(
    result: ActionResult,
    key: IssueKey | None,
    repo: RepoName | None,
    engine: HubEngineLike,
    run_action: RunAction,
) -> None:
    """Show the config error's full message, with a button opening the file.

    Without a ``ConfigProblem`` payload (the error is gone, or the action
    failed) nothing opens.
    """
    del key, repo, engine, run_action
    problem = result.payload
    if not isinstance(problem, ConfigProblem):
        return
    dialog = show_text_dialog(
        "Config error", problem.message, QApplication.activeWindow(), copy=True
    )
    buttons = cast(QDialogButtonBox, dialog.findChild(QDialogButtonBox))
    button = buttons.addButton(
        "Open config.toml", QDialogButtonBox.ButtonRole.ActionRole
    )
    button.clicked.connect(lambda: _open_or_warn(problem.file))
