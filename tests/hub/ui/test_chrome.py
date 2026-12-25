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
def test_tint_differs_from_the_window_and_line_is_mid(
    qapp: Any, window: str, mid: str
) -> None:
    """Light: the tint is darker than the window; dark: lighter."""
    from PySide6.QtGui import QColor

    from mcp_coder.hub.ui.chrome import chrome_colours

    del qapp
    tint, line = chrome_colours(_palette(window, mid))

    lightness = QColor(window).lightness()
    if lightness < 128:
        assert tint.lightness() > lightness
    else:
        assert tint.lightness() < lightness
    assert line.name() == mid


def test_dark_tint_is_a_visible_step_on_a_near_black_window(qapp: Any) -> None:
    from PySide6.QtGui import QColor

    from mcp_coder.hub.ui.chrome import chrome_colours

    del qapp
    tint, _line = chrome_colours(_palette("#1e1e1e", "#505050"))

    assert abs(tint.lightness() - QColor("#1e1e1e").lightness()) >= 15


def test_light_tint_is_the_window_darkened(qapp: Any) -> None:
    from PySide6.QtGui import QColor

    from mcp_coder.hub.ui.chrome import chrome_colours

    del qapp
    tint, _line = chrome_colours(_palette("#f0f0f0", "#a0a0a0"))

    assert tint == QColor("#f0f0f0").darker(106)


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


@pytest.mark.parametrize(
    ("window", "switch_colours_name"),
    [("#f0f0f0", "SWITCH_COLOURS"), ("#2d2d2d", "DARK_SWITCH_COLOURS")],
    ids=["light", "dark"],
)
def test_toggle_colours_follow_the_palette(
    qapp: Any, window: str, switch_colours_name: str
) -> None:
    from PySide6.QtGui import QPalette

    from mcp_coder.hub.ui import chrome

    del qapp
    palette = _palette(window, "#808080")
    fill, text, switch_fill, switch_text = chrome.toggle_colours(palette)

    expected_fill, expected_text = getattr(chrome, switch_colours_name)
    mid = palette.color(QPalette.ColorRole.Mid)
    assert fill == mid
    assert text == chrome.readable_text(mid)
    assert switch_fill.name() == expected_fill
    assert switch_text.name() == expected_text


@pytest.mark.parametrize(
    ("background", "expected"),
    [("#f0f0f0", "#000000"), ("#2d2d2d", "#ffffff")],
    ids=["light", "dark"],
)
def test_readable_text(qapp: Any, background: str, expected: str) -> None:
    from PySide6.QtGui import QColor

    from mcp_coder.hub.ui.chrome import readable_text

    del qapp
    assert readable_text(QColor(background)).name() == expected


def _misleading_palette(window: str, button: str, mid: str, button_text: str) -> Any:
    """A palette whose ``ButtonText`` is unreadable on its ``Button``."""
    from PySide6.QtGui import QColor, QPalette

    palette = _palette(window, mid)
    palette.setColor(QPalette.ColorRole.Button, QColor(button))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor(button_text))
    return palette


@pytest.mark.parametrize(
    ("window", "button", "mid", "button_text"),
    [
        ("#f0f0f0", "#e0e0e0", "#a0a0a0", "#ffffff"),
        ("#2d2d2d", "#3a3a3a", "#505050", "#000000"),
    ],
    ids=["light", "dark"],
)
def test_enabled_button_text_is_readable_pressed_and_unpressed(
    hub_window: Any, window: str, button: str, mid: str, button_text: str
) -> None:
    """The text colour comes from the background, not from ``ButtonText``."""
    from PySide6.QtGui import QColor

    from mcp_coder.hub.ui.chrome import apply_chrome, readable_text

    hub_window.setPalette(_misleading_palette(window, button, mid, button_text))
    apply_chrome(hub_window, hub_window.toolbar)

    sheet = hub_window.toolbar.styleSheet()
    unpressed = readable_text(QColor(button))
    pressed = readable_text(QColor(mid))
    assert f"QToolBar QPushButton:enabled {{ color: {unpressed.name()}; }}" in sheet
    assert (
        f"QToolBar QPushButton:checked:enabled {{ color: {pressed.name()}; }}" in sheet
    )
    assert unpressed.name() != button_text
    assert abs(unpressed.lightness() - QColor(button).lightness()) >= 100
    assert abs(pressed.lightness() - QColor(mid).lightness()) >= 100


def test_switch_rule_comes_after_the_checked_enabled_rule(hub_window: Any) -> None:
    from mcp_coder.hub.ui.chrome import apply_chrome

    hub_window.setPalette(_palette("#2d2d2d", "#505050"))
    apply_chrome(hub_window, hub_window.toolbar)

    sheet = hub_window.toolbar.styleSheet()
    enabled = sheet.index("QPushButton:enabled {")
    checked = sheet.index("QPushButton:checked {")
    checked_enabled = sheet.index("QPushButton:checked:enabled {")
    switch = sheet.index('QPushButton[kind="switch"]:checked {')
    assert enabled < checked < checked_enabled < switch


@pytest.mark.parametrize("window", ["#f0f0f0", "#2d2d2d"], ids=["light", "dark"])
def test_toolbar_stylesheet_carries_the_checked_rules(
    hub_window: Any, window: str
) -> None:
    from mcp_coder.hub.ui.chrome import apply_chrome, toggle_colours

    hub_window.setPalette(_palette(window, "#808080"))
    apply_chrome(hub_window, hub_window.toolbar)
    fill, _text, switch_fill, _switch_text = toggle_colours(hub_window.palette())

    sheet = hub_window.toolbar.styleSheet()
    assert f"QPushButton:checked {{ background-color: {fill.name()}" in sheet
    assert (
        f'QPushButton[kind="switch"]:checked {{ background-color: '
        f"{switch_fill.name()}" in sheet
    )
    assert hub_window.styleSheet() == ""


def test_toolbar_separator_rule_uses_the_line_colour(hub_window: Any) -> None:
    from mcp_coder.hub.ui.chrome import apply_chrome, chrome_colours

    hub_window.setPalette(_palette("#f0f0f0", "#a0a0a0"))
    apply_chrome(hub_window, hub_window.toolbar)
    _tint, line = chrome_colours(hub_window.palette())

    sheet = hub_window.toolbar.styleSheet()
    assert (
        f"QToolBar::separator {{ width: 1px; background: {line.name()}; "
        "margin: 0 10px; }" in sheet
    )


def test_refresh_button_is_one_and_a_half_times_the_app_font(
    hub_window: Any,
) -> None:
    """The size follows the application font: re-applying or zooming keeps it."""
    from PySide6.QtWidgets import QApplication

    from mcp_coder.hub.ui.chrome import REFRESH_BUTTON_NAME, apply_chrome

    button = hub_window.toolbar.widgetForAction(hub_window.refresh_action)
    expected = QApplication.font().pointSizeF() * 1.5

    assert button.objectName() == REFRESH_BUTTON_NAME
    button.ensurePolished()
    assert button.font().pointSizeF() == pytest.approx(expected)

    apply_chrome(hub_window, hub_window.toolbar)
    button.ensurePolished()
    assert button.font().pointSizeF() == pytest.approx(expected)

    hub_window.set_zoom(2.0)
    button.ensurePolished()
    assert button.font().pointSizeF() == pytest.approx(expected)
