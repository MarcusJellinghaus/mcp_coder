"""Window chrome: a palette-derived tint on the menu bar and the toolbar.

Stylesheets are set on those two widgets only, never on the window or the
application: a window- or app-wide stylesheet would replace the tree header's
``FilterHeaderStyle`` proxy style.
"""

from __future__ import annotations

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QMainWindow, QToolBar

__all__ = ["apply_chrome", "chrome_colours"]

_TINT_FACTOR = 106
"""``QColor.darker`` factor of the tint; darker of dark keeps dark mode working."""


def chrome_colours(palette: QPalette) -> tuple[QColor, QColor]:
    """Return ``(tint, line)``: the bar background and the line under the toolbar."""
    tint = palette.color(QPalette.ColorRole.Window).darker(_TINT_FACTOR)
    line = palette.color(QPalette.ColorRole.Mid)
    return tint, line


def apply_chrome(window: QMainWindow, toolbar: QToolBar) -> None:
    """Tint ``window``'s menu bar and ``toolbar``; draw a line under the toolbar."""
    tint, line = chrome_colours(window.palette())
    window.menuBar().setStyleSheet(f"QMenuBar {{ background-color: {tint.name()}; }}")
    toolbar.setStyleSheet(
        f"QToolBar {{ background-color: {tint.name()}; border: none; "
        f"border-bottom: 1px solid {line.name()}; }}"
    )
