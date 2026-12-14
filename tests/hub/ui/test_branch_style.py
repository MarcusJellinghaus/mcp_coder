"""Branch arrows: triangle geometry, painting, installation on the window's tree."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")

FUSION_ARROW_LONG_SIDE = 8
"""Fusion's fixed branch arrow is 4 x 8 px."""


def _points(polygon: Any) -> list[Any]:
    return [polygon.at(i) for i in range(polygon.count())]


def _rect(width: float = 40.0, height: float = 40.0) -> Any:
    from PySide6.QtCore import QRectF

    return QRectF(10.0, 20.0, width, height)


# ------------------------------------------------------------------ triangle


def test_closed_triangle_points_right() -> None:
    from mcp_coder.hub.ui.branch_style import triangle

    points = _points(triangle(_rect(), 20, is_open=False))
    assert len(points) == 3
    apex = max(points, key=lambda p: p.x())
    others = [p for p in points if p is not apex]
    assert all(apex.x() > p.x() for p in others)


def test_open_triangle_points_down() -> None:
    from mcp_coder.hub.ui.branch_style import triangle

    points = _points(triangle(_rect(), 20, is_open=True))
    assert len(points) == 3
    apex = max(points, key=lambda p: p.y())
    others = [p for p in points if p is not apex]
    assert all(apex.y() > p.y() for p in others)


@pytest.mark.parametrize("is_open", [False, True])
def test_triangle_inside_rect_and_centred(is_open: bool) -> None:
    from mcp_coder.hub.ui.branch_style import triangle

    rect = _rect()
    box = triangle(rect, 20, is_open).boundingRect()
    assert rect.contains(box)
    assert box.center().x() == pytest.approx(rect.center().x())
    assert box.center().y() == pytest.approx(rect.center().y())


@pytest.mark.parametrize("is_open", [False, True])
def test_triangle_grows_with_font_height(is_open: bool) -> None:
    from mcp_coder.hub.ui.branch_style import triangle

    small = triangle(_rect(), 10, is_open).boundingRect()
    large = triangle(_rect(), 30, is_open).boundingRect()
    assert large.width() > small.width()
    assert large.height() > small.height()


@pytest.mark.parametrize("is_open", [False, True])
def test_tiny_rect_clamps_triangle(is_open: bool) -> None:
    from mcp_coder.hub.ui.branch_style import triangle

    rect = _rect(6.0, 6.0)
    box = triangle(rect, 100, is_open).boundingRect()
    assert rect.contains(box)
    assert max(box.width(), box.height()) <= 4.0


def test_degenerate_rect_gives_empty_triangle() -> None:
    from mcp_coder.hub.ui.branch_style import triangle

    box = triangle(_rect(1.0, 1.0), 20, is_open=False).boundingRect()
    assert box.width() == 0
    assert box.height() == 0


# ------------------------------------------------------------------ painting


def _paint(children: bool, pixel_size: int | None = None, side: int = 60) -> Any:
    """Paint ``PE_IndicatorBranch`` into a white ``side`` x ``side`` image."""
    from PySide6.QtGui import QColor, QFont, QFontMetrics, QImage, QPainter
    from PySide6.QtWidgets import QStyle, QStyleOption, QTreeView

    from mcp_coder.hub.ui.branch_style import BranchArrowStyle

    style = BranchArrowStyle()
    image = QImage(side, side, QImage.Format.Format_ARGB32)
    image.fill(QColor("white"))
    view = QTreeView()
    option = QStyleOption()
    option.initFrom(view)
    option.rect = image.rect()
    if pixel_size is not None:
        font = QFont(view.font())
        font.setPixelSize(pixel_size)
        option.fontMetrics = QFontMetrics(font)
    state = QStyle.StateFlag.State_Enabled
    if children:
        state |= QStyle.StateFlag.State_Children
    option.state = state
    painter = QPainter(image)
    try:
        style.drawPrimitive(QStyle.PrimitiveElement.PE_IndicatorBranch, option, painter)
    finally:
        painter.end()
    return image


def _ink_box(image: Any) -> tuple[int, int]:
    """Width and height of the bounding box of the non-white pixels."""
    xs: list[int] = []
    ys: list[int] = []
    for y in range(image.height()):
        for x in range(image.width()):
            if image.pixelColor(x, y).name() != "#ffffff":
                xs.append(x)
                ys.append(y)
    if not xs:
        return (0, 0)
    return (max(xs) - min(xs) + 1, max(ys) - min(ys) + 1)


@pytest.mark.usefixtures("qapp")
def test_node_with_children_gets_a_marker() -> None:
    assert _ink_box(_paint(children=True)) != (0, 0)


@pytest.mark.usefixtures("qapp")
def test_leaf_gets_nothing() -> None:
    assert _ink_box(_paint(children=False)) == (0, 0)


@pytest.mark.usefixtures("qapp")
def test_marker_is_sized_from_the_option_font() -> None:
    small = _ink_box(_paint(children=True, pixel_size=8, side=120))
    large = _ink_box(_paint(children=True, pixel_size=60, side=120))
    assert max(large) > max(small)
    assert max(large) > FUSION_ARROW_LONG_SIDE


@pytest.mark.usefixtures("qapp")
def test_style_has_fusion_base() -> None:
    from mcp_coder.hub.ui.branch_style import BranchArrowStyle

    assert BranchArrowStyle().baseStyle().name().lower() == "fusion"


# ------------------------------------------------------------------ window


def test_window_tree_uses_branch_style(make_hub_window: Callable[..., Any]) -> None:
    from mcp_coder.hub.ui.branch_style import BranchArrowStyle
    from mcp_coder.hub.ui.filter_header import FilterHeaderStyle

    window = make_hub_window()
    style = window.tree.style()
    assert isinstance(style, BranchArrowStyle)
    assert style.baseStyle().name().lower() == "fusion"
    assert isinstance(window.tree.header().style(), FilterHeaderStyle)
