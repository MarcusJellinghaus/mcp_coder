"""Chart dialog rows: Status cell, ◆ / ✓ marks, tooltips, Show done and sizing."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest

from mcp_coder.hub.core.dependency_chart import ChartPayload
from mcp_coder.hub.core.model import IssueKey
from tests.hub.builders import make_linked_issue as issue
from tests.hub.builders import make_ref as ref
from tests.hub.ui.chart_helpers import R
from tests.hub.ui.chart_helpers import chain as _chain
from tests.hub.ui.chart_helpers import chart as _chart
from tests.hub.ui.chart_helpers import open_dialog as _dialog

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")


@pytest.fixture(autouse=True, name="_clear_dialogs")
def fixture_clear_dialogs() -> Iterator[None]:
    """Start and end every test with no open chart dialog."""
    from mcp_coder.hub.ui import chart_dialog

    chart_dialog.DIALOGS.clear()
    yield
    for dialog in list(chart_dialog.DIALOGS):
        dialog.close()
    chart_dialog.DIALOGS.clear()


# --- Status cell, glyphs, title elision, tooltips and done rows ---


def _done_chart() -> ChartPayload:
    """Epic 10 over the chain 1 -> 2 -> 3 plus the closed sub-issue 7."""
    kids = [ref(R, 1), ref(R, 2), ref(R, 3), ref(R, 7, state="closed")]
    return _chart(
        issue(R, 10, sub_issues=kids),
        issue(R, 1),
        issue(R, 2, blocked_by=[ref(R, 1)]),
        issue(R, 3, blocked_by=[ref(R, 2)]),
    )


def _without_status(payload: ChartPayload) -> ChartPayload:
    from dataclasses import replace

    items = tuple(replace(item, status="", status_chip=None) for item in payload.items)
    return replace(payload, items=items)


def test_label_text_marks_critical_and_done_items(qtbot: Any) -> None:
    from dataclasses import replace

    from mcp_coder.hub.ui.chart_dialog import CRITICAL_MARK, DONE_MARK, label_text

    del qtbot
    item = replace(
        _chain().items[1],
        title="Two",
        status="04:plan-review",
        on_critical_path=False,
        done=False,
        progress="",
    )

    assert label_text(item) == f"{item.ref} Two"
    critical = label_text(replace(item, on_critical_path=True))
    assert critical.startswith(CRITICAL_MARK)
    assert critical == f"◆ {item.ref} Two"
    assert label_text(replace(item, done=True)).startswith(DONE_MARK)
    assert label_text(replace(item, done=True)).startswith("✓ ")
    with_progress = label_text(replace(item, progress="(1/3)"))
    assert with_progress == f"{item.ref} Two (1/3)"
    assert "04:plan-review" not in label_text(item)
    assert label_text(replace(item, in_cycle=True)).endswith("  (cycle)")


def test_label_text_uses_the_given_title(qtbot: Any) -> None:
    from dataclasses import replace

    from mcp_coder.hub.ui.chart_dialog import label_text

    del qtbot
    item = replace(_chain().items[1], title="A long title", on_critical_path=False)

    assert label_text(item, title="short…") == f"{item.ref} short…"


def test_label_text_without_a_title_is_the_ref(qtbot: Any) -> None:
    from dataclasses import replace

    from mcp_coder.hub.ui.chart_dialog import label_text

    del qtbot
    item = replace(_chain().items[1], title="", on_critical_path=False)

    assert label_text(item) == item.ref


def test_canvas_grows_with_a_status_column(qtbot: Any) -> None:
    from dataclasses import replace

    from mcp_coder.hub.ui.chart_dialog import ChartCanvas

    plain = _without_status(_chain())
    items = list(plain.items)
    items[1] = replace(items[1], status="04:plan-review", status_chip="#fbca04")
    with_status = replace(plain, items=tuple(items))
    without = ChartCanvas(plain)
    qtbot.addWidget(without)
    canvas = ChartCanvas(with_status)
    qtbot.addWidget(canvas)

    assert canvas.minimumSize().width() > without.minimumSize().width()
    assert canvas.grab().isNull() is False


def test_long_title_is_elided_and_the_tooltip_shows_it(
    qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from dataclasses import replace

    from PySide6.QtCore import QEvent, QPoint
    from PySide6.QtGui import QHelpEvent
    from PySide6.QtWidgets import QApplication

    from mcp_coder.hub.ui import chart_dialog
    from mcp_coder.hub.ui.chart_dialog import TITLE_CHARS, ChartCanvas

    payload = _without_status(_chain())
    items = list(payload.items)
    items[1] = replace(items[1], title="a", reason="")
    short = ChartCanvas(replace(payload, items=tuple(items)))
    qtbot.addWidget(short)
    long_title = "word " * 60
    items[1] = replace(items[1], title=long_title)
    canvas = ChartCanvas(replace(payload, items=tuple(items)))
    qtbot.addWidget(canvas)
    fm = canvas.fontMetrics()

    room = TITLE_CHARS * fm.averageCharWidth() + fm.height()
    assert canvas.minimumSize().width() <= short.minimumSize().width() + room
    assert canvas.minimumSize().width() < (
        short.minimumSize().width() + fm.horizontalAdvance(long_title)
    )

    shown: list[str] = []

    class _FakeToolTip:
        @staticmethod
        def showText(pos: Any, text: str, widget: Any = None) -> None:
            del pos, widget
            shown.append(text)

        @staticmethod
        def hideText() -> None:
            shown.append("<hidden>")

    monkeypatch.setattr(chart_dialog, "QToolTip", _FakeToolTip)
    box = canvas.chart_layout.boxes[1]
    point = QPoint(int(box.label.x + 2), int(box.label.y + box.label.h / 2))

    off = QPoint(2, 2)
    for pos in (point, off):
        QApplication.sendEvent(
            canvas, QHelpEvent(QEvent.Type.ToolTip, pos, canvas.mapToGlobal(pos))
        )

    assert shown == [long_title, "<hidden>"]


def test_canvas_with_done_items_has_a_done_lane_and_paints(qtbot: Any) -> None:
    payload = _done_chart()
    assert any(item.done for item in payload.items)
    dialog = _dialog(qtbot, payload)

    assert dialog.canvas.chart_layout.done_header is not None
    assert not dialog.canvas.grab().isNull()


def test_row_tooltip_adds_the_reason_on_a_second_line(qtbot: Any) -> None:
    from dataclasses import replace

    from mcp_coder.hub.ui.chart_dialog import row_tooltip

    del qtbot
    item = replace(_chain().items[2], title="Two", reason="waiting for #3")

    assert row_tooltip(item) == "Two\nwaiting for #3"
    assert row_tooltip(replace(item, reason="")) == "Two"


# --- Show done ---


def _done_keys(payload: ChartPayload) -> list[IssueKey]:
    return [item.key for item in payload.items if item.done]


def test_shown_payload_drops_exactly_the_done_items(qtbot: Any) -> None:
    from mcp_coder.hub.ui.chart_dialog import shown_payload

    del qtbot
    payload = _done_chart()
    assert _done_keys(payload) == [(R, 7)]

    hidden = shown_payload(payload, False)

    assert hidden.items == tuple(item for item in payload.items if not item.done)
    assert hidden.members == payload.members
    assert shown_payload(payload, True) == payload


def test_show_done_checkbox_hides_and_restores_done_rows(qtbot: Any) -> None:
    payload = _done_chart()
    dialog = _dialog(qtbot, payload)
    canvas = dialog.canvas

    assert dialog.show_done.text() == "Show done"
    assert dialog.show_done.isChecked()
    assert _done_keys(canvas.payload) == [(R, 7)]

    dialog.show_done.setChecked(False)

    assert not _done_keys(canvas.payload)
    assert canvas.chart_layout.done_header is None
    assert dialog.payload == payload

    dialog.show_done.setChecked(True)

    assert _done_keys(canvas.payload) == [(R, 7)]
    assert canvas.chart_layout.done_header is not None
    assert dialog.payload == payload


def test_new_payload_keeps_done_rows_hidden_while_show_done_is_off(
    qtbot: Any,
) -> None:
    dialog = _dialog(qtbot, _chain())
    dialog.show_done.setChecked(False)
    payload = _done_chart()

    dialog.set_payload(payload)

    assert dialog.payload == payload
    assert not _done_keys(dialog.canvas.payload)
    assert dialog.canvas.chart_layout.done_header is None


# --- fit to content, clamped to the screen (offscreen screen: 800 x 800) ---


def _long_chain(length: int = 15) -> ChartPayload:
    """Epic 100 over the chain 1 -> 2 -> ... -> ``length``."""
    kids = [ref(R, n) for n in range(1, length + 1)]
    chain = [
        issue(R, n, blocked_by=[ref(R, n - 1)] if n > 1 else None)
        for n in range(1, length + 1)
    ]
    return _chart(issue(R, 100, sub_issues=kids), *chain)


def test_small_chart_dialog_fits_its_content(qtbot: Any) -> None:
    dialog = _dialog(qtbot, _chain())

    size = dialog.size()
    assert size.width() >= dialog.canvas.minimumWidth()
    assert size.width() < 800
    assert size.height() < 800

    dialog.show()
    qtbot.waitExposed(dialog)

    assert dialog.scroll_area.horizontalScrollBar().maximum() == 0


def test_large_chart_dialog_is_clamped_to_the_screen(qtbot: Any) -> None:
    from mcp_coder.hub.ui.layout import default_geometry

    dialog = _dialog(qtbot, _long_chain())
    assert dialog.canvas.minimumWidth() > 800

    bound = default_geometry(dialog).size()
    size = dialog.size()

    assert size.width() <= bound.width()
    assert size.height() <= bound.height()
    assert size.width() <= 800
    assert size.height() <= 800


def test_later_zoom_does_not_refit_the_dialog(qtbot: Any) -> None:
    dialog = _dialog(qtbot, _chain())
    size = dialog.size()

    dialog.apply_zoom(2.0)

    assert dialog.size() == size
