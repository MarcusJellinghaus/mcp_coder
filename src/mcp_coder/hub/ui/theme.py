"""Hub theme: the ``ui.theme`` choice and how it is applied to the application.

The hub always runs the Fusion style; the theme only picks the colour scheme
(``system`` follows the OS live). ``apply_theme`` is the one place that
changes the application's style and scheme, so tests replace it with a spy
instead of changing the shared ``QApplication``.

Imports nothing from other ``hub.ui`` modules, so any of them can import it.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

__all__ = ["DEFAULT_THEME", "THEMES", "THEME_KEY", "apply_theme", "resolve_theme"]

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
