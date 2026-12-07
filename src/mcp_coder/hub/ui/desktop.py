"""Open files and folders with the desktop's default application.

``open_path`` is the one helper for that. ``open_config`` is the
``UI_ACTIONS`` handler of ``open_config``; the engine's registry loader
picks up edits to the config file by its mtime. Never imports
``extensions``: ``extensions`` imports this module.
"""

from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices

from mcp_coder.utils.user_config import get_config_file_path

from ..core.model import IssueKey, RepoName
from ..core.results import ActionResult
from .base import HubEngineLike, RunAction

__all__ = ["open_config", "open_path"]

logger = logging.getLogger(__name__)


def open_path(path: Path) -> bool:
    """Open a file or folder with the OS default application.

    Returns:
        Qt's success flag.
    """
    return QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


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
    path = get_config_file_path()
    if not open_path(path):
        logger.warning("Could not open %s", path)
