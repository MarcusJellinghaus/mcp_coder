"""HubMainWindow chrome: toolbar, view modes, toggles, menus, docks, extensions."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.hub.core import actions as core_actions
from mcp_coder.hub.core import ui_registry, view_modes
from mcp_coder.hub.core.actions.base import Action, ActionContext
from mcp_coder.hub.core.engine_futures import resolved
from mcp_coder.hub.core.filters import Filters
from mcp_coder.hub.core.model import (
    HubSnapshot,
    RepoName,
    RepoState,
    RowView,
    ViewMode,
)
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.results import ActionResult, RefreshOutcome
from mcp_coder.hub.core.ui_registry import (
    LAUNCH_BOT_TOOLTIP,
    MenuEntry,
    ToolbarToggle,
)
from tests.hub.builders import make_snapshot
from tests.hub.fakes import FakeEngine

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")

FAKE_MODE = ViewMode("fake", "Fake", 20, "all", "next")
PROBE = ToolbarToggle("probe", "Probe", 40, "probe.enabled", tooltip="Probe tip")
LAUNCH = ToolbarToggle("interactive", "Interactive", 50, "launch.interactive")


def _run(ctx: ActionContext, row: RowView | None) -> ActionResult:
    del ctx, row
    return ActionResult(ok=True)


def _always(row: RowView | None, repo: RepoName | None, snap: HubSnapshot) -> bool:
    del row, repo, snap
    return True


def _patch_registries(monkeypatch: pytest.MonkeyPatch) -> list[tuple[Any, ...]]:
    """Add a fake toggle, menu entry, view mode, dock and extension.

    Returns:
        The calls the fake extension records: ``(window, bridge, app, engine,
        setting)``.
    """
    from PySide6.QtWidgets import QLabel

    from mcp_coder.hub.ui import extensions
    from mcp_coder.hub.ui.extensions import DockSpec, UiExtension

    monkeypatch.setattr(
        ui_registry, "TOOLBAR_TOGGLES", [*ui_registry.TOOLBAR_TOGGLES, PROBE, LAUNCH]
    )
    monkeypatch.setattr(
        ui_registry,
        "MENU_ENTRIES",
        [*ui_registry.MENU_ENTRIES, MenuEntry("Tools", "fake", "Fake", 5, "fake")],
    )
    monkeypatch.setattr(
        core_actions,
        "ACTIONS",
        [
            *core_actions.ACTIONS,
            Action("fake", "Fake", 99, "global", applies=_always, run=_run),
        ],
    )
    monkeypatch.setattr(view_modes, "VIEW_MODES", [*view_modes.VIEW_MODES, FAKE_MODE])

    def dock_factory(window: Any, bridge: Any) -> Any:
        del bridge
        return QLabel("fake dock", window)

    monkeypatch.setattr(
        extensions, "DOCKS", [DockSpec("fake", "Fake dock", 10, dock_factory)]
    )

    installed: list[tuple[Any, ...]] = []

    def install(window: Any, bridge: Any, app: Any, engine: Any) -> None:
        setting = engine.settings.get("probe.enabled", "unset")
        installed.append((window, bridge, app, engine, setting))

    monkeypatch.setattr(extensions, "UI_EXTENSIONS", [UiExtension("fake", install)])
    return installed


def test_registries_build_the_window_chrome(
    qtbot: Any,
    make_hub_window: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    from PySide6.QtWidgets import QApplication

    installed = _patch_registries(monkeypatch)
    settings_path = tmp_path / "chrome_hub.json"
    engine = FakeEngine(settings_path=settings_path)
    window = make_hub_window(engine)

    # View modes: listed in order, current is the saved (default Active) one.
    combo = window.view_mode_combo
    expected = sorted(view_modes.VIEW_MODES, key=lambda m: m.order)
    assert [combo.itemData(i) for i in range(combo.count())] == [m.id for m in expected]
    assert [combo.itemText(i) for i in range(combo.count())] == [
        m.label for m in expected
    ]
    assert combo.currentData() == "active"
    combo.setCurrentIndex(combo.findData("fake"))
    assert engine.view_modes_set == ["fake"]
    reopened = make_hub_window(FakeEngine(settings_path=settings_path))
    assert reopened.view_mode_combo.currentData() == "fake"

    # Toggles: filters go through set_filters; others write hub.json.
    show_bot = window.toggle_actions["show_bot"]
    assert show_bot.isChecked()
    show_bot.setChecked(False)
    assert engine.filters_set == [Filters(show_bot=False)]
    assert "show_favourites" not in window.toggle_actions
    pinned_group = window.pinned_group_action
    assert pinned_group in window.menu("View").actions()
    assert pinned_group.text() == "Pinned && starred group"
    assert pinned_group.isCheckable()
    assert pinned_group.isChecked()
    pinned_group.setChecked(False)
    assert engine.filters_set[-1] == Filters(show_bot=False, show_favourites=False)
    reopened = make_hub_window(FakeEngine(settings_path=settings_path))
    assert not reopened.pinned_group_action.isChecked()
    assert not reopened.toggle_actions["show_bot"].isChecked()
    probe = window.toggle_actions["probe"]
    assert not probe.isChecked()
    assert probe.toolTip() == "Probe tip"
    probe.setChecked(True)
    assert engine.settings.get("probe.enabled") is True

    # Menu entry: runs the global action through the window.
    tools = window.menu("Tools")
    assert window.menu("Tools") is tools
    entry = next(a for a in tools.actions() if a.text() == "Fake")
    entry.trigger()
    qtbot.waitUntil(lambda: ("fake", None, None) in engine.runner.calls, timeout=2000)

    # Dock: object name for restoreState, toggle entry in the View menu.
    dock = window.docks["fake"]
    assert dock.objectName() == "dock_fake"
    assert dock.widget().text() == "fake dock"
    assert dock.toggleViewAction() in window.menu("View").actions()

    # Extension: received the window, bridge, app and engine.
    first = installed[0]
    assert first[0] is window
    assert first[1] is window.bridge
    assert first[2] is QApplication.instance()
    assert first[3] is engine
    assert first[4] == "unset"


@pytest.mark.parametrize(
    ("options", "launch_enabled"),
    [(HubOptions(no_launch=True), False), (HubOptions(), True)],
)
def test_no_launch_disables_only_launch_toggles(
    make_hub_window: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
    options: HubOptions,
    launch_enabled: bool,
) -> None:
    from mcp_coder.hub.ui.base import locked_by_no_launch

    _patch_registries(monkeypatch)
    window = make_hub_window(options=options)
    keys = {toggle.id: toggle.key for toggle in ui_registry.TOOLBAR_TOGGLES}
    assert set(window.toggle_actions) == set(keys)
    locked = {i for i, key in keys.items() if locked_by_no_launch(key)}
    assert locked == {"launch_interactive", "launch_bot", LAUNCH.id}
    assert locked != set(keys)
    for toggle_id, action in window.toggle_actions.items():
        expected = launch_enabled or toggle_id not in locked
        assert action.isEnabled() is expected, toggle_id


def test_toggles_are_raised_push_buttons_in_labelled_groups(
    make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QLabel, QPushButton

    from mcp_coder.hub.core.settings import SettingsStore

    path = tmp_path / "buttons_hub.json"
    window = make_hub_window(FakeEngine(settings_path=path))

    for toggle_id, button in window.toggle_actions.items():
        assert isinstance(button, QPushButton), toggle_id
        assert button.isCheckable(), toggle_id
        assert button.focusPolicy() == Qt.FocusPolicy.NoFocus, toggle_id
        assert not button.isFlat(), toggle_id
        expected_kind = "switch" if toggle_id.startswith("launch_") else "filter"
        assert button.property("kind") == expected_kind, toggle_id

    toolbar = window.toolbar
    actions = toolbar.actions()
    labels: list[str] = []
    for index, action in enumerate(actions):
        widget = toolbar.widgetForAction(action)
        if isinstance(widget, QLabel):
            labels.append(widget.text())
            assert index > 0
            assert actions[index - 1].isSeparator(), widget.text()
    assert labels == ["PRs:", "Show:", "Automation:"]

    assert window.toggle_actions["show_bot"].text() == "✓ Bot"
    launch_bot = window.toggle_actions["launch_bot"]
    assert launch_bot.text() == "Launch bot: OFF"
    launch_bot.setChecked(True)
    assert launch_bot.text() == "Launch bot: ON"
    assert SettingsStore(path).get("launch.bot") is True


def test_show_button_text_follows_its_state_and_pinned_group_is_unchanged(
    make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    window = make_hub_window(FakeEngine(settings_path=tmp_path / "show_hub.json"))

    show_human = window.toggle_actions["show_human"]
    assert show_human.text() == "✓ Human"
    show_human.setChecked(False)
    assert show_human.text() == "✗ Human"

    pinned_group = window.pinned_group_action
    assert pinned_group.isCheckable()
    # No tooltip of its own: Qt's default is the text with "&&" unescaped.
    assert pinned_group.toolTip() == pinned_group.text().replace("&&", "&")


def test_help_legend_is_the_last_menu_and_shows_the_legend(
    make_hub_window: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_registries(monkeypatch)
    window = make_hub_window()
    parents: list[Any] = []

    def spy(parent: Any) -> None:
        parents.append(parent)

    monkeypatch.setattr("mcp_coder.hub.ui.window_chrome.show_legend_dialog", spy)

    last = window.menuBar().actions()[-1]
    assert last.text() == "Help"
    help_menu = last.menu()
    assert help_menu is window.menu("Help")
    entry = next(a for a in help_menu.actions() if a.text() == "Legend")
    entry.trigger()

    assert parents == [window]


def test_help_about_opens_the_about_dialog(
    make_hub_window: Callable[..., Any],
    qtbot: Any,
) -> None:
    from PySide6.QtWidgets import QApplication, QDialog, QPlainTextEdit, QPushButton

    window = make_hub_window()
    last = window.menuBar().actions()[-1]
    assert last.text() == "Help"
    help_menu = last.menu()
    assert [a.text() for a in help_menu.actions()] == [
        "Legend",
        "Copy diagnostics…",
        "About…",
    ]

    entry = next(a for a in help_menu.actions() if a.text() == "About…")
    entry.trigger()

    def about_dialog() -> Any:
        return next(
            (
                w
                for w in QApplication.topLevelWidgets()
                if isinstance(w, QDialog)
                and w.isVisible()
                and w.windowTitle() == "About mcp-coder hub"
            ),
            None,
        )

    qtbot.waitUntil(lambda: about_dialog() is not None, timeout=2000)
    dialog = about_dialog()
    try:
        text = dialog.findChild(QPlainTextEdit).toPlainText()
        assert text.startswith("Version\n")
        assert "\n\nEnvironment\n" in text
        buttons = [b.text() for b in dialog.findChildren(QPushButton)]
        assert "Copy" in buttons
    finally:
        dialog.close()


def _visible_dialog(title: str) -> Any:
    """Return the visible top-level dialog titled ``title``, else ``None``."""
    from PySide6.QtWidgets import QApplication, QDialog

    return next(
        (
            w
            for w in QApplication.topLevelWidgets()
            if isinstance(w, QDialog) and w.isVisible() and w.windowTitle() == title
        ),
        None,
    )


def _open_diagnostics(window: Any, qtbot: Any) -> Any:
    """Trigger Help → Copy diagnostics… and return the shown dialog."""
    help_menu = window.menu("Help")
    entry = next(a for a in help_menu.actions() if a.text() == "Copy diagnostics…")
    entry.trigger()
    qtbot.waitUntil(lambda: _visible_dialog("Diagnostics") is not None, timeout=2000)
    return _visible_dialog("Diagnostics")


def test_help_copy_diagnostics_shows_the_snapshot_text(
    make_hub_window: Callable[..., Any], qtbot: Any, tmp_path: Path
) -> None:
    from PySide6.QtWidgets import QPlainTextEdit, QPushButton

    from tests.hub.builders import make_row

    engine = FakeEngine(
        [make_snapshot(rows=[make_row()])], settings_path=tmp_path / "hub.json"
    )
    window = make_hub_window(engine)

    first = _open_diagnostics(window, qtbot)
    try:
        assert first.findChild(QPlainTextEdit).toPlainText() == "no snapshot yet"
        assert "Copy" in [b.text() for b in first.findChildren(QPushButton)]
    finally:
        first.close()
    qtbot.waitUntil(lambda: _visible_dialog("Diagnostics") is None, timeout=2000)

    engine.emit_next()
    qtbot.waitUntil(lambda: window.model.snapshot is not None, timeout=2000)
    second = _open_diagnostics(window, qtbot)
    try:
        text = second.findChild(QPlainTextEdit).toPlainText()
        assert text.startswith("# mcp-coder hub diagnostics")
        assert "log buffer unavailable" in text
    finally:
        second.close()


def test_help_copy_diagnostics_includes_the_redacted_log_tail(
    make_hub_window: Callable[..., Any], qtbot: Any, tmp_path: Path
) -> None:
    import logging

    from PySide6.QtWidgets import QPlainTextEdit

    from mcp_coder.hub.core.log_buffer import LOG_BUFFER_ID, RingBufferHandler

    handler = RingBufferHandler()
    handler.handle(
        logging.LogRecord(
            "mcp_coder.hub",
            logging.INFO,
            __file__,
            1,
            "diag probe api_token=PLANTED_SECRET_123",
            None,
            None,
        )
    )
    engine = FakeEngine([make_snapshot()], settings_path=tmp_path / "hub.json")
    engine.log_handlers[LOG_BUFFER_ID] = handler
    window = make_hub_window(engine)

    engine.emit_next()
    qtbot.waitUntil(lambda: window.model.snapshot is not None, timeout=2000)
    dialog = _open_diagnostics(window, qtbot)
    try:
        text = dialog.findChild(QPlainTextEdit).toPlainText()
        assert "diag probe" in text
        assert "PLANTED_SECRET_123" not in text
        assert "log buffer unavailable" not in text
    finally:
        dialog.close()


def test_add_favourite_menu_entry_has_its_shortcut(
    make_hub_window: Callable[..., Any],
) -> None:
    from PySide6.QtGui import QKeySequence

    window = make_hub_window()
    view = window.menu("View")
    entry = next(a for a in view.actions() if a.text() == "Star an issue…")
    assert entry.shortcut() == QKeySequence("Ctrl+Shift+F")
    refresh = next(a for a in view.actions() if a.text() == "Refresh")
    assert refresh is window.refresh_action
    assert refresh.shortcut() == QKeySequence("F5")
    full = next(a for a in view.actions() if a.text() == "Full refresh")
    assert full is window.full_refresh_action
    assert full.shortcut() == QKeySequence("Shift+F5")


def test_file_is_the_first_menu_and_view_starts_with_the_refresh_actions(
    make_hub_window: Callable[..., Any],
) -> None:
    from PySide6.QtGui import QKeySequence

    window = make_hub_window()
    menus = window.menuBar().actions()
    assert menus[0].text() == "File"
    assert menus[1].text() == "View"
    assert menus[-1].text() == "Help"
    exit_act = next(a for a in window.menu("File").actions() if a.text() == "Exit")
    assert exit_act.shortcut() == QKeySequence("Ctrl+Q")
    view = window.menu("View").actions()
    assert view[0] is window.refresh_action
    assert view[1] is window.full_refresh_action
    assert view[2].isSeparator()


def test_refresh_button_sits_at_the_right_end_of_the_toolbar(
    make_hub_window: Callable[..., Any],
) -> None:
    from PySide6.QtWidgets import QSizePolicy

    window = make_hub_window()
    toolbar = window.toolbar
    actions = toolbar.actions()
    assert actions[-1] is window.refresh_action
    spacer = toolbar.widgetForAction(actions[-2])
    assert spacer.sizePolicy().horizontalPolicy() == QSizePolicy.Policy.Expanding
    assert toolbar.widgetForAction(window.refresh_action).text() == "⟳"
    assert window.refresh_action.toolTip() == "Refresh all (F5)"


def _repos(*names: str) -> dict[RepoName, RepoState]:
    """Return the ``HubSnapshot.repos`` of the shown repos ``names``, in order."""
    return {RepoName(name): RepoState() for name in names}


def _menu_entries(window: Any) -> list[tuple[str, Any]]:
    """Emit ``aboutToShow`` on the New session menu; return ``(text, data)`` pairs."""
    menu = window.new_session_menu
    menu.aboutToShow.emit()
    return [(act.text(), act.data()) for act in menu.actions()]


def test_new_session_button_sits_before_the_spacer(
    make_hub_window: Callable[..., Any],
) -> None:
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QPushButton, QSizePolicy

    from mcp_coder.hub.ui.window_chrome import NEW_SESSION_TEXT

    window = make_hub_window()
    toolbar = window.toolbar
    actions = toolbar.actions()
    button = window.new_session_button
    assert isinstance(button, QPushButton)
    assert button.text() == NEW_SESSION_TEXT == "New session"
    assert button.menu() is window.new_session_menu
    assert button.focusPolicy() == Qt.FocusPolicy.NoFocus
    assert toolbar.widgetForAction(actions[-3]) is button
    assert actions[-4].isSeparator()
    spacer = toolbar.widgetForAction(actions[-2])
    assert spacer.sizePolicy().horizontalPolicy() == QSizePolicy.Policy.Expanding
    assert actions[-1] is window.refresh_action


def test_new_session_button_is_enabled_by_shown_repos(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    engine = FakeEngine(
        [make_snapshot(), make_snapshot(repos=_repos("a"))],
        settings_path=tmp_path / "hub.json",
    )
    window = make_hub_window(engine)
    button = window.new_session_button
    assert not button.isEnabled()

    engine.emit_next()
    qtbot.waitUntil(lambda: window.model.snapshot is not None, timeout=2000)
    assert not button.isEnabled()

    engine.emit_next()
    qtbot.waitUntil(button.isEnabled, timeout=2000)
    assert button.toolTip() == "Open a session without an issue in a shown repo"


def test_new_session_button_is_disabled_with_no_launch(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    from mcp_coder.hub.ui.window_chrome import NEW_SESSION_NO_LAUNCH_TIP

    engine = FakeEngine(
        [make_snapshot(repos=_repos("a"))], settings_path=tmp_path / "hub.json"
    )
    window = make_hub_window(engine, HubOptions(no_launch=True))
    engine.emit_next()
    qtbot.waitUntil(lambda: window.model.snapshot is not None, timeout=2000)

    button = window.new_session_button
    assert not button.isEnabled()
    assert button.toolTip() == NEW_SESSION_NO_LAUNCH_TIP
    assert NEW_SESSION_NO_LAUNCH_TIP == "New session: disabled (--no-launch)"


def test_new_session_menu_lists_the_shown_repos_of_the_last_snapshot(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    engine = FakeEngine(
        [make_snapshot(repos=_repos("b", "a")), make_snapshot(repos=_repos("c"))],
        settings_path=tmp_path / "hub.json",
    )
    window = make_hub_window(engine)
    assert not _menu_entries(window)

    first = engine.emit_next()
    qtbot.waitUntil(lambda: window.model.snapshot is first, timeout=2000)
    assert _menu_entries(window) == [("b", "b"), ("a", "a")]

    second = engine.emit_next()
    qtbot.waitUntil(lambda: window.model.snapshot is second, timeout=2000)
    assert _menu_entries(window) == [("c", "c")]


def test_new_session_entry_runs_open_repo_session(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    engine = FakeEngine(
        [make_snapshot(repos=_repos("a", "b"))], settings_path=tmp_path / "hub.json"
    )
    window = make_hub_window(engine)
    calls: list[tuple[Any, ...]] = []

    def record(*args: Any) -> None:
        calls.append(args)

    window.run_action = record
    snapshot = engine.emit_next()
    qtbot.waitUntil(lambda: window.model.snapshot is snapshot, timeout=2000)
    _menu_entries(window)
    entry = next(a for a in window.new_session_menu.actions() if a.text() == "b")
    entry.trigger()

    assert calls == [("open_repo_session", None, "b")]


def test_refresh_actions_route_to_engine_refresh(
    qtbot: Any,
    make_hub_window: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication

    engine = FakeEngine(settings_path=tmp_path / "hub.json")
    window = make_hub_window(engine)
    refresh = window.refresh_action

    refresh.trigger()
    assert engine.refreshes == [(None, False)]
    qtbot.waitUntil(refresh.isEnabled, timeout=2000)

    window.full_refresh_action.trigger()
    assert engine.refreshes[-1] == (None, True)
    qtbot.waitUntil(refresh.isEnabled, timeout=2000)

    monkeypatch.setattr(
        QApplication, "keyboardModifiers", lambda: Qt.KeyboardModifier.ShiftModifier
    )
    refresh.trigger()
    assert engine.refreshes[-1] == (None, True)
    assert len(engine.refreshes) == 3
    qtbot.waitUntil(refresh.isEnabled, timeout=2000)


def test_refresh_disables_actions_and_shows_busy_until_done(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    from concurrent.futures import Future

    engine = FakeEngine(settings_path=tmp_path / "hub.json")
    future: Future[RefreshOutcome] = Future()
    engine.refresh_future = future
    window = make_hub_window(engine)
    refresh, full = window.refresh_action, window.full_refresh_action
    footer = window.footer

    refresh.trigger()
    assert not refresh.isEnabled()
    assert not full.isEnabled()
    assert footer.busy.isVisibleTo(footer)
    assert footer.busy.text() == "refreshing…"

    future.set_result(RefreshOutcome.DONE)
    qtbot.waitUntil(
        lambda: (
            refresh.isEnabled()
            and full.isEnabled()
            and not footer.busy.isVisibleTo(footer)
        ),
        timeout=2000,
    )
    assert refresh.toolTip().startswith("Refresh all (F5) · last refresh ")


def test_paused_refresh_re_enables_the_actions(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    engine = FakeEngine(settings_path=tmp_path / "hub.json")
    engine.refresh_future = resolved(RefreshOutcome.PAUSED)
    window = make_hub_window(engine)
    refresh, full = window.refresh_action, window.full_refresh_action
    footer = window.footer

    refresh.trigger()
    qtbot.waitUntil(
        lambda: (
            refresh.isEnabled()
            and full.isEnabled()
            and not footer.busy.isVisibleTo(footer)
        ),
        timeout=2000,
    )


BOT_TOGGLE = ToolbarToggle(
    "launch_bot", "Launch bot", 40, "launch.bot", tooltip=LAUNCH_BOT_TOOLTIP
)


@pytest.mark.parametrize(
    ("repos", "expected"),
    [
        (None, LAUNCH_BOT_TOOLTIP),
        ((), f"{LAUNCH_BOT_TOOLTIP}\n\nLaunch bot: no repo enabled"),
        (
            (RepoName("a"), RepoName("b")),
            f"{LAUNCH_BOT_TOOLTIP}\n\nLaunch bot: a, b",
        ),
    ],
)
def test_launch_tooltip_appends_the_repo_set(
    repos: tuple[RepoName, ...] | None, expected: str
) -> None:
    from mcp_coder.hub.ui.window_chrome import launch_tooltip

    assert launch_tooltip(BOT_TOGGLE, repos) == expected


def test_launch_tooltip_without_base_tooltip() -> None:
    from mcp_coder.hub.ui.window_chrome import launch_tooltip

    assert launch_tooltip(LAUNCH, None) is None
    assert launch_tooltip(LAUNCH, (RepoName("a"),)) == "Interactive: a"


def test_snapshot_sets_launch_tooltips_only(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    snapshot = make_snapshot(launch_repos={"bot": (RepoName("a"),)})
    engine = FakeEngine([snapshot], settings_path=tmp_path / "hub.json")
    window = make_hub_window(engine)
    actions = window.toggle_actions
    before = {toggle_id: act.toolTip() for toggle_id, act in actions.items()}
    expected = f"{LAUNCH_BOT_TOOLTIP}\n\nLaunch bot: a"

    engine.emit_next()
    qtbot.waitUntil(lambda: actions["launch_bot"].toolTip() == expected, timeout=2000)
    for toggle_id in ("show_bot", "show_human", "show_unassigned"):
        assert actions[toggle_id].toolTip() == before[toggle_id]
    interactive = actions["launch_interactive"]
    assert interactive.toolTip() == before["launch_interactive"]

    # A repeated snapshot leaves the tooltip alone.
    calls: list[str] = []
    bot_action = actions["launch_bot"]
    original = bot_action.setToolTip

    def set_tool_tip(text: str) -> None:
        calls.append(text)
        original(text)

    bot_action.setToolTip = set_tool_tip
    window.update_launch_tooltips(snapshot)
    assert not calls

    # The toggle off again: back to the base tooltip.
    window.update_launch_tooltips(make_snapshot())
    assert calls == [LAUNCH_BOT_TOOLTIP]
    assert bot_action.toolTip() == LAUNCH_BOT_TOOLTIP
