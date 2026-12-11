"""Hub theme: the ``ui.theme`` choice and how it is applied to the application.

The hub always runs the Fusion style; the theme only picks the colour scheme
(``system`` follows the OS live). ``apply_theme`` is the one place that
changes the application's style and scheme, so tests replace it with a spy
instead of changing the shared ``QApplication``.

Imports nothing from other ``hub.ui`` modules, so any of them can import it.
"""

from __future__ import annotations

from functools import partial

from PySide6.QtCore import Qt
from PySide6.QtGui import QActionGroup
from PySide6.QtWidgets import QApplication, QMenu

from ..core.settings import SettingsStore

__all__ = [
    "DEFAULT_THEME",
    "THEMES",
    "THEME_KEY",
    "apply_theme",
    "build_theme_menu",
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
