"""Window chrome: a palette-derived tint on the menu bar and the toolbar.

Stylesheets are set on those two widgets only, never on the window or the
application: a window- or app-wide stylesheet would replace the tree header's
``FilterHeaderStyle`` proxy style.
"""

from __future__ import annotations

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QMainWindow, QToolBar

from .theme import is_dark

__all__ = [
    "DARK_SWITCH_COLOURS",
    "SWITCH_COLOURS",
    "apply_chrome",
    "chrome_colours",
    "toggle_colours",
]

SWITCH_COLOURS = ("#2e7d32", "#ffffff")
"""``(fill, text)`` of a checked switch button in a light palette."""

DARK_SWITCH_COLOURS = ("#4caf50", "#000000")
"""``(fill, text)`` of a checked switch button in a dark palette."""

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


def toggle_colours(palette: QPalette) -> tuple[QColor, QColor, QColor, QColor]:
    """Return ``(checked fill, checked text, switch fill, switch text)``.

    A checked toggle uses the palette's ``Highlight`` / ``HighlightedText``;
    a checked switch the green of the light or dark palette.
    """
    fill = palette.color(QPalette.ColorRole.Highlight)
    text = palette.color(QPalette.ColorRole.HighlightedText)
    switch_fill, switch_text = (
        DARK_SWITCH_COLOURS if is_dark(palette) else SWITCH_COLOURS
    )
    return fill, text, QColor(switch_fill), QColor(switch_text)


def apply_chrome(window: QMainWindow, toolbar: QToolBar) -> None:
    """Tint ``window``'s menu bar and ``toolbar``; draw a line under the toolbar.

    The toolbar stylesheet also fills checked toggle buttons; ``switch``
    buttons (dynamic property ``kind``) get the green fill.
    """
    palette = window.palette()
    tint, line = chrome_colours(palette)
    fill, text, switch_fill, switch_text = toggle_colours(palette)
    window.menuBar().setStyleSheet(f"QMenuBar {{ background-color: {tint.name()}; }}")
    toolbar.setStyleSheet(
        f"QToolBar {{ background-color: {tint.name()}; border: none; "
        f"border-bottom: 1px solid {line.name()}; }}\n"
        f"QToolBar QPushButton:checked {{ background-color: {fill.name()}; "
        f"color: {text.name()}; }}\n"
        f'QToolBar QPushButton[kind="switch"]:checked {{ '
        f"background-color: {switch_fill.name()}; color: {switch_text.name()}; }}"
    )
