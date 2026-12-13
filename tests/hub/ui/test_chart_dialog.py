"""Chart dialog: canvas, notes, zoom and double-click of a dependency chart."""

from __future__ import annotations

from typing import Any

import pytest

from mcp_coder.hub.core.dependency_chart import ChartPayload, chart_payload
from mcp_coder.hub.core.links import build_links, build_work_groups
from mcp_coder.hub.core.links_work_order import build_work_order
from mcp_coder.hub.core.model import HubSnapshot, IssueKey
from mcp_coder.mcp_workspace_github import IssueData
from tests.hub.builders import make_catalogue, make_registry, make_snapshot
from tests.hub.builders import make_linked_issue as issue
from tests.hub.builders import make_ref as ref

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")

R = "owner/repo"
OTHER = "owner/other"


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


def test_notes_list_the_legend(qtbot: Any) -> None:
    from mcp_coder.hub.ui.chart_dialog import notes_html

    del qtbot
    html = notes_html(_chain(), dark=False, closed=False)

    for text in (
        "critical path",
        "has slack",
        "no slack, off the critical path",
        "summary span",
        "blocks",
        "link to or from a parent (no effect on steps)",
        "(cycle)",
    ):
        assert text in html
    assert "group no longer open" not in html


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
    assert COLOURS["critical"][0] in light
    assert COLOURS["critical"][1] in dark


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
    for role in ("critical", "slack", "neutral", "summary", "arrow", "cycle", "grid"):
        assert role in COLOURS
        assert colour(role, False) != colour(role, True)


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
