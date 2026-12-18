"""Tests for hub.core.ui_registry: toolbar toggles, menu entries, ``apply_toggle``."""

from __future__ import annotations

import pytest

from mcp_coder.hub.core import ui_registry
from mcp_coder.hub.core.filters import Filters
from mcp_coder.hub.core.ui_registry import (
    LAUNCH_BOT_TOOLTIP,
    MENU_ENTRIES,
    TOOLBAR_TOGGLES,
    MenuEntry,
    ToolbarToggle,
    apply_toggle,
    toggle_text,
)
from tests.hub.fakes import (
    EngineFactory,
    FakeEngine,
    FakeSource,
    SnapshotRecorder,
    wait_for,
)


def test_toolbar_toggles_registered() -> None:
    assert [
        (t.id, t.label, t.order, t.key, t.kind, t.group) for t in TOOLBAR_TOGGLES
    ] == [
        ("show_bot", "Bot", 10, "filters.show_bot", "filter", "Show"),
        ("show_human", "Human", 20, "filters.show_human", "filter", "Show"),
        (
            "show_unassigned",
            "Unassigned",
            30,
            "filters.show_unassigned",
            "filter",
            "Show",
        ),
        (
            "launch_interactive",
            "Launch interactive",
            35,
            "launch.interactive",
            "switch",
            "Automation",
        ),
        ("launch_bot", "Launch bot", 40, "launch.bot", "switch", "Automation"),
    ]
    tooltips = {t.id: t.tooltip for t in TOOLBAR_TOGGLES}
    assert tooltips["launch_bot"] == LAUNCH_BOT_TOOLTIP


def test_show_toggles_explain_what_off_does() -> None:
    tooltips = {t.id: t.tooltip or "" for t in TOOLBAR_TOGGLES}
    for toggle_id in ("show_bot", "show_human", "show_unassigned"):
        assert "Off hides them" in tooltips[toggle_id], toggle_id
    for toggle_id in ("show_bot", "show_human", "show_unassigned"):
        assert "Pinned & starred group" in tooltips[toggle_id], toggle_id


def test_launch_bot_tooltip_names_the_scheduled_job_caveat() -> None:
    assert "mcp-coder coordinator --all" in LAUNCH_BOT_TOOLTIP
    assert "turning a repo off here doesn't stop it" in LAUNCH_BOT_TOOLTIP


def test_launch_bot_toggle_writes_through_settings(
    engine_factory: EngineFactory,
) -> None:
    engine = engine_factory()
    toggle = next(t for t in TOOLBAR_TOGGLES if t.id == "launch_bot")
    assert engine.settings.get("launch.bot") is False
    assert apply_toggle(engine, toggle, True) is None
    assert engine.settings.get("launch.bot") is True


def test_menu_entries_registered() -> None:
    entries = [(e.menu, e.id, e.label, e.order, e.action_id) for e in MENU_ENTRIES]
    assert entries == [
        ("View", "clear_merged", "Clear merged rows", 30, "clear_merged"),
        ("View", "add_favourite", "Star an issue…", 40, "add_favourite_dialog"),
        ("View", "extra_labels", "Label groups…", 45, "extra_labels_dialog"),
        (
            "View",
            "security_alerts",
            "Security alerts…",
            47,
            "security_alerts_dialog",
        ),
        ("Settings", "repos", "Repos…", 10, "repos"),
        ("Settings", "open_config", "Open config", 20, "open_config"),
        ("Settings", "run_verify", "Run verify", 30, "run_verify"),
    ]
    shortcuts = {e.id: e.shortcut for e in MENU_ENTRIES}
    assert shortcuts.pop("add_favourite") == "Ctrl+Shift+F"
    assert all(shortcut is None for shortcut in shortcuts.values())


def test_toggle_with_and_without_tooltip() -> None:
    plain = ToolbarToggle("a", "A", 1, "x.a")
    tipped = ToolbarToggle("b", "B", 2, "x.b", tooltip="explains b")
    assert plain.tooltip is None
    assert tipped.tooltip == "explains b"
    assert plain.kind == "filter"
    assert plain.group is None


FILTER = ToolbarToggle("f", "Bot", 1, "filters.show_bot", kind="filter")
SWITCH = ToolbarToggle("s", "Launch bot", 2, "launch.bot", kind="switch")


@pytest.mark.parametrize(
    ("toggle", "checked", "no_launch", "expected"),
    [
        (FILTER, True, False, "✓ Bot"),
        (FILTER, False, False, "✗ Bot"),
        (SWITCH, True, False, "Launch bot: ON"),
        (SWITCH, False, False, "Launch bot: OFF"),
        (SWITCH, True, True, "Launch bot: OFF (--no-launch)"),
        (SWITCH, False, True, "Launch bot: OFF (--no-launch)"),
    ],
)
def test_toggle_text(
    toggle: ToolbarToggle, checked: bool, no_launch: bool, expected: str
) -> None:
    assert toggle_text(toggle, checked, no_launch) == expected


def test_filter_toggle_republishes_without_a_poll(
    engine_factory: EngineFactory,
) -> None:
    src = FakeSource()
    recorder = SnapshotRecorder()
    engine = engine_factory(sources=[src], on_snapshot=recorder)
    engine.start()
    wait_for(lambda: src.polls == 1 and len(recorder.snapshots) >= 2)
    published = len(recorder.snapshots)
    future = apply_toggle(engine, TOOLBAR_TOGGLES[0], False)
    assert future is not None
    future.result(5)
    assert engine.settings.get("filters.show_bot") is False
    assert engine.settings.get("filters.show_human") is True
    assert len(recorder.snapshots) == published + 1
    assert src.polls == 1


def test_filter_toggle_on_fake_engine(fake_engine: FakeEngine) -> None:
    future = apply_toggle(fake_engine, TOOLBAR_TOGGLES[1], False)
    assert future is not None
    future.result(5)
    assert fake_engine.filters_set == [Filters(show_human=False)]
    assert fake_engine.settings.get("filters.show_human") is False


def test_other_toggle_writes_through_settings(engine_factory: EngineFactory) -> None:
    engine = engine_factory()
    toggle = ToolbarToggle("probe", "Probe", 99, "probe.enabled", tooltip="tip")
    assert apply_toggle(engine, toggle, True) is None
    assert engine.settings.get("probe.enabled") is True


def test_fake_toggle_and_menu_entry_are_listed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    toggle = ToolbarToggle("probe", "Probe", 99, "probe.enabled")
    entry = MenuEntry("Tools", "probe", "Probe", 99, "probe")
    monkeypatch.setattr(
        ui_registry, "TOOLBAR_TOGGLES", [*ui_registry.TOOLBAR_TOGGLES, toggle]
    )
    monkeypatch.setattr(ui_registry, "MENU_ENTRIES", [*ui_registry.MENU_ENTRIES, entry])
    assert ui_registry.TOOLBAR_TOGGLES[-1] is toggle
    assert ui_registry.MENU_ENTRIES[-1] is entry
    assert len(ui_registry.TOOLBAR_TOGGLES) == 6
