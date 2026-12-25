"""Window chrome: a palette-derived tint on the menu bar and the toolbar.

Stylesheets are set on those two widgets only, never on the window or the
application: a window- or app-wide stylesheet would replace the tree header's
``FilterHeaderStyle`` proxy style.
"""

from __future__ import annotations

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication, QMainWindow, QToolBar

from .theme import is_dark

__all__ = [
    "DARK_SWITCH_COLOURS",
    "REFRESH_BUTTON_NAME",
    "REFRESH_FONT_SCALE",
    "SEPARATOR_MARGIN",
    "SWITCH_COLOURS",
    "apply_chrome",
    "chrome_colours",
    "readable_text",
    "toggle_colours",
]

REFRESH_BUTTON_NAME = "refresh_button"
"""Object name of the toolbar's refresh button; the stylesheet sizes it."""

REFRESH_FONT_SCALE = 1.5
"""Refresh button font size relative to the application font."""

SEPARATOR_MARGIN = 10
"""Horizontal space on each side of a toolbar separator, in pixels."""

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


def readable_text(background: QColor) -> QColor:
    """Return black on a light background (lightness >= 128), else white.

    Toolbar button text takes its colour from the background it sits on, not
    from the palette's ``ButtonText``: on macOS dark mode ``ButtonText`` gave
    black text on a dark button.
    """
    if background.lightness() >= 128:
        return QColor("#000000")
    return QColor("#ffffff")


def toggle_colours(palette: QPalette) -> tuple[QColor, QColor, QColor, QColor]:
    """Return ``(checked fill, checked text, switch fill, switch text)``.

    A checked toggle uses the palette's neutral ``Mid``, so it does not look
    like a selected tree row, with ``readable_text`` of that fill as its text;
    a checked switch the green of the light or dark palette.
    """
    fill = palette.color(QPalette.ColorRole.Mid)
    text = readable_text(fill)
    switch_fill, switch_text = (
        DARK_SWITCH_COLOURS if is_dark(palette) else SWITCH_COLOURS
    )
    return fill, text, QColor(switch_fill), QColor(switch_text)


def apply_chrome(window: QMainWindow, toolbar: QToolBar) -> None:
    """Tint ``window``'s menu bar and ``toolbar``; draw a line under the toolbar.

    The toolbar stylesheet also fills checked toggle buttons; ``switch``
    buttons (dynamic property ``kind``) get the green fill. Enabled buttons,
    pressed and unpressed, get an explicit black or white text from
    ``readable_text`` of their background (``Button`` / ``Mid``): the
    palette's ``ButtonText`` gave black text on a dark button in macOS dark
    mode. The rules match ``:enabled`` only, so disabled buttons keep the
    style's disabled text colour. The switch rule comes last so that it wins
    over the ``:checked:enabled`` rule of equal specificity. Every toolbar
    separator is a 1 px line with ``SEPARATOR_MARGIN`` on each side. The
    refresh button (object name ``REFRESH_BUTTON_NAME``) gets
    ``REFRESH_FONT_SCALE`` times the application font; the size never
    depends on the zoom, which changes only the tree and footer fonts.
    """
    palette = window.palette()
    tint, line = chrome_colours(palette)
    button_text = readable_text(palette.color(QPalette.ColorRole.Button))
    fill, text, switch_fill, switch_text = toggle_colours(palette)
    size = QApplication.font().pointSizeF() * REFRESH_FONT_SCALE
    window.menuBar().setStyleSheet(f"QMenuBar {{ background-color: {tint.name()}; }}")
    toolbar.setStyleSheet(
        f"QToolBar {{ background-color: {tint.name()}; border: none; "
        f"border-bottom: 1px solid {line.name()}; }}\n"
        f"QToolBar QPushButton:enabled {{ color: {button_text.name()}; }}\n"
        f"QToolBar QPushButton:checked {{ background-color: {fill.name()}; }}\n"
        f"QToolBar QPushButton:checked:enabled {{ color: {text.name()}; }}\n"
        f'QToolBar QPushButton[kind="switch"]:checked {{ '
        f"background-color: {switch_fill.name()}; color: {switch_text.name()}; }}\n"
        f"QToolBar::separator {{ width: 1px; background: {line.name()}; "
        f"margin: 0 {SEPARATOR_MARGIN}px; }}\n"
        f"QToolButton#{REFRESH_BUTTON_NAME} {{ font-size: {size:g}pt; }}"
    )
