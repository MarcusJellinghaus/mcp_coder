"""Tray extension: icon, attention count, menu and close-to-tray."""

from __future__ import annotations

import dataclasses
import json
import logging
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.hub.core.model import (
    Attention,
    HubSnapshot,
    RowView,
    SourceState,
    ViewMode,
)
from mcp_coder.hub.core.notify import Notification, format_notification
from mcp_coder.hub.core.settings import Settings
from tests.hub.builders import DEFAULT_REPO, NOW, make_row, make_snapshot
from tests.hub.fakes import FakeEngine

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


def _tooltip(issues: int, prs: int = 0, reasons: tuple[str, ...] = ()) -> str:
    from mcp_coder.hub.ui.tray import tooltip_text

    return tooltip_text(issues, prs, reasons)


def test_without_tray_there_is_no_icon_and_close_closes(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    window, _engine = _window(make_hub_window, tmp_path / "hub.json")
    hub_tray = _hub_tray(window)
    assert hub_tray.icon is None
    assert hub_tray.close_to_tray_action is None
    assert not window.close_hooks
    file_texts = [act.text() for act in window.menu("File").actions()]
    assert "Close to tray" not in file_texts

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


def test_paint_icon_holds_the_tray_sizes(qapp: Any) -> None:
    from mcp_coder.hub.ui.icon import TRAY_SIZES
    from mcp_coder.hub.ui.tray import paint_icon

    assert qapp is not None
    sizes = [
        (s.width(), s.height()) for s in paint_icon(Attention.RED, 3).availableSizes()
    ]
    assert sorted(sizes) == [(s, s) for s in TRAY_SIZES]


@pytest.mark.parametrize(
    ("issues", "prs", "text"),
    [
        (0, 0, "nothing needs attention"),
        (1, 0, "1 issue needs attention"),
        (3, 0, "3 issues need attention"),
        (0, 1, "1 PR needs attention"),
        (0, 10, "10 PRs need attention"),
        (1, 1, "1 issue, 1 PR need attention"),
        (3, 10, "3 issues, 10 PRs need attention"),
    ],
)
def test_attention_text(issues: int, prs: int, text: str) -> None:
    from mcp_coder.hub.ui.tray import attention_text

    assert attention_text(issues, prs) == text


def test_tooltip_text() -> None:
    from mcp_coder.hub.ui.tray import TOOLTIP_MAX

    assert _tooltip(0) == "mcp-coder hub: nothing needs attention"
    assert _tooltip(1) == "mcp-coder hub: 1 issue needs attention"
    assert _tooltip(3, 10) == "mcp-coder hub: 3 issues, 10 PRs need attention"
    assert len(_tooltip(10**200, 10**200)) <= TOOLTIP_MAX


def test_tooltip_text_lists_reasons_that_fit() -> None:
    from mcp_coder.hub.ui.tray import TOOLTIP_MAX

    text = _tooltip(1, 2, ("CI failed", "x" * 200, "stale PR"))
    assert text.startswith("mcp-coder hub: ")
    assert len(text) <= TOOLTIP_MAX
    assert text.split("\n") == [
        "mcp-coder hub: 1 issue, 2 PRs need attention",
        "CI failed",
    ]

    many = _tooltip(5, 0, tuple(f"reason number {n}" for n in range(20)))
    assert len(many) <= TOOLTIP_MAX
    assert many.split("\n")[1] == "reason number 0"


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


def test_file_menu_holds_the_tray_close_to_tray_action(
    qapp: Any,
    fake_tray: Any,
    make_hub_window: Callable[..., Any],
    tmp_path: Path,
) -> None:
    path = tmp_path / "hub.json"
    window, _engine = _window(make_hub_window, path)
    action = _hub_tray(window).close_to_tray_action
    assert action is not None
    file_actions = window.menu("File").actions()
    assert [a.isSeparator() for a in file_actions] == [False, True, False]
    assert file_actions[0] is action
    assert file_actions[2] is window.exit_action
    assert action in fake_tray.instances[0].menu.actions()

    file_action = next(
        a for a in window.menu("File").actions() if a.text() == "Close to tray"
    )
    file_action.trigger()
    assert not action.isChecked()
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["tray"]["close_to_tray"] is False
    assert qapp.quitOnLastWindowClosed() is True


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


# ---------------------------------------------------------------- notifications

OTHER_MODE = ViewMode("other", "Other", 20, "all", "next")
NOT_RUN = {"a": SourceState()}
RAN = {"a": SourceState(last_ok=NOW)}
TRAY_LOGGER = "mcp_coder.hub.ui.tray"


def _key(number: int) -> tuple[str, int]:
    return (DEFAULT_REPO, number)


def _line(number: int, level: Attention) -> str:
    return format_notification(Notification(_key(number), level, ""))


def _emit_all(qtbot: Any, window: Any, engine: FakeEngine, times: int) -> None:
    for _ in range(times):
        engine.emit_next()
        qtbot.waitUntil(lambda: window.model.snapshot is engine.snapshot, timeout=2000)


def _tray_log(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.name == TRAY_LOGGER]


def test_gate_closed_rising_row_is_silent(
    qtbot: Any,
    fake_tray: Any,
    make_hub_window: Callable[..., Any],
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO, logger=TRAY_LOGGER)
    window, engine = _window(
        make_hub_window,
        tmp_path / "hub.json",
        make_snapshot(rows=(_row(1, Attention.NONE),), sources=NOT_RUN),
        make_snapshot(rows=(_row(1, Attention.RED),), sources=NOT_RUN),
    )
    _emit_all(qtbot, window, engine, 2)
    assert fake_tray.instances[0].messages == []
    assert _tray_log(caplog) == []


def test_gate_opening_shows_one_summary(
    qtbot: Any,
    fake_tray: Any,
    make_hub_window: Callable[..., Any],
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO, logger=TRAY_LOGGER)
    window, engine = _window(
        make_hub_window,
        tmp_path / "hub.json",
        make_snapshot(
            rows=(_row(1, Attention.NONE), _row(2, Attention.NONE)), sources=NOT_RUN
        ),
        make_snapshot(
            rows=(_row(1, Attention.RED), _row(2, Attention.RED)), sources=RAN
        ),
    )
    from mcp_coder.hub.ui.tray import NOTIFY_TITLE

    _emit_all(qtbot, window, engine, 2)
    summary = "2 issues need attention"
    assert fake_tray.instances[0].messages == [(NOTIFY_TITLE, summary)]
    assert _tray_log(caplog) == [summary]


def test_gate_opening_without_red_rows_is_silent(
    qtbot: Any, fake_tray: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    window, engine = _window(
        make_hub_window,
        tmp_path / "hub.json",
        make_snapshot(rows=(_row(1, Attention.YELLOW),), sources=RAN),
    )
    _emit_all(qtbot, window, engine, 1)
    assert fake_tray.instances[0].messages == []


def test_gate_opens_after_ten_minutes_with_a_source_never_run(
    qtbot: Any, fake_tray: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    window, engine = _window(
        make_hub_window,
        tmp_path / "hub.json",
        make_snapshot(rows=(_row(1, Attention.NONE),), sources=NOT_RUN),
        make_snapshot(
            rows=(_row(1, Attention.RED),),
            sources=NOT_RUN,
            taken_at=NOW + timedelta(minutes=10),
        ),
    )
    from mcp_coder.hub.ui.tray import NOTIFY_TITLE

    _emit_all(qtbot, window, engine, 2)
    summary = "1 issue needs attention"
    assert fake_tray.instances[0].messages == [(NOTIFY_TITLE, summary)]


def test_rows_rising_in_one_publish_share_one_message(
    qtbot: Any,
    fake_tray: Any,
    make_hub_window: Callable[..., Any],
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO, logger=TRAY_LOGGER)
    risen = make_snapshot(
        rows=(
            _row(1, Attention.DARK_RED),
            _row(2, Attention.RED),
            _row(3, Attention.NONE),
        )
    )
    window, engine = _window(
        make_hub_window,
        tmp_path / "hub.json",
        make_snapshot(
            rows=(
                _row(1, Attention.NONE),
                _row(2, Attention.YELLOW),
                _row(3, Attention.NONE),
            )
        ),
        risen,
        make_snapshot(rows=risen.scope_rows),
        make_snapshot(
            rows=(
                _row(1, Attention.RED),
                _row(2, Attention.NONE),
                _row(3, Attention.NONE),
            )
        ),
    )
    _emit_all(qtbot, window, engine, 4)
    lines = [_line(1, Attention.DARK_RED), _line(2, Attention.RED)]
    assert fake_tray.instances[0].messages == [("mcp-coder hub", "\n".join(lines))]
    assert _tray_log(caplog) == lines


def test_message_click_shows_window_and_selects_first_row(
    qtbot: Any, fake_tray: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    window, engine = _window(
        make_hub_window,
        tmp_path / "hub.json",
        make_snapshot(rows=(_row(1, Attention.NONE), _row(2, Attention.NONE))),
        make_snapshot(rows=(_row(1, Attention.NONE), _row(2, Attention.RED))),
    )
    _emit_all(qtbot, window, engine, 2)
    assert not window.isVisible()

    fake_tray.instances[0].messageClicked.emit()
    qtbot.waitUntil(window.isVisible, timeout=2000)
    expected = window.model.index_of(_key(2))
    assert expected.isValid()
    assert window.tree.currentIndex() == expected


def test_red_row_filtered_out_of_the_window_is_not_notified(
    qtbot: Any, fake_tray: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    listed = _row(1, Attention.NONE)
    window, engine = _window(
        make_hub_window,
        tmp_path / "hub.json",
        make_snapshot(rows=(listed,), scope_rows=(listed, _row(2, Attention.NONE))),
        make_snapshot(rows=(listed,), scope_rows=(listed, _row(2, Attention.RED))),
    )
    _emit_all(qtbot, window, engine, 2)
    icon = fake_tray.instances[0]
    assert icon.messages == []
    assert icon.tooltips[-1] == _tooltip(0)


def test_message_click_on_row_filtered_since_only_shows_window(
    qtbot: Any, fake_tray: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    listed = _row(1, Attention.NONE)
    window, engine = _window(
        make_hub_window,
        tmp_path / "hub.json",
        make_snapshot(rows=(listed, _row(2, Attention.NONE))),
        make_snapshot(rows=(listed, _row(2, Attention.RED))),
        make_snapshot(rows=(listed,), scope_rows=(listed, _row(2, Attention.RED))),
    )
    _emit_all(qtbot, window, engine, 3)
    assert fake_tray.instances[0].messages == [
        ("mcp-coder hub", _line(2, Attention.RED))
    ]
    before = window.tree.currentIndex()

    fake_tray.instances[0].messageClicked.emit()
    qtbot.waitUntil(window.isVisible, timeout=2000)
    assert not window.model.index_of(_key(2)).isValid()
    assert window.tree.currentIndex() == before


def test_summary_click_shows_window_without_selection(
    qtbot: Any, fake_tray: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    window, engine = _window(
        make_hub_window,
        tmp_path / "hub.json",
        make_snapshot(rows=(_row(1, Attention.RED),)),
    )
    from mcp_coder.hub.ui.tray import NOTIFY_TITLE

    _emit_all(qtbot, window, engine, 1)
    assert fake_tray.instances[0].messages == [
        (NOTIFY_TITLE, "1 issue needs attention")
    ]

    fake_tray.instances[0].messageClicked.emit()
    qtbot.waitUntil(window.isVisible, timeout=2000)
    assert not window.tree.currentIndex().isValid()


def test_without_tray_notifications_are_only_logged(
    qtbot: Any,
    make_hub_window: Callable[..., Any],
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO, logger=TRAY_LOGGER)
    window, engine = _window(
        make_hub_window,
        tmp_path / "hub.json",
        make_snapshot(rows=(_row(1, Attention.NONE),)),
        make_snapshot(rows=(_row(1, Attention.RED),)),
    )
    _emit_all(qtbot, window, engine, 2)
    assert _hub_tray(window).icon is None
    assert _tray_log(caplog) == [_line(1, Attention.RED)]


def test_view_switch_does_not_notify_rows_new_to_the_view(
    qtbot: Any, fake_tray: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    window, engine = _window(
        make_hub_window,
        tmp_path / "hub.json",
        make_snapshot(rows=(_row(1, Attention.NONE), _row(2, Attention.NONE))),
        make_snapshot(
            rows=(_row(2, Attention.NONE), _row(3, Attention.DARK_RED)),
            view_mode=OTHER_MODE,
        ),
    )
    _emit_all(qtbot, window, engine, 2)
    assert fake_tray.instances[0].messages == []


# ------------------------------------------------------- unchanged snapshots


def _counting(
    monkeypatch: pytest.MonkeyPatch, name: str
) -> list[tuple[HubSnapshot, ...]]:
    """Wrap ``tray.<name>`` so each call is recorded; return the call list."""
    from mcp_coder.hub.ui import tray

    calls: list[tuple[HubSnapshot, ...]] = []
    original = getattr(tray, name)

    def wrapper(*args: Any) -> Any:
        calls.append(args)
        return original(*args)

    monkeypatch.setattr(tray, name, wrapper)
    return calls


def test_equal_level_and_count_paint_once(
    fake_tray: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    window, _engine = _window(make_hub_window, tmp_path / "hub.json")
    hub_tray = _hub_tray(window)
    icon = fake_tray.instances[0]
    hub_tray.on_snapshot(
        make_snapshot(rows=(_row(1, Attention.RED), _row(2, Attention.NONE)))
    )
    hub_tray.on_snapshot(
        make_snapshot(rows=(_row(1, Attention.NONE), _row(2, Attention.RED)))
    )
    assert len(icon.icons) == 2
    assert icon.tooltips == [_tooltip(0), _tooltip(1)]


def test_icon_repaints_when_only_reasons_change(
    fake_tray: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    window, _engine = _window(make_hub_window, tmp_path / "hub.json")
    hub_tray = _hub_tray(window)
    icon = fake_tray.instances[0]
    for reason in ("CI failed", "branch not found"):
        hub_tray.on_snapshot(
            make_snapshot(
                rows=(
                    make_row(
                        key=_key(1),
                        attention=Attention.RED,
                        attention_reasons=(reason,),
                    ),
                )
            )
        )
    assert len(icon.icons) == 3
    assert icon.tooltips[1:] == [
        _tooltip(1, 0, ("CI failed",)),
        _tooltip(1, 0, ("branch not found",)),
    ]


def test_counts_issue_and_pr_rows_apart(
    fake_tray: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    window, _engine = _window(make_hub_window, tmp_path / "hub.json")
    hub_tray = _hub_tray(window)
    icon = fake_tray.instances[0]
    pr_row = make_row(key=_key(2), attention=Attention.DARK_RED, kind="pr")
    hub_tray.on_snapshot(make_snapshot(rows=(_row(1, Attention.RED), pr_row)))
    assert icon.tooltips[-1] == "mcp-coder hub: 1 issue, 1 PR need attention"
    from mcp_coder.hub.ui.tray import NOTIFY_TITLE

    assert icon.messages == [(NOTIFY_TITLE, "1 issue, 1 PR need attention")]


def test_startup_message_lists_the_reasons(
    fake_tray: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    window, _engine = _window(make_hub_window, tmp_path / "hub.json")
    hub_tray = _hub_tray(window)
    rows = (
        make_row(
            key=_key(1),
            attention=Attention.RED,
            attention_reasons=("CI failed", "stale PR"),
        ),
        make_row(
            key=_key(2),
            attention=Attention.RED,
            attention_reasons=("CI failed",),
            kind="pr",
        ),
    )
    from mcp_coder.hub.ui.tray import NOTIFY_TITLE

    hub_tray.on_snapshot(make_snapshot(rows=rows))
    summary = "1 issue, 1 PR need attention"
    assert fake_tray.instances[0].messages == [
        (NOTIFY_TITLE, "\n".join([summary, "CI failed", "stale PR"]))
    ]


def test_footer_only_snapshot_keeps_counts_and_notifies_nothing(
    fake_tray: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    window, _engine = _window(make_hub_window, tmp_path / "hub.json")
    hub_tray = _hub_tray(window)
    icon = fake_tray.instances[0]
    first = make_snapshot(rows=(_row(1, Attention.RED),))
    hub_tray.on_snapshot(first)
    messages = list(icon.messages)
    tooltips = list(icon.tooltips)
    hub_tray.on_snapshot(
        dataclasses.replace(first, taken_at=NOW + timedelta(seconds=3))
    )
    assert icon.messages == messages
    assert icon.tooltips == tooltips == [_tooltip(0), _tooltip(1)]


def test_same_rows_skip_diff_and_repaint(
    fake_tray: Any,
    make_hub_window: Callable[..., Any],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    diffs = _counting(monkeypatch, "diff")
    window, _engine = _window(make_hub_window, tmp_path / "hub.json")
    hub_tray = _hub_tray(window)
    icon = fake_tray.instances[0]
    first = make_snapshot(rows=(_row(1, Attention.NONE),))
    hub_tray.on_snapshot(first)
    hub_tray.on_snapshot(
        dataclasses.replace(first, taken_at=NOW + timedelta(seconds=3))
    )
    assert not diffs
    assert len(icon.icons) == 2

    hub_tray.on_snapshot(make_snapshot(rows=(_row(1, Attention.RED),)))
    assert len(diffs) == 1
    assert len(icon.icons) == 3
    assert icon.messages[-1] == ("mcp-coder hub", _line(1, Attention.RED))


def test_same_rows_open_gate_with_cached_counts(
    fake_tray: Any,
    make_hub_window: Callable[..., Any],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    counts = _counting(monkeypatch, "attention_counts")
    window, _engine = _window(make_hub_window, tmp_path / "hub.json")
    hub_tray = _hub_tray(window)
    icon = fake_tray.instances[0]
    first = make_snapshot(
        rows=(_row(1, Attention.RED), _row(2, Attention.RED)), sources=NOT_RUN
    )
    hub_tray.on_snapshot(first)
    assert icon.messages == []

    from mcp_coder.hub.ui.tray import NOTIFY_TITLE

    hub_tray.on_snapshot(dataclasses.replace(first, sources=RAN))
    summary = "2 issues need attention"
    assert icon.messages == [(NOTIFY_TITLE, summary)]
    assert len(counts) == 1


def test_long_messages_are_clipped(
    qtbot: Any, fake_tray: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    from mcp_coder.hub.ui.tray import TEXT_MAX

    numbers = range(1, 41)
    window, engine = _window(
        make_hub_window,
        tmp_path / "hub.json",
        make_snapshot(rows=tuple(_row(n, Attention.NONE) for n in numbers)),
        make_snapshot(rows=tuple(_row(n, Attention.RED) for n in numbers)),
    )
    _emit_all(qtbot, window, engine, 2)
    [(_title, text)] = fake_tray.instances[0].messages
    assert len(text) == TEXT_MAX
    assert text.endswith("…")
