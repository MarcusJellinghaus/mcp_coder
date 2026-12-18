"""Header filter glyphs: painting, clicks, highlight, View menu, state, real-engine flow."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.hub.core import footer
from mcp_coder.hub.core.columns import COLUMNS
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.results import SourceResult
from tests.hub.builders import issue_facts, make_registry, make_snapshot
from tests.hub.fakes import EngineFactory, FakeEngine, FakeSource

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")

IDS = [c.id for c in sorted(COLUMNS, key=lambda c: c.order)]
REPO_COL = IDS.index("repo")
STATUS_COL = IDS.index("status")
TITLE_COL = IDS.index("title")

Builder = Callable[..., Any]


def _shown(qtbot: Any, window: Any) -> Any:
    """Show ``window`` wide enough for every section and paint the header."""
    window.resize(1600, 700)
    window.show()
    qtbot.waitExposed(window)
    header = window.tree.header()
    viewport = header.viewport()

    def painted() -> bool:
        # The header lays out its sections from the event loop after showing.
        viewport.repaint()
        return bool(_style(window).icon_rects)

    qtbot.waitUntil(painted, timeout=2000)
    return header


def _open(qtbot: Any, make_hub_window: Builder, engine: Any = None) -> Any:
    window = make_hub_window(engine)
    _shown(qtbot, window)
    return window


def _style(window: Any) -> Any:
    from mcp_coder.hub.ui.filter_header import FilterHeaderStyle

    style = window.tree.header().style()
    assert isinstance(style, FilterHeaderStyle)
    return style


def _click(qtbot: Any, window: Any, pos: Any) -> None:
    from PySide6.QtCore import Qt

    qtbot.mouseClick(
        window.tree.header().viewport(), Qt.MouseButton.LeftButton, pos=pos
    )


def _glyph(window: Any, section: int) -> Any:
    return _style(window).icon_rects[section].center()


def _label_centre(window: Any, section: int) -> Any:
    from PySide6.QtCore import QPoint

    from mcp_coder.hub.ui.filter_header import ICON_WIDTH

    header = window.tree.header()
    x = header.sectionViewportPosition(section)
    width = header.sectionSize(section) - ICON_WIDTH
    return QPoint(x + width // 2, header.height() // 2)


def _popup(qtbot: Any, window: Any) -> Any:
    from mcp_coder.hub.ui.filter_popup import FilterPopup

    qtbot.waitUntil(lambda: window.findChild(FilterPopup) is not None, timeout=2000)
    popup = window.findChild(FilterPopup)
    qtbot.waitUntil(popup.isVisible, timeout=2000)
    return popup


def _no_click(_section: int, _pos: Any) -> None:
    """Click callback that ignores the click."""


@pytest.mark.usefixtures("qapp")
def test_style_has_fusion_base() -> None:
    from mcp_coder.hub.ui.filter_header import FilterHeaderStyle

    style = FilterHeaderStyle(COLUMNS, _no_click)
    assert style.baseStyle().name().lower() == "fusion"


MAGENTA = "#ff00ff"


def _paint_section(position: Any) -> Any:
    """Paint one header section 100 x 30 into a white image; return the image."""
    from PySide6.QtCore import QRect
    from PySide6.QtGui import QColor, QImage, QPainter, QPalette
    from PySide6.QtWidgets import QStyle, QStyleOptionHeader

    from mcp_coder.hub.ui.filter_header import FilterHeaderStyle

    style = FilterHeaderStyle(COLUMNS, _no_click)
    image = QImage(100, 30, QImage.Format.Format_ARGB32)
    image.fill(QColor("white"))
    option = QStyleOptionHeader()
    option.rect = QRect(0, 0, 100, 30)
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Mid, QColor(MAGENTA))
    option.palette = palette
    option.position = position
    painter = QPainter(image)
    try:
        style.drawControl(QStyle.ControlElement.CE_HeaderSection, option, painter)
    finally:
        painter.end()
    return image


def _pixel(image: Any, x: int, y: int) -> str:
    return str(image.pixelColor(x, y).name())


@pytest.mark.usefixtures("qapp")
def test_separator_drawn_inside_the_inset() -> None:
    from PySide6.QtWidgets import QStyleOptionHeader

    image = _paint_section(QStyleOptionHeader.SectionPosition.Middle)
    assert _pixel(image, 99, 15) == MAGENTA
    assert _pixel(image, 99, 1) != MAGENTA
    assert _pixel(image, 99, 28) != MAGENTA


@pytest.mark.usefixtures("qapp")
@pytest.mark.parametrize("position", ["End", "OnlyOneSection"])
def test_no_separator_after_the_last_section(position: str) -> None:
    from PySide6.QtWidgets import QStyleOptionHeader

    image = _paint_section(getattr(QStyleOptionHeader.SectionPosition, position))
    assert _pixel(image, 99, 15) != MAGENTA


def _paint_label(filtered: bool) -> tuple[Any, Any]:
    """Paint the repo section's label 100 x 30 into a white image.

    The option palette's ``Link`` is magenta; ``filtered`` puts the repo column
    in ``style.active``. Returns the image and the glyph rect.
    """
    from PySide6.QtCore import QRect
    from PySide6.QtGui import QColor, QImage, QPainter, QPalette
    from PySide6.QtWidgets import QStyle, QStyleOptionHeader

    from mcp_coder.hub.ui.filter_header import FilterHeaderStyle

    # Sorted like the window's sections, so REPO_COL is the repo column.
    style = FilterHeaderStyle(sorted(COLUMNS, key=lambda c: c.order), _no_click)
    if filtered:
        style.active = {"repo"}
    image = QImage(100, 30, QImage.Format.Format_ARGB32)
    image.fill(QColor("white"))
    option = QStyleOptionHeader()
    option.rect = QRect(0, 0, 100, 30)
    option.section = REPO_COL
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Link, QColor(MAGENTA))
    option.palette = palette
    painter = QPainter(image)
    try:
        style.drawControl(QStyle.ControlElement.CE_HeaderLabel, option, painter)
    finally:
        painter.end()
    return image, style.icon_rects[REPO_COL]


def _has_magenta(image: Any, rect: Any) -> bool:
    """Whether some pixel in ``rect`` is magenta-ish (tolerant of anti-aliasing)."""
    for x in range(rect.left(), rect.right() + 1):
        for y in range(rect.top(), rect.bottom() + 1):
            colour = image.pixelColor(x, y)
            if colour.red() > 200 and colour.blue() > 200 and colour.green() < 60:
                return True
    return False


@pytest.mark.usefixtures("qapp")
@pytest.mark.parametrize("filtered", [True, False], ids=["filtered", "plain"])
def test_filtered_glyph_uses_the_palette_link_colour(filtered: bool) -> None:
    image, glyph = _paint_label(filtered)
    assert _has_magenta(image, glyph) is filtered


def test_glyphs_are_painted_for_the_filterable_columns(
    qtbot: Any, make_hub_window: Builder
) -> None:
    window = _open(qtbot, make_hub_window)
    sections = _style(window).icon_rects
    assert {IDS[section] for section in sections} == {
        "repo",
        "status",
        "blocked_by",
        "pr",
        "jenkins",
        "session",
        "turn",
    }


def test_glyph_click_opens_popup_without_sorting(
    qtbot: Any, make_hub_window: Builder
) -> None:
    window = _open(qtbot, make_hub_window)
    header = window.tree.header()
    before = header.sortIndicatorSection()

    _click(qtbot, window, _glyph(window, REPO_COL))

    assert _popup(qtbot, window).isVisible()
    assert header.sortIndicatorSection() == before


def test_label_click_sorts(qtbot: Any, make_hub_window: Builder) -> None:
    from mcp_coder.hub.ui.filter_popup import FilterPopup

    window = _open(qtbot, make_hub_window)
    _click(qtbot, window, _label_centre(window, REPO_COL))
    assert window.tree.header().sortIndicatorSection() == REPO_COL
    assert window.findChild(FilterPopup) is None


@pytest.mark.parametrize(
    ("col", "descending"),
    [(REPO_COL, False), (STATUS_COL, True)],
    ids=["repo ascending", "status descending"],
)
def test_first_label_click_sort_order(
    qtbot: Any, make_hub_window: Builder, col: int, descending: bool
) -> None:
    from PySide6.QtCore import Qt

    expected = (
        Qt.SortOrder.DescendingOrder if descending else Qt.SortOrder.AscendingOrder
    )
    window = _open(qtbot, make_hub_window)
    header = window.tree.header()
    _click(qtbot, window, _label_centre(window, col))
    assert header.sortIndicatorSection() == col
    assert header.sortIndicatorOrder() == expected


def test_right_press_on_glyph_passes_through(
    qtbot: Any, make_hub_window: Builder
) -> None:
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QMouseEvent

    window = _open(qtbot, make_hub_window)
    viewport = window.tree.header().viewport()
    pos = QPointF(_glyph(window, REPO_COL))
    event = QMouseEvent(
        QEvent.Type.MouseButtonPress,
        pos,
        QPointF(viewport.mapToGlobal(pos.toPoint())),
        Qt.MouseButton.RightButton,
        Qt.MouseButton.RightButton,
        Qt.KeyboardModifier.NoModifier,
    )
    assert _style(window).eventFilter(viewport, event) is False


def test_release_on_glyph_after_press_elsewhere_passes_through(
    qtbot: Any, make_hub_window: Builder
) -> None:
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QMouseEvent

    from mcp_coder.hub.ui.filter_popup import FilterPopup

    window = _open(qtbot, make_hub_window)
    viewport = window.tree.header().viewport()

    def event(kind: QEvent.Type, point: Any) -> QMouseEvent:
        pos = QPointF(point)
        return QMouseEvent(
            kind,
            pos,
            QPointF(viewport.mapToGlobal(point)),
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )

    style = _style(window)
    press = event(QEvent.Type.MouseButtonPress, _label_centre(window, REPO_COL))
    release = event(QEvent.Type.MouseButtonRelease, _glyph(window, REPO_COL))
    assert style.eventFilter(viewport, press) is False
    assert style.eventFilter(viewport, release) is False
    assert window.findChild(FilterPopup) is None


def test_highlight_follows_snapshots(
    qtbot: Any, make_hub_window: Builder, tmp_path: Path
) -> None:
    filtered = make_snapshot(column_filters={"repo": ("b",)})
    plain = make_snapshot()
    engine = FakeEngine([filtered, plain], settings_path=tmp_path / "hub.json")
    window = _open(qtbot, make_hub_window, engine)
    style = _style(window)

    engine.emit_next()
    qtbot.waitUntil(lambda: window.model.snapshot is filtered, timeout=2000)
    assert style.active == {"repo"}

    engine.emit_next()
    qtbot.waitUntil(lambda: window.model.snapshot is plain, timeout=2000)
    assert style.active == set()


def test_header_repaints_only_on_filter_changes(
    qtbot: Any,
    make_hub_window: Builder,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first = make_snapshot(column_filters={"repo": ("b",)})
    same = make_snapshot(column_filters={"repo": ("c",)})
    other = make_snapshot(column_filters={"status": ("x",)})
    engine = FakeEngine([first, same, other], settings_path=tmp_path / "hub.json")
    window = _open(qtbot, make_hub_window, engine)
    style = _style(window)
    updates: list[None] = []
    monkeypatch.setattr(
        window.tree.header().viewport(), "update", lambda: updates.append(None)
    )

    engine.emit_next()
    qtbot.waitUntil(lambda: window.model.snapshot is first, timeout=2000)
    assert len(updates) == 1
    assert style.active == {"repo"}

    engine.emit_next()
    qtbot.waitUntil(lambda: window.model.snapshot is same, timeout=2000)
    assert len(updates) == 1

    engine.emit_next()
    qtbot.waitUntil(lambda: window.model.snapshot is other, timeout=2000)
    assert len(updates) == 2
    assert style.active == {"status"}


def test_view_menu_clears_all_filters(qtbot: Any, make_hub_window: Builder) -> None:
    window = _open(qtbot, make_hub_window)
    entry = next(
        a for a in window.menu("View").actions() if a.text() == "Clear all filters"
    )
    entry.trigger()
    assert window.engine.column_filters_set == [{}]


def test_table_state_still_restores(
    qtbot: Any, make_hub_window: Builder, tmp_path: Path
) -> None:
    from PySide6.QtCore import Qt

    path = tmp_path / "state_hub.json"
    first = _open(qtbot, make_hub_window, FakeEngine(settings_path=path))
    first.tree.sortByColumn(TITLE_COL, Qt.SortOrder.DescendingOrder)
    first.tree.setColumnWidth(REPO_COL, 211)
    first.tree.setColumnHidden(STATUS_COL, True)
    first.save_table()

    second = _open(qtbot, make_hub_window, FakeEngine(settings_path=path))
    header = second.tree.header()
    assert header.sortIndicatorSection() == TITLE_COL
    assert header.sortIndicatorOrder() == Qt.SortOrder.DescendingOrder
    assert second.tree.columnWidth(REPO_COL) == 211
    assert second.tree.isColumnHidden(STATUS_COL)


# ------------------------------------------------------------ real engine


def _listed(window: Any, key: tuple[str, int]) -> bool:
    return bool(window.model.index_of(key).isValid())


A_ROW = ("owner/a", 1)
B_ROW = ("owner/b", 2)


def _real_window(qtbot: Any, engine_factory: EngineFactory) -> tuple[Any, Any]:
    from mcp_coder.hub.ui.adapter import QtSnapshotBridge
    from mcp_coder.hub.ui.main_window import HubMainWindow

    bridge = QtSnapshotBridge()
    engine = engine_factory(
        repos=make_registry("a", "b"),
        sources=[
            FakeSource(
                result=SourceResult(
                    issues=issue_facts(1, repo="owner/a")
                    | issue_facts(2, repo="owner/b")
                )
            )
        ],
        columns=COLUMNS,
        segments=footer.SEGMENTS,
        on_snapshot=bridge.on_snapshot,
    )
    window = HubMainWindow(engine, bridge, HubOptions())
    qtbot.addWidget(window)
    _shown(qtbot, window)
    engine.start()
    qtbot.waitUntil(
        lambda: _listed(window, A_ROW) and _listed(window, B_ROW), timeout=5000
    )
    _shown(qtbot, window)
    return window, engine


def _filter_out_repo_b(qtbot: Any, window: Any) -> None:
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QDialogButtonBox

    from mcp_coder.hub.ui.filter_popup import VALUE_ROLE

    _click(qtbot, window, _glyph(window, REPO_COL))
    popup = _popup(qtbot, window)
    items = [popup.values.item(i) for i in range(popup.values.count())]
    item_b = next(i for i in items if i.data(VALUE_ROLE) == "b")
    item_b.setCheckState(Qt.CheckState.Unchecked)
    popup.buttons.button(QDialogButtonBox.StandardButton.Ok).click()
    qtbot.waitUntil(
        lambda: _listed(window, A_ROW) and not _listed(window, B_ROW), timeout=5000
    )


def _footer_texts(window: Any) -> list[str]:
    from PySide6.QtWidgets import QLabel

    return [label.text() for label in window.statusBar().findChildren(QLabel)]


def test_real_engine_filter_flow(qtbot: Any, engine_factory: EngineFactory) -> None:
    window, engine = _real_window(qtbot, engine_factory)

    _filter_out_repo_b(qtbot, window)

    assert engine.settings.get("column_filters") == {"repo": ["b"]}
    qtbot.waitUntil(lambda: "1 filter active" in _footer_texts(window), timeout=5000)
    assert _style(window).active == {"repo"}


def test_hidden_column_keeps_its_filter(
    qtbot: Any, engine_factory: EngineFactory
) -> None:
    window, engine = _real_window(qtbot, engine_factory)
    _filter_out_repo_b(qtbot, window)

    window.tree.setColumnHidden(REPO_COL, True)
    engine.set_view_mode(engine.snapshot.view_mode.id).result(5)
    republished = engine.snapshot
    qtbot.waitUntil(lambda: window.model.snapshot is republished, timeout=5000)

    assert _listed(window, A_ROW)
    assert not _listed(window, B_ROW)
    assert engine.snapshot.column_filters == {"repo": ("b",)}
