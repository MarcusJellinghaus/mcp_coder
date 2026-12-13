"""Qt-side registries the window reads as module attributes.

``UI_ACTIONS`` maps an action id to the handler that runs on the UI thread
after every run of that action (``ok`` or not). ``DOCKS`` lists the dock
widgets and ``UI_EXTENSIONS`` the hooks installed once the window is built.
The window looks every registry up at build or call time, so tests can
monkeypatch them.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING

from .. import chart_dialog, favourites, filter_header, tray
from ..base import HubEngineLike, RunAction, UiActionHandler
from ..chart_dialog import open_dependency_chart
from ..desktop import open_config
from ..extra_labels_dialog import open_extra_labels_dialog
from ..favourite_dialog import open_add_favourite_dialog, set_favourite_handler
from ..history_dialog import open_history_dialog
from ..log_view import make_log_dock
from ..repo_dialog import open_repo_dialog
from ..text_dialog import show_verify_output

if TYPE_CHECKING:
    from PySide6.QtWidgets import QApplication, QWidget

    from ..adapter import QtSnapshotBridge
    from ..main_window import HubMainWindow

__all__ = [
    "DOCKS",
    "DockSpec",
    "RunAction",
    "UI_ACTIONS",
    "UI_EXTENSIONS",
    "UiActionHandler",
    "UiExtension",
]


@dataclass(frozen=True)
class DockSpec:
    """A dock widget on the window's right side, toggled from the View menu.

    ``id`` names the dock (``objectName`` ``dock_<id>``, matched when the
    window state is restored).
    """

    id: str
    title: str
    order: int
    factory: Callable[[HubMainWindow, QtSnapshotBridge], QWidget]
    default_visible: bool = True


@dataclass(frozen=True)
class UiExtension:
    """A hook installed after the window's toolbar, menus and docks exist."""

    id: str
    install: Callable[
        [HubMainWindow, QtSnapshotBridge, QApplication, HubEngineLike], None
    ]


UI_ACTIONS: dict[str, UiActionHandler] = {
    "repos": open_repo_dialog,
    "open_config": open_config,
    "run_verify": show_verify_output,
    "history": open_history_dialog,
    "verify_repo": show_verify_output,
    "add_favourite": partial(set_favourite_handler, on=True),
    "remove_favourite": partial(set_favourite_handler, on=False),
    "add_favourite_dialog": open_add_favourite_dialog,
    "extra_labels_dialog": open_extra_labels_dialog,
    "dependency_chart": open_dependency_chart,
}
DOCKS: list[DockSpec] = [
    DockSpec("log", "Log", 10, make_log_dock, default_visible=False)
]
UI_EXTENSIONS: list[UiExtension] = [
    UiExtension("favourites", favourites.install),
    UiExtension("tray", tray.install),
    UiExtension("column_filters", filter_header.install),
    UiExtension("dependency_chart", chart_dialog.install),
]
