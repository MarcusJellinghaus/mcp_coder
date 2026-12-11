"""Tests for ``hub.ui.theme``: theme resolution and the ``apply_theme`` seam."""

from __future__ import annotations

from typing import Any

import pytest

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")


class _FakeStyleHints:
    """Records ``setColorScheme`` calls."""

    def __init__(self) -> None:
        self.schemes: list[Any] = []

    def setColorScheme(self, scheme: Any) -> None:
        self.schemes.append(scheme)


class _FakeApp:
    """Records ``setStyle`` calls; ``styleHints`` returns a recorder."""

    def __init__(self) -> None:
        self.styles: list[Any] = []
        self.hints = _FakeStyleHints()

    def setStyle(self, style: Any) -> None:
        self.styles.append(style)

    def styleHints(self) -> _FakeStyleHints:
        return self.hints


@pytest.mark.parametrize("name", ["light", "dark", "system"])
def test_resolve_theme_returns_known_names(name: str) -> None:
    from mcp_coder.hub.ui.theme import resolve_theme

    assert resolve_theme(name) == name


@pytest.mark.parametrize("saved", [None, "blue", 3])
def test_resolve_theme_falls_back_to_system(saved: object) -> None:
    from mcp_coder.hub.ui.theme import resolve_theme

    assert resolve_theme(saved) == "system"


@pytest.mark.parametrize(
    ("name", "scheme_name"),
    [("system", "Unknown"), ("light", "Light"), ("dark", "Dark")],
)
def test_apply_theme_sets_fusion_and_colour_scheme(name: str, scheme_name: str) -> None:
    from PySide6.QtCore import Qt

    from mcp_coder.hub.ui.theme import apply_theme

    app = _FakeApp()

    apply_theme(app, name)  # type: ignore[arg-type]

    assert app.styles == ["Fusion"]
    assert app.hints.schemes == [getattr(Qt.ColorScheme, scheme_name)]
