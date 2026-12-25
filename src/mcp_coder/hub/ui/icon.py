"""Drawing of the hub's app icon: ``AI`` above ``>_`` on a dark rounded square.

Every size is drawn on its own from pixel data, with shapes only and no system
font, so small sizes stay sharp and look the same on every platform. Pixel
rectangles are filled without antialiasing; diagonals (the large ``A`` and
``>``) and the rounded square are antialiased.
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap, QPolygonF

__all__ = [
    "APP_CURSOR",
    "APP_MARK",
    "APP_SIZES",
    "BORDER",
    "MARKS",
    "SQUARE",
    "Mark",
    "app_icon",
    "app_pixmap",
    "paint_mark",
    "paint_square",
]

SQUARE = "#0c0c0c"
"""Fill of the rounded square."""

BORDER = "#6e6e6e"
"""Thin border drawn inside the square's edge."""

APP_MARK = "#ffffff"
"""``AI`` and ``>`` of the app icon."""

APP_CURSOR = "#3ddc84"
"""``_`` of the app icon."""

APP_SIZES = (16, 20, 24, 32, 36, 48, 256)
"""Sizes drawn into the app icon."""

_A_PIXEL_MAX_HEIGHT = 17
"""An ``A`` up to this height is drawn from pixel rows; taller ones get diagonals."""

_GT_PIXEL_MAX_HEIGHT = 11
"""A ``>`` up to this height is drawn from pixel rows; taller ones are a polygon."""


@dataclass(frozen=True)
class Mark:
    """Pixel geometry of the mark at one size, from the approved design sheets."""

    a: tuple[int, int, int, int]
    """x, y, w, h of the ``A``; the ``I`` shares y and h."""
    stem: int
    """Stem width of ``A`` and ``I``."""
    bar: int
    """Thickness of the top and middle bar of a pixel ``A``."""
    gap: int
    """Space between ``A`` and ``I``."""
    gt: tuple[int, int, int, int]
    """x, y, w, h of the ``>``."""
    thickness: int
    """Stroke of the ``>``."""
    cursor: tuple[int, int, int]
    """x, w, h of the ``_``; it ends at the bottom of the ``>``."""


MARKS: dict[int, Mark] = {
    16: Mark((3, 2, 6, 6), 2, 1, 2, (3, 9, 4, 5), 2, (8, 5, 1)),
    20: Mark((4, 2, 7, 8), 2, 2, 3, (4, 11, 5, 7), 2, (10, 6, 2)),
    24: Mark((4, 3, 9, 9), 3, 2, 3, (4, 13, 7, 9), 3, (12, 7, 2)),
    32: Mark((6, 4, 12, 12), 3, 3, 4, (6, 18, 8, 11), 3, (16, 9, 3)),
    36: Mark((7, 4, 14, 14), 4, 3, 4, (7, 21, 10, 12), 4, (18, 11, 3)),
    48: Mark((9, 6, 19, 18), 5, 4, 5, (9, 27, 13, 15), 5, (24, 14, 4)),
    256: Mark((48, 34, 96, 92), 24, 24, 32, (48, 144, 70, 80), 28, (128, 80, 22)),
}
"""Mark geometry per drawn size."""


def paint_square(painter: QPainter, size: int) -> None:
    """Paint the rounded square of ``size`` px with its border inside the edge."""
    border = max(1, round(size / 32))
    radius = size * 0.16
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(BORDER))
    painter.drawRoundedRect(QRectF(0, 0, size, size), radius, radius)
    inner = radius - border
    painter.setBrush(QColor(SQUARE))
    painter.drawRoundedRect(
        QRectF(border, border, size - 2 * border, size - 2 * border), inner, inner
    )


def _paint_a(painter: QPainter, mark: Mark, colour: QColor) -> None:
    """Paint the ``A``: pixel stems and bars when small, diagonals when tall."""
    x, y, w, h = mark.a
    s = mark.stem
    if h <= _A_PIXEL_MAX_HEIGHT:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        cut = max(1, s // 2)
        painter.fillRect(x, y + cut, s, h - cut, colour)
        painter.fillRect(x + w - s, y + cut, s, h - cut, colour)
        painter.fillRect(x + cut, y, w - 2 * cut, mark.bar, colour)
        painter.fillRect(x, y + round(0.55 * h), w, mark.bar, colour)
        return
    m = x + w / 2
    polygon = QPolygonF(
        [
            QPointF(x, y + h),
            QPointF(m - 0.62 * s, y),
            QPointF(m + 0.62 * s, y),
            QPointF(x + w, y + h),
            QPointF(x + w - 1.12 * s, y + h),
            QPointF(m, y + 1.05 * s),
            QPointF(x + 1.12 * s, y + h),
        ]
    )
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(colour)
    painter.drawPolygon(polygon)
    painter.fillRect(
        QRectF(x + 0.20 * w, y + round(0.60 * h), 0.60 * w, 0.85 * s), colour
    )


def _paint_gt(painter: QPainter, mark: Mark, colour: QColor, shift: int) -> None:
    """Paint the ``>``, moved ``shift`` px to the left."""
    x, y, w, h = mark.gt
    t = mark.thickness
    x -= shift
    if h <= _GT_PIXEL_MAX_HEIGHT:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        for i in range(h):
            painter.fillRect(x + min(i, h - 1 - i), y + i, t, 1, colour)
        return
    polygon = QPolygonF(
        [
            QPointF(x, y),
            QPointF(x + t, y),
            QPointF(x + w, y + h / 2),
            QPointF(x + t, y + h),
            QPointF(x, y + h),
            QPointF(x + w - t, y + h / 2),
        ]
    )
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(colour)
    painter.drawPolygon(polygon)


def paint_mark(
    painter: QPainter,
    size: int,
    mark: QColor,
    cursor: QColor | None,
    gt_shift: int = 0,
) -> None:
    """Paint ``AI`` above ``>_`` at ``size`` px.

    ``cursor=None`` leaves out the ``_`` (a badge takes its place);
    ``gt_shift`` moves the ``>`` that many pixels to the left.
    """
    geometry = MARKS[size]
    _paint_a(painter, geometry, mark)
    _, ay, aw, ah = geometry.a
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    painter.fillRect(geometry.a[0] + aw + geometry.gap, ay, geometry.stem, ah, mark)
    _paint_gt(painter, geometry, mark, gt_shift)
    if cursor is not None:
        cx, cw, ch = geometry.cursor
        bottom = geometry.gt[1] + geometry.gt[3]
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        painter.fillRect(cx, bottom - ch, cw, ch, cursor)


def app_pixmap(size: int) -> QPixmap:
    """Return the app icon drawn at ``size`` px (one of ``APP_SIZES``)."""
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    try:
        paint_square(painter, size)
        paint_mark(painter, size, QColor(APP_MARK), QColor(APP_CURSOR))
    finally:
        painter.end()
    return pixmap


def app_icon() -> QIcon:
    """Return one ``QIcon`` holding the app icon at every size of ``APP_SIZES``."""
    icon = QIcon()
    for size in APP_SIZES:
        icon.addPixmap(app_pixmap(size))
    return icon
