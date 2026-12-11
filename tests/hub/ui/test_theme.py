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


def _theme_menu(window: Any) -> Any:
    view = window.menu("View")
    entry = next(a for a in view.actions() if a.text() == "Theme")
    return entry.menu()


def _theme_action(window: Any, label: str) -> Any:
    return next(a for a in _theme_menu(window).actions() if a.text() == label)


def _record_apply(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    from mcp_coder.hub.ui import theme

    applied: list[str] = []
    monkeypatch.setattr(theme, "apply_theme", lambda _app, name: applied.append(name))
    return applied


def test_theme_menu_lists_exclusive_checkable_themes(hub_window: Any) -> None:
    actions = _theme_menu(hub_window).actions()

    assert [a.text() for a in actions] == ["System", "Light", "Dark"]
    assert all(a.isCheckable() for a in actions)
    group = actions[0].actionGroup()
    assert group is not None and group.isExclusive()
    assert all(a.actionGroup() is group for a in actions)


@pytest.mark.parametrize(
    ("saved", "checked"),
    [(None, "System"), ("dark", "Dark"), ("light", "Light"), ("blue", "System")],
)
def test_theme_menu_checks_the_saved_theme(
    make_hub_window: Any, tmp_path: Any, saved: str | None, checked: str
) -> None:
    from tests.hub.conftest import FakeEngine

    engine = FakeEngine(settings_path=tmp_path / "theme_hub.json")
    if saved is not None:
        engine.settings.update("ui.theme", lambda _old: saved, notify=False)

    window = make_hub_window(engine)

    marked = [a.text() for a in _theme_menu(window).actions() if a.isChecked()]
    assert marked == [checked]


def test_choosing_dark_applies_and_saves_without_notify(
    make_hub_window: Any, tmp_path: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.hub.conftest import FakeEngine

    applied = _record_apply(monkeypatch)
    engine = FakeEngine(settings_path=tmp_path / "theme_hub.json")
    changes: list[tuple[Any, ...]] = []
    engine.settings.set_on_change(lambda *change: changes.append(change))
    window = make_hub_window(engine)

    _theme_action(window, "Dark").trigger()

    assert applied == ["dark"]
    assert engine.settings.get("ui.theme") == "dark"
    assert _theme_action(window, "Dark").isChecked()
    assert not _theme_action(window, "System").isChecked()
    assert not changes


def _window_palette(window: str) -> Any:
    from PySide6.QtGui import QColor, QPalette

    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor(window))
    return palette


@pytest.mark.parametrize(
    ("window", "dark"), [("#f0f0f0", False), ("#2d2d2d", True)], ids=["light", "dark"]
)
def test_is_dark_reads_the_window_lightness(qapp: Any, window: str, dark: bool) -> None:
    from mcp_coder.hub.ui.theme import is_dark

    del qapp
    assert is_dark(_window_palette(window)) is dark


def test_every_light_background_has_a_dark_entry(qapp: Any) -> None:
    from PySide6.QtGui import QColor

    from mcp_coder.hub.core.columns.jenkins import (
        FAILED_BG,
        RUNNING_BG,
        SUCCESS_BG,
        WAITING_BG,
    )
    from mcp_coder.hub.ui.theme import DARK_BACKGROUNDS
    from mcp_coder.hub.ui.tree_model import ATTENTION_COLOURS

    del qapp
    for colour in ATTENTION_COLOURS.values():
        assert colour.name() in DARK_BACKGROUNDS
    for hex_colour in (WAITING_BG, RUNNING_BG, SUCCESS_BG, FAILED_BG):
        assert hex_colour.lower() in DARK_BACKGROUNDS
    for dark in DARK_BACKGROUNDS.values():
        assert QColor(dark).lightness() < 128, dark


def test_background_maps_only_in_dark(qapp: Any) -> None:
    from PySide6.QtGui import QColor

    from mcp_coder.hub.ui.theme import DARK_BACKGROUNDS, background

    del qapp
    colour = QColor("#f9c9c9")
    assert background(colour, False) == colour
    assert background(colour, True) == QColor(DARK_BACKGROUNDS["#f9c9c9"])
    unmapped = QColor("#123456")
    assert background(unmapped, True) == unmapped


def test_dark_attention_levels_stay_distinct(qapp: Any) -> None:
    from mcp_coder.hub.ui.theme import background
    from mcp_coder.hub.ui.tree_model import ATTENTION_COLOURS

    del qapp
    dark = {background(c, True).name() for c in ATTENTION_COLOURS.values()}
    assert len(dark) == len(ATTENTION_COLOURS)


@pytest.mark.parametrize(
    "jenkins_bg", ["FAILED_BG", "RUNNING_BG", "SUCCESS_BG", "WAITING_BG"]
)
def test_dark_jenkins_backgrounds_differ_from_attention_tints(
    qapp: Any, jenkins_bg: str
) -> None:
    from PySide6.QtGui import QColor

    from mcp_coder.hub.core.columns import jenkins
    from mcp_coder.hub.ui.theme import background
    from mcp_coder.hub.ui.tree_model import ATTENTION_COLOURS

    del qapp
    cell = background(QColor(getattr(jenkins, jenkins_bg)), True).name()
    tints = {background(c, True).name() for c in ATTENTION_COLOURS.values()}
    assert cell not in tints
