"""Window chrome: palette-derived tint on the menu bar and toolbar."""

from __future__ import annotations

from typing import Any

import pytest

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")


def _palette(window: str, mid: str) -> Any:
    from PySide6.QtGui import QColor, QPalette

    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor(window))
    palette.setColor(QPalette.ColorRole.Mid, QColor(mid))
    return palette


@pytest.mark.parametrize(
    ("window", "mid"),
    [("#f0f0f0", "#a0a0a0"), ("#2d2d2d", "#505050")],
    ids=["light", "dark"],
)
def test_tint_is_darker_than_the_window_and_line_is_mid(
    qapp: Any, window: str, mid: str
) -> None:
    from PySide6.QtGui import QColor

    from mcp_coder.hub.ui.chrome import chrome_colours

    del qapp
    tint, line = chrome_colours(_palette(window, mid))

    assert tint.lightness() < QColor(window).lightness()
    assert line.name() == mid


@pytest.mark.parametrize(
    ("window", "mid"),
    [("#f0f0f0", "#a0a0a0"), ("#2d2d2d", "#505050")],
    ids=["light", "dark"],
)
def test_stylesheets_carry_tint_and_line(
    hub_window: Any, window: str, mid: str
) -> None:
    from mcp_coder.hub.ui.chrome import apply_chrome, chrome_colours

    palette = _palette(window, mid)
    hub_window.setPalette(palette)
    apply_chrome(hub_window, hub_window.toolbar)
    tint, line = chrome_colours(hub_window.palette())

    menu_sheet = hub_window.menuBar().styleSheet()
    toolbar_sheet = hub_window.toolbar.styleSheet()
    assert tint.name() in menu_sheet
    assert tint.name() in toolbar_sheet
    assert f"border-bottom: 1px solid {line.name()}" in toolbar_sheet
    assert line.name() == mid


def test_window_applies_chrome_on_widgets_only(hub_window: Any) -> None:
    from mcp_coder.hub.ui.chrome import chrome_colours

    tint, line = chrome_colours(hub_window.palette())

    assert tint.name() in hub_window.menuBar().styleSheet()
    assert line.name() in hub_window.toolbar.styleSheet()
    assert hub_window.styleSheet() == ""
    assert hub_window.tree.styleSheet() == ""
    assert hub_window.tree.header().styleSheet() == ""
