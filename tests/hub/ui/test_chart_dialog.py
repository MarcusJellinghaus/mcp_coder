"""Chart dialog: canvas, notes, zoom, double-click, handler and snapshot refresh."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.hub.core.dependency_chart import (
    DONE_TITLES,
    ChartPayload,
    chart_payload,
)
from mcp_coder.hub.core.links import build_links, build_work_groups
from mcp_coder.hub.core.links_work_order import build_work_order
from mcp_coder.hub.core.model import HubSnapshot, IssueKey
from mcp_coder.hub.core.results import ActionResult
from mcp_coder.mcp_workspace_github import IssueData
from tests.hub.builders import make_catalogue, make_registry, make_row, make_snapshot
from tests.hub.builders import make_linked_issue as issue
from tests.hub.builders import make_ref as ref
from tests.hub.fakes import FakeActionRunner, FakeEngine

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")

R = "owner/repo"
OTHER = "owner/other"


@pytest.fixture(autouse=True, name="_clear_dialogs")
def fixture_clear_dialogs() -> Iterator[None]:
    """Start and end every test with no open chart dialog."""
    from mcp_coder.hub.ui import chart_dialog

    chart_dialog.DIALOGS.clear()
    yield
    for dialog in list(chart_dialog.DIALOGS):
        dialog.close()
    chart_dialog.DIALOGS.clear()


def _snapshot(*items: tuple[IssueKey, IssueData]) -> HubSnapshot:
    issues = dict(items)
    links = build_links(
        [build_work_groups, build_work_order],
        issues,
        make_catalogue(),
        make_registry("repo"),
    )
    return make_snapshot(issues=issues, links=links)


def _chart(*items: tuple[IssueKey, IssueData]) -> ChartPayload:
    payload = chart_payload(_snapshot(*items), [items[0][0]], make_catalogue())
    assert payload is not None
    return payload


def _chain(*extra: tuple[IssueKey, IssueData]) -> ChartPayload:
    """Epic 10 over the chain 1 -> 2 -> 3 plus ``extra`` children."""
    kids = [ref(R, 1), ref(R, 2), ref(R, 3)] + [ref(key[0], key[1]) for key, _ in extra]
    return _chart(
        issue(R, 10, sub_issues=kids),
        issue(R, 1),
        issue(R, 2, blocked_by=[ref(R, 1)]),
        issue(R, 3, blocked_by=[ref(R, 2)]),
        *extra,
    )


def _dialog(qtbot: Any, payload: ChartPayload, parent: Any = None) -> Any:
    from mcp_coder.hub.ui.chart_dialog import ChartDialog

    dialog = ChartDialog(payload, parent)
    if parent is None:
        qtbot.addWidget(dialog)
    return dialog


def _dark_palette() -> Any:
    from PySide6.QtGui import QColor, QPalette

    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor("#2d2d2d"))
    palette.setColor(QPalette.ColorRole.WindowText, QColor("#f0f0f0"))
    return palette


def _light_palette() -> Any:
    from PySide6.QtGui import QColor, QPalette

    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor("#f0f0f0"))
    palette.setColor(QPalette.ColorRole.WindowText, QColor("#000000"))
    return palette


def test_dialog_is_non_modal_and_titled_with_the_group_ref(qtbot: Any) -> None:
    from PySide6.QtCore import Qt

    dialog = _dialog(qtbot, _chain())

    assert not dialog.isModal()
    assert dialog.windowTitle() == "Dependency chart — #10"
    assert dialog.testAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    assert dialog.closed is False


def test_set_payload_updates_payload_and_canvas_size(qtbot: Any) -> None:
    first = _chain()
    dialog = _dialog(qtbot, first)
    size = dialog.canvas.minimumSize()

    second = _chain(issue(R, 4), issue(R, 5, blocked_by=[ref(R, 3)]))
    dialog.set_payload(second)

    assert dialog.payload == second
    assert dialog.canvas.payload == second
    grown = dialog.canvas.minimumSize()
    assert grown.height() > size.height()
    assert grown.width() > size.width()


def test_zoom_follows_the_parent_windows_controller(qtbot: Any) -> None:
    from PySide6.QtWidgets import QApplication, QWidget

    from mcp_coder.hub.ui.zoom import ZoomController

    parent = QWidget()
    qtbot.addWidget(parent)
    zoom = ZoomController(parent)
    dialog = _dialog(qtbot, _chain(), parent)
    base = QApplication.font().pointSizeF()
    assert dialog.font().pointSizeF() == pytest.approx(base)
    height = dialog.canvas.minimumSize().height()

    zoom.announce(1.5)

    assert dialog.font().pointSizeF() == pytest.approx(base * 1.5)
    assert dialog.canvas.minimumSize().height() > height


def test_double_click_on_a_bar_opens_the_items_url(
    qtbot: Any, opened_urls: list[Any]
) -> None:
    from PySide6.QtCore import QPoint, Qt, QUrl

    payload = _chain()
    dialog = _dialog(qtbot, payload)
    dialog.show()
    qtbot.waitExposed(dialog)
    canvas = dialog.canvas
    box = next(b for b in canvas.chart_layout.boxes if b.key == (R, 2))
    assert box.bar is not None
    point = QPoint(int(box.bar.x + box.bar.w / 2), int(box.bar.y + box.bar.h / 2))

    qtbot.mouseDClick(canvas, Qt.MouseButton.LeftButton, pos=point)

    assert opened_urls == [QUrl(f"https://github.com/{R}/issues/2")]


def test_double_click_off_the_rows_opens_nothing(
    qtbot: Any, opened_urls: list[Any]
) -> None:
    from PySide6.QtCore import QPoint, Qt

    dialog = _dialog(qtbot, _chain())
    dialog.show()
    qtbot.waitExposed(dialog)

    qtbot.mouseDClick(dialog.canvas, Qt.MouseButton.LeftButton, pos=QPoint(2, 2))

    assert not opened_urls


_STATES = ("progress", "waiting", "error", "attention", "done", "other")


def test_notes_list_the_legend(qtbot: Any) -> None:
    from mcp_coder.hub.ui.chart_dialog import COLOURS, notes_html

    del qtbot
    html = notes_html(_chain(), dark=False, closed=False)

    for text in (
        "in progress",
        "waiting",
        "error / needs action",
        "needs attention",
        "done",
        "other",
        "summary span",
        "thick double outline, bold bar text, ◆ = critical path",
        "blocks",
        "link to or from a parent (no effect on steps)",
        "(cycle)",
        "outline = bar in a dependency cycle",
    ):
        assert text in html
    assert "slack" not in html
    assert "neutral" not in html
    assert f"background:{COLOURS['cycle'][0]}" in html
    assert "group no longer open" not in html


@pytest.mark.parametrize("dark", [False, True], ids=["light", "dark"])
def test_notes_have_a_swatch_per_state(qtbot: Any, dark: bool) -> None:
    from mcp_coder.hub.ui.chart_dialog import COLOURS, notes_html

    del qtbot
    html = notes_html(_chain(), dark=dark, closed=False)

    for state in _STATES:
        assert f"background:{COLOURS[state][1 if dark else 0]}" in html


def test_notes_say_when_the_group_is_no_longer_open(qtbot: Any) -> None:
    from mcp_coder.hub.ui.chart_dialog import notes_html

    del qtbot
    assert "group no longer open — not updating" in notes_html(
        _chain(), dark=False, closed=True
    )


def test_notes_light_and_dark_use_different_swatches(qtbot: Any) -> None:
    from mcp_coder.hub.ui.chart_dialog import COLOURS, notes_html

    del qtbot
    light = notes_html(_chain(), dark=False, closed=False)
    dark = notes_html(_chain(), dark=True, closed=False)

    assert light != dark
    assert COLOURS["progress"][0] in light
    assert COLOURS["progress"][1] in dark


def test_notes_list_cycles_and_outside_blockers(qtbot: Any) -> None:
    from mcp_coder.hub.ui.chart_dialog import notes_html

    del qtbot
    payload = _chart(
        issue(R, 10, sub_issues=[ref(R, 1), ref(R, 2), ref(R, 3)]),
        issue(R, 1, blocked_by=[ref(R, 2)]),
        issue(R, 2, blocked_by=[ref(R, 1)]),
        issue(R, 3, blocked_by=[ref(OTHER, 9)]),
    )
    html = notes_html(payload, dark=False, closed=False)

    assert "cycle: #1 ↔ #2" in html
    assert "#3: blocked by #9 (owner/other)" in html


def test_notes_list_a_link_from_an_epic_without_a_bar(qtbot: Any) -> None:
    from mcp_coder.hub.ui.chart_dialog import notes_html

    del qtbot
    payload = _chart(
        issue(R, 10, sub_issues=[ref(R, 7, state="closed")]),
        issue(R, 1, blocked_by=[ref(R, 10)]),
        issue(R, 2, blocked_by=[ref(R, 1)]),
    )
    assert "#10 blocks #1" in notes_html(payload, dark=False, closed=False)


def test_dialog_notes_label_shows_the_notes(qtbot: Any) -> None:
    dialog = _dialog(qtbot, _chain())

    assert "critical path" in dialog.notes.text()


def test_colour_differs_between_light_and_dark(qtbot: Any) -> None:
    from mcp_coder.hub.ui.chart_dialog import COLOURS, colour

    del qtbot
    for role in (
        *_STATES,
        "summary",
        "critical_inner",
        "critical_outer",
        "arrow",
        "cycle",
        "grid",
    ):
        assert role in COLOURS
        assert colour(role, False) != colour(role, True)


def test_every_colour_role_has_a_colour_and_cycle_is_not_critical(
    qtbot: Any,
) -> None:
    from dataclasses import replace

    from mcp_coder.hub.core.chart_layout import colour_role
    from mcp_coder.hub.ui.chart_dialog import COLOURS

    del qtbot
    item = _chain().items[1]
    for state in _STATES:
        assert colour_role(replace(item, state=state)) in COLOURS  # type: ignore[arg-type]
    assert colour_role(replace(item, is_parent=True)) in COLOURS
    assert COLOURS["cycle"] != COLOURS["critical_outer"]


@pytest.mark.parametrize("critical", [False, True], ids=["off", "on"])
def test_bar_font_is_bold_on_the_critical_path_only(qtbot: Any, critical: bool) -> None:
    from dataclasses import replace

    from PySide6.QtGui import QFont

    from mcp_coder.hub.ui.chart_dialog import bar_font

    del qtbot
    item = replace(_chain().items[1], on_critical_path=critical)
    font = QFont()
    font.setBold(False)

    result = bar_font(item, font)

    assert result.bold() is critical
    assert font.bold() is False


@pytest.mark.parametrize("dark", [False, True], ids=["light", "dark"])
def test_canvas_paints_in_both_palettes(qtbot: Any, dark: bool) -> None:
    from mcp_coder.hub.ui.theme import is_dark

    payload = _chart(
        issue(R, 10, sub_issues=[ref(R, 1), ref(R, 2), ref(R, 3), ref(R, 4)]),
        issue(R, 1, blocked_by=[ref(R, 2)]),
        issue(R, 2, blocked_by=[ref(R, 1)]),
        issue(R, 3),
        issue(R, 4, blocked_by=[ref(R, 3), ref(R, 10)]),
    )
    dialog = _dialog(qtbot, payload)
    canvas = dialog.canvas
    canvas.setPalette(_dark_palette() if dark else _light_palette())
    assert is_dark(canvas.palette()) is dark

    image = canvas.grab()

    assert not image.isNull()
    assert image.width() >= canvas.minimumSize().width()


@pytest.mark.parametrize("reason", ["x", "a reason far too long to fit in one bar"])
def test_canvas_paints_reasons_and_critical_outlines(qtbot: Any, reason: str) -> None:
    from dataclasses import replace

    payload = _chain()
    items = tuple(
        replace(item, reason=reason, on_critical_path=True, state="waiting")
        for item in payload.items
    )
    dialog = _dialog(qtbot, replace(payload, items=items))

    image = dialog.canvas.grab()

    assert not image.isNull()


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


# --- handler, DIALOGS reuse, snapshot refresh and registration ---

_CLOSED_NOTE = "group no longer open — not updating"


def _no_run(action_id: str, key: Any, repo: Any) -> None:
    del action_id, key, repo


def _engine(tmp_path: Path) -> FakeEngine:
    return FakeEngine(settings_path=tmp_path / "hub.json")


def _epic_items(
    *extra: tuple[IssueKey, IssueData], first_state: str = "open"
) -> list[tuple[IssueKey, IssueData]]:
    """Epic 10 over the chain 1 -> 2 -> 3 plus ``extra`` children."""
    kids = [ref(R, 1), ref(R, 2), ref(R, 3)] + [ref(key[0], key[1]) for key, _ in extra]
    return [
        issue(R, 10, sub_issues=kids),
        issue(R, 1, state=first_state),
        issue(R, 2, blocked_by=[ref(R, 1, state=first_state)]),
        issue(R, 3, blocked_by=[ref(R, 2)]),
        *extra,
    ]


def _epic_chart(anchor: IssueKey = (R, 1)) -> ChartPayload:
    payload = chart_payload(_snapshot(*_epic_items()), [anchor], make_catalogue())
    assert payload is not None
    return payload


def _open(tmp_path: Path, payload: Any, key: IssueKey | None = (R, 1)) -> None:
    from mcp_coder.hub.ui.chart_dialog import open_dependency_chart

    open_dependency_chart(
        ActionResult(ok=True, payload=payload), key, None, _engine(tmp_path), _no_run
    )


def _refresh(snapshot: HubSnapshot) -> None:
    from mcp_coder.hub.ui import chart_dialog

    chart_dialog._on_snapshot(  # pylint: disable=protected-access
        make_catalogue(), snapshot
    )


def test_handler_opens_one_non_modal_dialog_and_reuses_it(
    qtbot: Any, tmp_path: Path
) -> None:
    from mcp_coder.hub.ui.chart_dialog import DIALOGS

    del qtbot
    _open(tmp_path, _epic_chart())

    assert len(DIALOGS) == 1
    dialog = DIALOGS[0]
    assert not dialog.isModal()
    assert dialog.isVisible()

    second = _epic_chart((R, 3))
    _open(tmp_path, second, (R, 3))

    assert len(DIALOGS) == 1
    assert DIALOGS[0] is dialog
    assert dialog.payload == second


def test_handler_failed_result_opens_nothing(qtbot: Any, tmp_path: Path) -> None:
    from mcp_coder.hub.ui.chart_dialog import DIALOGS, open_dependency_chart

    del qtbot
    open_dependency_chart(
        ActionResult(ok=False, message="no dependency chain in this group"),
        (R, 1),
        None,
        _engine(tmp_path),
        _no_run,
    )

    assert not DIALOGS


def test_handler_wrong_payload_type_raises(qtbot: Any, tmp_path: Path) -> None:
    del qtbot
    with pytest.raises(TypeError):
        _open(tmp_path, "not a chart")


def test_handler_reopens_a_closed_dialog(qtbot: Any, tmp_path: Path) -> None:
    from mcp_coder.hub.ui.chart_dialog import DIALOGS

    del qtbot
    _open(tmp_path, _epic_chart())
    dialog = DIALOGS[0]
    _refresh(_snapshot())
    assert dialog.closed is True
    assert _CLOSED_NOTE in dialog.notes.text()

    _open(tmp_path, _epic_chart((R, 2)), (R, 2))

    assert len(DIALOGS) == 1
    assert DIALOGS[0] is dialog
    assert dialog.closed is False
    assert _CLOSED_NOTE not in dialog.notes.text()


def test_closed_dialog_is_forgotten(qtbot: Any, tmp_path: Path) -> None:
    from mcp_coder.hub.ui.chart_dialog import DIALOGS

    _open(tmp_path, _epic_chart())
    DIALOGS[0].close()

    qtbot.waitUntil(lambda: not DIALOGS, timeout=2000)


def test_row_menu_dependency_chart_opens_the_dialog(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    from PySide6.QtCore import QModelIndex

    from mcp_coder.hub.ui.chart_dialog import DIALOGS

    chart_snapshot = _snapshot(*_epic_items())
    snapshot = make_snapshot(
        rows=[make_row(key=(R, 1))],
        issues=chart_snapshot.issues,
        links=chart_snapshot.links,
    )
    payload = _epic_chart()
    engine = FakeEngine(
        [snapshot],
        FakeActionRunner({"dependency_chart": ActionResult(ok=True, payload=payload)}),
        settings_path=tmp_path / "hub.json",
    )
    window = make_hub_window(engine)
    engine.emit_next()
    qtbot.waitUntil(lambda: window.model.rowCount(QModelIndex()) == 1, timeout=2000)

    menu = window.row_menu(window.model.index(0, 0))
    entry = next(a for a in menu.actions() if a.text() == "Dependency chart")
    entry.trigger()

    qtbot.waitUntil(lambda: len(DIALOGS) == 1, timeout=2000)
    assert DIALOGS[0].payload.group == (R, 10)


def test_snapshot_with_a_changed_group_updates_the_payload(
    qtbot: Any, tmp_path: Path
) -> None:
    from mcp_coder.hub.ui.chart_dialog import DIALOGS

    del qtbot
    _open(tmp_path, _epic_chart())
    dialog = DIALOGS[0]

    _refresh(_snapshot(*_epic_items(issue(R, 4, blocked_by=[ref(R, 3)]))))

    assert (R, 4) in dialog.payload.members
    assert dialog.canvas.payload == dialog.payload
    assert dialog.closed is False


def test_identical_snapshot_keeps_the_payload_object(
    qtbot: Any, tmp_path: Path
) -> None:
    from mcp_coder.hub.ui.chart_dialog import DIALOGS

    del qtbot
    _open(tmp_path, _epic_chart())
    dialog = DIALOGS[0]
    before = dialog.payload

    _refresh(_snapshot(*_epic_items()))

    assert dialog.payload is before


def test_snapshot_keeps_the_done_titles_the_action_loaded(
    qtbot: Any, tmp_path: Path
) -> None:
    from mcp_coder.hub.ui.chart_dialog import DIALOGS

    del qtbot
    kids = [ref(R, 1), ref(R, 2), ref(R, 3), ref(R, 7, state="closed")]
    epic = issue(R, 10, sub_issues=kids)
    _open(tmp_path, _epic_chart())
    dialog = DIALOGS[0]
    DONE_TITLES.clear()
    DONE_TITLES[(R, 7)] = "Seven"
    try:
        _refresh(_snapshot(epic, *_epic_items()[1:]))
    finally:
        DONE_TITLES.clear()

    (done,) = [item for item in dialog.payload.items if item.done]
    assert done.key == (R, 7)
    assert done.title == "Seven"


def test_closed_anchor_follows_the_next_member(qtbot: Any, tmp_path: Path) -> None:
    from mcp_coder.hub.ui.chart_dialog import DIALOGS

    del qtbot
    _open(tmp_path, _epic_chart())
    dialog = DIALOGS[0]

    _refresh(_snapshot(*_epic_items(first_state="closed")))

    assert dialog.closed is False
    assert dialog.payload.anchor == (R, 2)
    assert dialog.payload.group == (R, 10)
    assert (R, 1) not in dialog.payload.members


def test_no_chartable_group_closes_and_ignores_later_snapshots(
    qtbot: Any, tmp_path: Path
) -> None:
    from mcp_coder.hub.ui.chart_dialog import DIALOGS

    del qtbot
    payload = _epic_chart()
    _open(tmp_path, payload)
    dialog = DIALOGS[0]

    _refresh(_snapshot())

    assert dialog.closed is True
    assert dialog.payload is payload
    assert _CLOSED_NOTE in dialog.notes.text()

    _refresh(_snapshot(*_epic_items(issue(R, 4, blocked_by=[ref(R, 3)]))))

    assert dialog.closed is True
    assert dialog.payload is payload


def test_merged_groups_keep_one_dialog(qtbot: Any, tmp_path: Path) -> None:
    from mcp_coder.hub.ui.chart_dialog import DIALOGS

    del qtbot
    separate = _snapshot(
        issue(R, 1),
        issue(R, 2, blocked_by=[ref(R, 1)]),
        issue(R, 3),
        issue(R, 4, blocked_by=[ref(R, 3)]),
    )
    for key in ((R, 1), (R, 3)):
        payload = chart_payload(separate, [key], make_catalogue())
        assert payload is not None
        _open(tmp_path, payload, key)
    assert len(DIALOGS) == 2
    first, second = DIALOGS[0], DIALOGS[1]
    assert first.payload.group != second.payload.group

    _refresh(
        _snapshot(
            issue(R, 1),
            issue(R, 2, blocked_by=[ref(R, 1)]),
            issue(R, 3, blocked_by=[ref(R, 2)]),
            issue(R, 4, blocked_by=[ref(R, 3)]),
        )
    )

    assert len(DIALOGS) == 1
    assert DIALOGS[0] is first
    assert first.payload.group == (R, 1)
    assert set(first.payload.members) == {(R, 1), (R, 2), (R, 3), (R, 4)}
    assert not second.isVisible()


def test_anchor_group_below_two_nodes_closes_even_if_a_member_stays_chartable(
    qtbot: Any, tmp_path: Path
) -> None:
    from mcp_coder.hub.ui.chart_dialog import DIALOGS

    del qtbot
    payload = _chart(
        issue(R, 1),
        issue(R, 2, blocked_by=[ref(R, 1)]),
        issue(R, 3, blocked_by=[ref(R, 2)]),
    )
    assert payload.anchor == (R, 1)
    _open(tmp_path, payload)
    dialog = DIALOGS[0]

    _refresh(_snapshot(issue(R, 1), issue(R, 2), issue(R, 3, blocked_by=[ref(R, 2)])))

    assert dialog.closed is True
    assert dialog.payload is payload
    assert _CLOSED_NOTE in dialog.notes.text()


def test_chart_is_registered_as_ui_action_and_extension() -> None:
    from mcp_coder.hub.ui import extensions
    from mcp_coder.hub.ui.chart_dialog import open_dependency_chart

    assert extensions.UI_ACTIONS["dependency_chart"] is open_dependency_chart
    assert "dependency_chart" in [e.id for e in extensions.UI_EXTENSIONS]
