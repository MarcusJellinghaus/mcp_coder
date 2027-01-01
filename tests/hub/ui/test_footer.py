"""FooterBar: zones, in-place label updates and the message slot."""

from __future__ import annotations

from collections import Counter
from typing import Any

import pytest

from mcp_coder.hub.core.model import Attention, FooterItem, FooterZone

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")


def _item(
    item_id: str,
    zone: FooterZone,
    text: str | None = None,
    attention: Attention = Attention.NONE,
) -> FooterItem:
    return FooterItem(
        text or item_id, f"tip {item_id}", attention, id=item_id, zone=zone
    )


ITEMS = (
    _item("last_fetch", "left"),
    _item("engine", "left"),
    _item("sessions", "centre"),
    _item("bot", "centre"),
    _item("cpu", "right"),
)


def _footer(qtbot: Any) -> Any:
    from mcp_coder.hub.ui.footer import FooterBar

    footer = FooterBar()
    qtbot.addWidget(footer)
    return footer


def _zone_ids(footer: Any, zone: FooterZone) -> list[str]:
    """Ids of the visible labels of ``zone``, in layout order."""
    layout = footer._zones[zone]
    by_widget = {id(label): item_id for item_id, label in footer.labels.items()}
    ids = []
    for index in range(layout.count()):
        widget = layout.itemAt(index).widget()
        if (
            widget is not None
            and id(widget) in by_widget
            and widget.isVisibleTo(footer)
        ):
            ids.append(by_widget[id(widget)])
    return ids


def test_items_land_in_their_zone_in_order(qtbot: Any) -> None:
    footer = _footer(qtbot)
    footer.update_items(ITEMS)

    assert _zone_ids(footer, "left") == ["last_fetch", "engine"]
    assert _zone_ids(footer, "centre") == ["sessions", "bot"]
    assert _zone_ids(footer, "right") == ["cpu"]
    assert footer._zones["left"].indexOf(footer.message) == 0
    assert footer.labels["cpu"].toolTip() == "tip cpu"


def test_second_snapshot_updates_the_same_labels(qtbot: Any) -> None:
    from mcp_coder.hub.ui.tree_model import ATTENTION_COLOURS

    footer = _footer(qtbot)
    footer.update_items(ITEMS)
    before = dict(footer.labels)

    footer.update_items(
        (
            _item("last_fetch", "left", "Last fetch 12:05", Attention.RED),
            _item("engine", "left"),
            _item("sessions", "centre", "2 sessions"),
            _item("bot", "centre"),
            _item("cpu", "right"),
        )
    )

    assert all(footer.labels[key] is label for key, label in before.items())
    assert footer.labels["last_fetch"].text() == "Last fetch 12:05"
    assert footer.labels["sessions"].text() == "2 sessions"
    colour = ATTENTION_COLOURS[Attention.RED].name()
    assert colour in footer.labels["last_fetch"].styleSheet()

    footer.update_items(ITEMS)
    assert footer.labels["last_fetch"].styleSheet() == ""


def test_dark_palette_uses_the_dark_attention_background(qtbot: Any) -> None:
    from PySide6.QtGui import QColor, QPalette

    from mcp_coder.hub.ui.theme import DARK_BACKGROUNDS

    footer = _footer(qtbot)
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor("#2d2d2d"))
    footer.setPalette(palette)

    footer.update_items((_item("last_fetch", "left", attention=Attention.RED),))

    sheet = footer.labels["last_fetch"].styleSheet()
    assert DARK_BACKGROUNDS["#f9c9c9"] in sheet
    assert "#f9c9c9" not in sheet


def _main_colour(widget: Any) -> str:
    """The most frequent pixel colour of the painted ``widget``."""
    image = widget.grab().toImage()
    colours = Counter(
        image.pixelColor(x, y).name()
        for x in range(image.width())
        for y in range(image.height())
    )
    return str(colours.most_common(1)[0][0])


def test_tint_colours_the_label_but_not_its_tooltip(qtbot: Any) -> None:
    from PySide6.QtGui import QColor, QPalette
    from PySide6.QtWidgets import QApplication, QToolTip

    from mcp_coder.hub.ui.theme import background
    from mcp_coder.hub.ui.tree_model import ATTENTION_COLOURS

    footer = _footer(qtbot)
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor("#2d2d2d"))
    footer.setPalette(palette)
    footer.update_items((_item("engine", "left", attention=Attention.RED),))
    footer.show()
    qtbot.waitExposed(footer)
    label = footer.labels["engine"]
    tint = background(ATTENTION_COLOURS[Attention.RED], True).name()

    assert _main_colour(label) == tint

    QToolTip.showText(label.mapToGlobal(label.rect().center()), label.toolTip(), label)
    try:
        tips = [
            widget
            for widget in QApplication.topLevelWidgets()
            if widget.metaObject().className() == "QTipLabel" and widget.isVisible()
        ]
        assert len(tips) == 1
        assert _main_colour(tips[0]) != tint
    finally:
        QToolTip.hideText()


def test_missing_id_hides_its_label_and_returns_in_place(qtbot: Any) -> None:
    footer = _footer(qtbot)
    footer.update_items(ITEMS)
    sessions = footer.labels["sessions"]

    footer.update_items(tuple(item for item in ITEMS if item.id != "sessions"))
    assert footer.labels["sessions"] is sessions
    assert not sessions.isVisibleTo(footer)
    assert _zone_ids(footer, "centre") == ["bot"]

    footer.update_items(ITEMS)
    assert footer.labels["sessions"] is sessions
    assert _zone_ids(footer, "centre") == ["sessions", "bot"]


def test_message_is_red_hides_last_fetch_and_clears_after_timeout(
    qtbot: Any,
) -> None:
    from mcp_coder.hub.ui.footer import MESSAGE_STYLE

    footer = _footer(qtbot)
    footer.update_items(ITEMS)
    assert not footer.message.isVisibleTo(footer)

    footer.show_message("boom", timeout_ms=50)
    assert footer.message.text() == "boom"
    assert footer.message.styleSheet() == MESSAGE_STYLE
    assert "#c00000" in MESSAGE_STYLE
    assert footer.message.isVisibleTo(footer)
    assert not footer.labels["last_fetch"].isVisibleTo(footer)

    # A snapshot while the message shows keeps last_fetch hidden.
    footer.update_items(ITEMS)
    assert not footer.labels["last_fetch"].isVisibleTo(footer)

    qtbot.waitUntil(lambda: not footer.message.isVisibleTo(footer), timeout=2000)
    assert footer.message.text() == ""
    assert footer.labels["last_fetch"].isVisibleTo(footer)


def test_dark_palette_uses_the_dark_message_style(qtbot: Any) -> None:
    from PySide6.QtGui import QColor, QPalette

    from mcp_coder.hub.ui.footer import DARK_MESSAGE_STYLE

    footer = _footer(qtbot)
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor("#2d2d2d"))
    footer.setPalette(palette)

    footer.update_items(ITEMS)
    footer.show_message("boom")

    assert footer.message.styleSheet() == DARK_MESSAGE_STYLE


def test_new_message_restarts_the_timeout(qtbot: Any) -> None:
    footer = _footer(qtbot)
    footer.update_items(ITEMS)
    footer.show_message("first", timeout_ms=10_000)
    footer.show_message("second", timeout_ms=50)
    assert footer.message.text() == "second"
    qtbot.waitUntil(lambda: footer.message.text() == "", timeout=2000)


def test_message_does_not_show_a_missing_last_fetch(qtbot: Any) -> None:
    footer = _footer(qtbot)
    footer.update_items(tuple(item for item in ITEMS if item.id != "last_fetch"))
    footer.show_message("boom", timeout_ms=10_000)
    footer.clear_message()
    assert "last_fetch" not in footer.labels
    assert not footer.message.isVisibleTo(footer)


def test_busy_slot_follows_the_message_slot_and_hides_when_empty(
    qtbot: Any,
) -> None:
    footer = _footer(qtbot)
    footer.update_items(ITEMS)
    assert not footer.busy.isVisibleTo(footer)

    footer.set_busy("refreshing…")
    assert footer.busy.isVisibleTo(footer)
    assert footer.busy.text() == "refreshing…"
    left = footer._zones["left"]
    assert left.indexOf(footer.message) == 0
    assert left.indexOf(footer.busy) == 1

    footer.update_items(ITEMS)
    assert left.indexOf(footer.busy) == 1
    assert _zone_ids(footer, "left") == ["last_fetch", "engine"]
    assert left.indexOf(footer.labels["last_fetch"]) == 2

    footer.set_busy("")
    assert not footer.busy.isVisibleTo(footer)
    assert footer.busy.text() == ""
    assert _zone_ids(footer, "left") == ["last_fetch", "engine"]


def _click(qtbot: Any, label: Any) -> None:
    from PySide6.QtCore import Qt

    qtbot.mouseClick(label, Qt.MouseButton.LeftButton)


def test_click_on_an_item_with_an_action_emits_action_clicked(qtbot: Any) -> None:
    from PySide6.QtCore import Qt

    footer = _footer(qtbot)
    clickable = FooterItem("alerts", id="alerts", zone="left", action="open_alerts")
    footer.update_items((*ITEMS, clickable))
    received: list[str] = []
    footer.action_clicked.connect(received.append)

    _click(qtbot, footer.labels["alerts"])
    _click(qtbot, footer.labels["cpu"])
    qtbot.mouseClick(footer.labels["alerts"], Qt.MouseButton.RightButton)

    assert received == ["open_alerts"]
    assert footer.labels["alerts"].cursor().shape() == Qt.CursorShape.PointingHandCursor
    assert footer.labels["cpu"].cursor().shape() == Qt.CursorShape.ArrowCursor


def test_label_drops_its_action_when_the_item_loses_it(qtbot: Any) -> None:
    from PySide6.QtCore import Qt

    footer = _footer(qtbot)
    footer.update_items((FooterItem("a", id="alerts", action="open_alerts"),))
    label = footer.labels["alerts"]
    footer.update_items((FooterItem("a", id="alerts"),))
    received: list[str] = []
    footer.action_clicked.connect(received.append)

    _click(qtbot, label)

    assert footer.labels["alerts"] is label
    assert received == []
    assert label.cursor().shape() == Qt.CursorShape.ArrowCursor


def test_entering_a_label_shows_its_tooltip_at_once(
    qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QEnterEvent
    from PySide6.QtWidgets import QApplication, QToolTip

    shown: list[str] = []
    monkeypatch.setattr(
        QToolTip, "showText", lambda _pos, text, *_args: shown.append(text)
    )
    footer = _footer(qtbot)
    footer.update_items((*ITEMS, FooterItem("bare", id="bare", zone="left")))
    point = QPointF(1, 1)

    for item_id in ("cpu", "bare"):
        QApplication.sendEvent(footer.labels[item_id], QEnterEvent(point, point, point))

    assert shown == ["tip cpu"]


def test_window_footer_is_one_permanent_status_bar_widget(hub_window: Any) -> None:
    from mcp_coder.hub.ui.footer import FooterBar

    bars = hub_window.statusBar().findChildren(FooterBar)
    assert bars == [hub_window.footer]
