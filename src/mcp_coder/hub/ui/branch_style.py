"""Tree style drawing ▸/▾ branch indicators sized to the font.

Fusion's branch arrow is a fixed 4 x 8 px glyph that gets lost at larger zoom
levels. ``BranchArrowStyle`` draws a filled triangle sized from the option's
font instead, clamped to the indicator slot, in the palette's text colour
(highlighted text on selected rows). Leaves draw nothing: no marker, no lines.
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPainter, QPalette, QPolygonF
from PySide6.QtWidgets import QProxyStyle, QStyle, QStyleOption, QWidget

__all__ = ["BranchArrowStyle", "triangle"]

_SIZE_PER_FONT_HEIGHT = 0.6
"""Long side of the triangle relative to the font height."""
_SHORT_SIDE_RATIO = 0.6
"""Short side of the triangle relative to its long side."""
_SLOT_MARGIN = 2.0
"""Pixels the triangle's long side stays below the slot's width and height."""


def triangle(rect: QRectF, font_height: int, is_open: bool) -> QPolygonF:
    """Return a ▾ (open) or ▸ triangle centred in ``rect``.

    The long side is sized from ``font_height`` and clamped so the triangle
    fits inside ``rect``; a rect too small for any triangle gives a
    zero-sized one.
    """
    size = max(
        0.0,
        min(
            font_height * _SIZE_PER_FONT_HEIGHT,
            rect.width() - _SLOT_MARGIN,
            rect.height() - _SLOT_MARGIN,
        ),
    )
    short = size * _SHORT_SIDE_RATIO
    centre = rect.center()
    if is_open:
        left = centre.x() - size / 2
        top = centre.y() - short / 2
        return QPolygonF(
            [
                QPointF(left, top),
                QPointF(left + size, top),
                QPointF(centre.x(), top + short),
            ]
        )
    left = centre.x() - short / 2
    top = centre.y() - size / 2
    return QPolygonF(
        [
            QPointF(left, top),
            QPointF(left + short, centre.y()),
            QPointF(left, top + size),
        ]
    )


class BranchArrowStyle(QProxyStyle):
    """Fusion with ▸/▾ branch indicators sized to the font."""

    def __init__(self) -> None:
        # The base is named explicitly: a base-less QProxyStyle resolves to the
        # desktop style (windowsvista) and never follows the app's Fusion. A
        # named base is the proxy's own style, so no ownership issue.
        super().__init__("Fusion")

    def drawPrimitive(  # pylint: disable=invalid-name  # Qt override
        self,
        element: QStyle.PrimitiveElement,
        option: QStyleOption,
        painter: QPainter,
        widget: QWidget | None = None,
    ) -> None:
        """Draw a font-sized triangle for nodes with children, nothing for leaves."""
        if element != QStyle.PrimitiveElement.PE_IndicatorBranch:
            super().drawPrimitive(element, option, painter, widget)
            return
        state = option.state
        if not state & QStyle.StateFlag.State_Children:
            return
        role = (
            QPalette.ColorRole.HighlightedText
            if state & QStyle.StateFlag.State_Selected
            else QPalette.ColorRole.Text
        )
        polygon = triangle(
            QRectF(option.rect),
            option.fontMetrics.height(),
            bool(state & QStyle.StateFlag.State_Open),
        )
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(option.palette.color(role))
        painter.drawPolygon(polygon)
        painter.restore()
