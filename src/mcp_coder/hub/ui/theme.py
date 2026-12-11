"""Hub theme: the ``ui.theme`` choice and how it is applied to the application.

The hub always runs the Fusion style; the theme only picks the colour scheme
(``system`` follows the OS live). ``apply_theme`` is the one place that
changes the application's style and scheme, so tests replace it with a spy
instead of changing the shared ``QApplication``. ``is_dark`` decides light or
dark from a palette; ``background`` maps the fixed light backgrounds (attention
tints, Jenkins cells) to their dark replacements.

Imports nothing from other ``hub.ui`` modules, so any of them can import it.
"""

from __future__ import annotations

from functools import lru_cache, partial

from PySide6.QtCore import Qt
from PySide6.QtGui import QActionGroup, QColor, QPalette
from PySide6.QtWidgets import QApplication, QMenu

from ..core.settings import SettingsStore

__all__ = [
    "DARK_BACKGROUNDS",
    "DEFAULT_THEME",
    "THEMES",
    "THEME_KEY",
    "apply_theme",
    "background",
    "build_theme_menu",
    "is_dark",
    "resolve_theme",
]

THEME_KEY = "ui.theme"
"""Settings path of the saved theme name."""

DEFAULT_THEME = "system"
"""Theme used without a saved value or with an unknown one."""

THEMES: dict[str, Qt.ColorScheme] = {
    "system": Qt.ColorScheme.Unknown,
    "light": Qt.ColorScheme.Light,
    "dark": Qt.ColorScheme.Dark,
}
"""Theme name -> colour scheme; insertion order is the menu order."""

DARK_BACKGROUNDS: dict[str, str] = {
    "#fff4c2": "#4d4221",  # attention yellow
    "#f9c9c9": "#5c2b2b",  # attention red
    "#e39a9a": "#7a2626",  # attention dark red
    "#fff3cd": "#4d4220",  # Jenkins waiting
    "#cfe2ff": "#1f3a5f",  # Jenkins running
    "#d1e7dd": "#1e4630",  # Jenkins success
    "#f8d7da": "#6b2035",  # Jenkins failed: unlike attention red, shows on red rows
}
"""Dark replacement of each light background (``QColor.name()`` keys)."""

_DARK_LIGHTNESS = 128
"""``Window`` lightness below which a palette counts as dark."""


def is_dark(palette: QPalette) -> bool:
    """Return whether ``palette`` is dark: its window lightness is below 128."""
    return palette.color(QPalette.ColorRole.Window).lightness() < _DARK_LIGHTNESS


@lru_cache(maxsize=32)
def _colour(hex_colour: str) -> QColor:
    """Return the ``QColor`` of a hex colour; cached, the table is small."""
    return QColor(hex_colour)


def background(colour: QColor, dark: bool) -> QColor:
    """Return the dark replacement of ``colour`` in dark, else ``colour`` itself.

    A colour without an entry in ``DARK_BACKGROUNDS`` is returned unchanged.
    """
    mapped = DARK_BACKGROUNDS.get(colour.name()) if dark else None
    return colour if mapped is None else _colour(mapped)


def resolve_theme(saved: object) -> str:
    """Return ``saved`` when it is a known theme name, else ``DEFAULT_THEME``."""
    if isinstance(saved, str) and saved in THEMES:
        return saved
    return DEFAULT_THEME


def apply_theme(app: QApplication, theme: str) -> None:
    """Set the Fusion style and the colour scheme of ``theme`` on ``app``."""
    app.setStyle("Fusion")
    app.styleHints().setColorScheme(THEMES[theme])


def build_theme_menu(menu: QMenu, settings: SettingsStore) -> QActionGroup:
    """Fill ``menu`` with one radio entry per theme; the saved one is checked.

    Returns:
        The exclusive action group, parented to ``menu``.
    """
    group = QActionGroup(menu)
    group.setExclusive(True)
    current = resolve_theme(settings.get(THEME_KEY))
    for name in THEMES:
        act = menu.addAction(name.capitalize())
        act.setCheckable(True)
        act.setChecked(name == current)
        group.addAction(act)
        act.triggered.connect(partial(_choose, settings, name))
    return group


def _choose(settings: SettingsStore, theme: str, _checked: bool = False) -> None:
    """Save ``theme`` (no change callback) and apply it to the running app.

    ``apply_theme`` is looked up at call time, so tests can replace it.
    """
    settings.update(THEME_KEY, lambda _old: theme, notify=False)
    app = QApplication.instance()
    if isinstance(app, QApplication):
        apply_theme(app, theme)
