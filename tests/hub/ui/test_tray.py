"""Tray extension: icon, attention count, menu and close-to-tray."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.hub.core.model import Attention, HubSnapshot, RowView
from mcp_coder.hub.core.settings import Settings
from tests.hub.conftest import DEFAULT_REPO, FakeEngine, make_row, make_snapshot

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")


def _row(number: int, attention: Attention, *, context: bool = False) -> RowView:
    return make_row(
        key=(DEFAULT_REPO, number),
        title=f"Issue {number}",
        url=f"https://github.com/{DEFAULT_REPO}/issues/{number}",
        attention=attention,
        context=context,
    )


def _window(
    make_hub_window: Callable[..., Any], path: Path, *snapshots: HubSnapshot
) -> tuple[Any, FakeEngine]:
    engine = FakeEngine(list(snapshots), settings_path=path)
    return make_hub_window(engine), engine


def _hub_tray(window: Any) -> Any:
    from mcp_coder.hub.ui.tray import HubTray

    found = window.findChild(HubTray)
    assert isinstance(found, HubTray)
    return found


def _tooltip(count: int) -> str:
    from mcp_coder.hub.ui.tray import tooltip_text

    return tooltip_text(count)


def test_without_tray_there_is_no_icon_and_close_closes(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    window, _engine = _window(make_hub_window, tmp_path / "hub.json")
    hub_tray = _hub_tray(window)
    assert hub_tray.icon is None
    assert hub_tray.close_to_tray_action is None
    assert not window.close_hooks

    window.show()
    qtbot.waitExposed(window)
    assert window.close() is True
    assert not window.isVisible()


def test_fake_tray_icon_is_created_and_shown(
    fake_tray: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    window, _engine = _window(make_hub_window, tmp_path / "hub.json")
    assert len(fake_tray.instances) == 1
    icon = fake_tray.instances[0]
    assert _hub_tray(window).icon is icon
    assert icon.visible
    assert icon.tooltips == [_tooltip(0)]
    assert icon.menu is not None


def test_menu_lists_show_close_to_tray_and_quit(
    fake_tray: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    window, _engine = _window(make_hub_window, tmp_path / "hub.json")
    hub_tray = _hub_tray(window)
    menu = fake_tray.instances[0].menu
    texts = [act.text() for act in menu.actions() if not act.isSeparator()]
    assert texts == ["Show", "Close to tray", "Quit"]
    assert hub_tray.quit_action is not None
    assert hub_tray.quit_action.text() == "Quit"
    assert hub_tray.close_to_tray_action is not None
    assert hub_tray.close_to_tray_action.isCheckable()


def test_count_follows_snapshots(
    qtbot: Any, fake_tray: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    window, engine = _window(
        make_hub_window,
        tmp_path / "hub.json",
        make_snapshot(rows=(_row(1, Attention.NONE), _row(2, Attention.YELLOW))),
        make_snapshot(rows=(_row(1, Attention.RED), _row(2, Attention.DARK_RED))),
        make_snapshot(
            rows=(_row(1, Attention.RED), _row(2, Attention.RED, context=True))
        ),
    )
    icon = fake_tray.instances[0]
    for count in (0, 2, 1):
        engine.emit_next()
        qtbot.waitUntil(lambda: window.model.snapshot is engine.snapshot, timeout=2000)
        qtbot.waitUntil(lambda c=count: icon.tooltips[-1] == _tooltip(c), timeout=2000)
    assert len(icon.icons) == 4


@pytest.mark.parametrize("count", [0, 5, 150])
@pytest.mark.parametrize("level", list(Attention))
def test_paint_icon_is_not_null(qapp: Any, level: Attention, count: int) -> None:
    from mcp_coder.hub.ui.tray import paint_icon

    assert qapp is not None
    assert not paint_icon(level, count).isNull()


def test_tooltip_text() -> None:
    from mcp_coder.hub.ui.tray import TOOLTIP_MAX

    assert _tooltip(0) == "mcp-coder hub: no issue needs attention"
    assert _tooltip(1) == "mcp-coder hub: 1 issue needs attention"
    assert _tooltip(3) == "mcp-coder hub: 3 issues need attention"
    assert len(_tooltip(10**200)) <= TOOLTIP_MAX


def test_tray_click_shows_hidden_window(
    qtbot: Any, fake_tray: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    from PySide6.QtWidgets import QSystemTrayIcon

    window, _engine = _window(make_hub_window, tmp_path / "hub.json")
    assert not window.isVisible()
    fake_tray.instances[0].activated.emit(QSystemTrayIcon.ActivationReason.Trigger)
    qtbot.waitUntil(window.isVisible, timeout=2000)


def test_context_click_does_not_show_window(
    fake_tray: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    from PySide6.QtWidgets import QSystemTrayIcon

    window, _engine = _window(make_hub_window, tmp_path / "hub.json")
    fake_tray.instances[0].activated.emit(QSystemTrayIcon.ActivationReason.Context)
    assert not window.isVisible()


def test_close_to_tray_is_on_by_default(
    qtbot: Any,
    qapp: Any,
    fake_tray: Any,
    make_hub_window: Callable[..., Any],
    tmp_path: Path,
) -> None:
    window, _engine = _window(make_hub_window, tmp_path / "hub.json")
    assert fake_tray.instances
    window.show()
    qtbot.waitExposed(window)
    assert window.close() is False
    assert not window.isVisible()
    assert qapp.quitOnLastWindowClosed() is False


def test_unchecking_close_to_tray_is_saved_and_close_closes(
    qtbot: Any,
    qapp: Any,
    fake_tray: Any,
    make_hub_window: Callable[..., Any],
    tmp_path: Path,
) -> None:
    path = tmp_path / "hub.json"
    window, _engine = _window(make_hub_window, path)
    assert fake_tray.instances
    action = _hub_tray(window).close_to_tray_action
    assert action is not None and action.isChecked()

    action.setChecked(False)
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["tray"]["close_to_tray"] is False
    assert qapp.quitOnLastWindowClosed() is True

    window.show()
    qtbot.waitExposed(window)
    assert window.close() is True
    assert not window.isVisible()


def test_new_window_starts_with_saved_close_to_tray(
    fake_tray: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    path = tmp_path / "hub.json"
    first, _engine = _window(make_hub_window, path)
    first_action = _hub_tray(first).close_to_tray_action
    assert first_action is not None
    first_action.setChecked(False)

    second, _engine2 = _window(make_hub_window, path)
    assert len(fake_tray.instances) == 2
    second_action = _hub_tray(second).close_to_tray_action
    assert second_action is not None
    assert not second_action.isChecked()


def test_close_to_tray_defaults_to_true() -> None:
    assert Settings({}).get("tray.close_to_tray") is True


def test_tray_extension_is_registered() -> None:
    from mcp_coder.hub.ui import extensions

    assert "tray" in [e.id for e in extensions.UI_EXTENSIONS]
