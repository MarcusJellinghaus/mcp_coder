"""Specs for the Qt-side registries: dock widgets and window hooks."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from ..base import HubEngineLike

if TYPE_CHECKING:
    from PySide6.QtWidgets import QApplication, QWidget

    from ..adapter import QtSnapshotBridge
    from ..main_window import HubMainWindow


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
