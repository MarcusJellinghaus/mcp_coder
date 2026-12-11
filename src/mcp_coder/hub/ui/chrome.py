"""Window chrome: a palette-derived tint on the menu bar and the toolbar.

Stylesheets are set on those two widgets only, never on the window or the
application: a window- or app-wide stylesheet would replace the tree header's
``FilterHeaderStyle`` proxy style.
"""

from __future__ import annotations

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QMainWindow, QToolBar

from .theme import is_dark

__all__ = ["apply_chrome", "chrome_colours"]

_TINT_FACTOR = 106
"""``QColor.darker`` factor of the tint in a light palette."""

_DARK_TINT_FACTOR = 160
"""``QColor.lighter`` factor of the tint in a dark palette.

``darker`` is multiplicative: on a near-black window it changes the lightness
by a few steps only, so a dark palette lightens instead (``#1e1e1e`` →
``#303030``).
"""


def chrome_colours(palette: QPalette) -> tuple[QColor, QColor]:
    """Return ``(tint, line)``: the bar background and the line under the toolbar.

    The tint is the window colour, darkened in a light palette and lightened
    in a dark one.
    """
    window = palette.color(QPalette.ColorRole.Window)
    if is_dark(palette):
        tint = window.lighter(_DARK_TINT_FACTOR)
    else:
        tint = window.darker(_TINT_FACTOR)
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
