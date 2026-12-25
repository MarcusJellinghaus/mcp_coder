"""Drawing of the hub's icons: ``AI`` above ``>_`` on a dark rounded square.

The app icon draws the mark white with a green ``_``. The tray icon draws it
grey; a coloured badge for the worst attention level takes the place of the
``_``: a dot, or for red and dark red with rows to count, the count.

Every size is drawn on its own from pixel data, with shapes only and no system
font, so small sizes stay sharp and look the same on every platform. Pixel
rectangles are filled without antialiasing; diagonals (the large ``A`` and
``>``), the rounded square, the badge and the outline digits are antialiased.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QIcon,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
)

from ..core.model import Attention

__all__ = [
    "APP_CURSOR",
    "APP_MARK",
    "APP_SIZES",
    "BADGE_COLOURS",
    "BORDER",
    "DARK_RED",
    "F3X5",
    "F4X6",
    "F6X9",
    "MARKS",
    "OUTLINE",
    "RED",
    "SQUARE",
    "TRAY_MARK",
    "TRAY_SIZES",
    "YELLOW",
    "Mark",
    "app_icon",
    "app_pixmap",
    "badge_text",
    "paint_mark",
    "paint_square",
    "tray_icon",
    "tray_pixmap",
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

TRAY_MARK = "#9a9a9a"
"""Mark of the tray icon, ``_`` included when no badge shows."""

YELLOW = "#ffc83d"
"""Badge of a yellow level."""

RED = "#ff5f56"
"""Badge of a red level."""

DARK_RED = "#9b0000"
"""Badge of a dark red level."""

TRAY_SIZES = (16, 20, 24, 32, 36)
"""Sizes drawn into the tray icon; Qt scales larger requests up from 36 px."""

BADGE_COLOURS: dict[Attention, tuple[str, str]] = {
    Attention.YELLOW: (YELLOW, ""),
    Attention.RED: (RED, "#000000"),
    Attention.DARK_RED: (DARK_RED, "#ffffff"),
}
"""Badge fill and number colour per level; levels missing here show no badge.

Yellow never shows a number, so it has no number colour.
"""

# Digit data from the approved design sheets, kept in their layout.
# Bitmaps: ``/`` separates pixel rows, ``X`` is a set pixel.
# fmt: off
F3X5 = {
    "1": ".X./XX./.X./.X./XXX", "2": "XXX/..X/XXX/X../XXX",
    "3": "XXX/..X/.XX/..X/XXX", "4": "X.X/X.X/XXX/..X/..X",
    "5": "XXX/X../XXX/..X/XXX", "6": "XXX/X../XXX/X.X/XXX",
    "7": "XXX/..X/..X/.X./.X.", "8": "XXX/X.X/XXX/X.X/XXX",
    "9": "XXX/X.X/XXX/..X/XXX", "+": ".../.X./XXX/.X./...",
}
"""3x5 bitmap digits of the 16 px badge."""

F4X6 = {
    "1": ".X./XX./.X./.X./.X./XXX", "2": ".XX./X..X/...X/..X./.X../XXXX",
    "3": "XXX./...X/.XX./...X/...X/XXX.", "4": "..X./.XX./X.X./XXXX/..X./..X.",
    "5": "XXXX/X.../XXX./...X/...X/XXX.", "6": ".XX./X.../XXX./X..X/X..X/.XX.",
    "7": "XXXX/...X/..X./..X./.X../.X..", "8": ".XX./X..X/.XX./X..X/X..X/.XX.",
    "9": ".XX./X..X/X..X/.XXX/...X/.XX.", "+": ".../.../.X./XXX/.X./...",
}
"""4x6 bitmap digits of the 20 px badge."""

F6X9 = {
    "1": "..XX/.XXX/XXXX/..XX/..XX/..XX/..XX/..XX/..XX",
    "2": ".XXXX./XX..XX/....XX/....XX/...XX./..XX../.XX.../XX..../XXXXXX",
    "3": ".XXXX./XX..XX/....XX/....XX/..XXX./....XX/....XX/XX..XX/.XXXX.",
    "4": "....XX/...XXX/..XXXX/.XX.XX/XX..XX/XX..XX/XXXXXX/....XX/....XX",
    "5": "XXXXXX/XX..../XX..../XXXXX./....XX/....XX/....XX/XX..XX/.XXXX.",
    "6": ".XXXX./XX..XX/XX..../XX..../XXXXX./XX..XX/XX..XX/XX..XX/.XXXX.",
    "7": "XXXXXX/....XX/....XX/...XX./...XX./..XX../..XX../.XX.../.XX...",
    "8": ".XXXX./XX..XX/XX..XX/XX..XX/.XXXX./XX..XX/XX..XX/XX..XX/.XXXX.",
    "9": ".XXXX./XX..XX/XX..XX/XX..XX/.XXXXX/....XX/....XX/XX..XX/.XXXX.",
    "+": "....../....../..XX../..XX../XXXXXX/XXXXXX/..XX../..XX../......",
}
"""6x9 bitmap digits of the 24 px badge."""

# 32 and 36 px: centre lines in a unit box. M move, L line, C cubic, E ellipse (x, y, w, h).
OUTLINE: dict[str, list[tuple[Any, ...]]] = {
    "0": [("E", 0, 0, 1, 1)],
    "1": [("M", 0, 0.24), ("L", 0.9, 0), ("L", 0.9, 1)],  # 60 % width
    "2": [("M", 0.02, 0.26), ("C", 0.04, -0.09, 1, -0.09, 1, 0.27),
          ("C", 1, 0.52, 0.5, 0.65, 0, 1), ("L", 1, 1)],
    "3": [("M", 0.03, 0.16), ("C", 0.2, -0.07, 0.95, -0.07, 0.95, 0.24),
          ("C", 0.95, 0.42, 0.75, 0.47, 0.38, 0.47),
          ("C", 0.75, 0.47, 1, 0.54, 1, 0.73), ("C", 1, 1.09, 0.18, 1.09, 0, 0.84)],
    "4": [("M", 0.76, 1), ("L", 0.76, 0), ("L", 0, 0.7), ("L", 1.08, 0.7)],
    "5": [("M", 0.95, 0), ("L", 0.12, 0), ("L", 0.06, 0.46),
          ("C", 0.3, 0.29, 1, 0.31, 1, 0.68), ("C", 1, 1.1, 0.2, 1.09, 0, 0.86)],
    "6": [("M", 0.92, 0.1), ("C", 0.55, -0.1, 0, 0.0, 0, 0.66), ("E", 0, 0.4, 1, 0.6)],
    "7": [("M", 0, 0), ("L", 1, 0), ("L", 0.35, 1)],
    "8": [("E", 0.07, 0, 0.86, 0.46), ("E", 0, 0.46, 1, 0.54)],
    "9": [("M", 0.08, 0.9), ("C", 0.45, 1.1, 1, 1.0, 1, 0.34), ("E", 0, 0, 1, 0.6)],
}
"""Outline digits of the 32 and 36 px badges; the ``+`` is drawn as a pixel cross."""
# fmt: on

_PLUS_SIZE = 6
"""Width and height of the outline fonts' ``+``."""

_PLUS_ARM = 2
"""Arm thickness of the outline fonts' ``+``."""


@dataclass(frozen=True)
class _Badge:
    """Badge geometry at one size, from the approved design sheets."""

    height: int
    font: dict[str, str] | None
    """Bitmap digits; ``None`` for the outline digits."""
    digit: tuple[int, int]
    """Width and height of a digit (the ``0``, which only outline fonts draw)."""
    pad_one: int
    """Side padding around one character."""
    pad_more: int
    """Side padding around more than one character."""
    gap: int
    """Dark gap left of and above the badge."""
    stroke: int = 0
    """Line width of outline digits."""


_BADGES: dict[int, _Badge] = {
    16: _Badge(7, F3X5, (3, 5), 2, 1, 1),
    20: _Badge(8, F4X6, (4, 6), 2, 1, 1),
    24: _Badge(11, F6X9, (6, 9), 2, 1, 1),
    32: _Badge(13, None, (7, 9), 3, 2, 2, stroke=2),
    36: _Badge(15, None, (8, 11), 3, 2, 2, stroke=2),
}
"""Badge geometry per tray size."""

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


def badge_text(level: Attention, count: int, size: int) -> str | None:
    """Return the number shown in the badge; ``None`` for a dot or no badge.

    Only red and dark red with a count above 0 show a number: up to 24 px
    counts above 9 read ``9+``, from 32 px counts above 99 read ``99+``.
    """
    if level not in (Attention.RED, Attention.DARK_RED) or count <= 0:
        return None
    if size <= 24:
        return "9+" if count > 9 else str(count)
    return "99+" if count > 99 else str(count)


def _glyph_width(badge: _Badge, char: str) -> int:
    """Return the width of ``char`` in the badge's font."""
    if badge.font is not None:
        return len(badge.font[char].split("/", 1)[0])
    if char == "1":
        return round(0.6 * badge.digit[0])
    if char == "+":
        return _PLUS_SIZE
    return badge.digit[0]


def _text_width(badge: _Badge, text: str) -> int:
    """Return the width of ``text``: its glyphs with 1 px between them."""
    return sum(_glyph_width(badge, char) for char in text) + len(text) - 1


def _paint_shape(
    painter: QPainter, rect: QRectF, radius: float, colour: QColor, ellipse: bool
) -> None:
    """Fill ``rect`` antialiased: an ellipse, or a rectangle with rounded corners."""
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(colour)
    if ellipse:
        painter.drawEllipse(rect)
    else:
        painter.drawRoundedRect(rect, radius, radius)


def _paint_bitmap_glyph(
    painter: QPainter, rows: str, x: int, y: int, colour: QColor
) -> None:
    """Fill one pixel per ``X`` of ``rows``, its top left at ``(x, y)``."""
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    for dy, row in enumerate(rows.split("/")):
        for dx, pixel in enumerate(row):
            if pixel == "X":
                painter.fillRect(x + dx, y + dy, 1, 1, colour)


def _outline_path(char: str, box: QRectF) -> QPainterPath:
    """Return the centre line of outline ``char``, its unit box mapped onto ``box``."""

    def point(ux: float, uy: float) -> QPointF:
        return QPointF(box.x() + ux * box.width(), box.y() + uy * box.height())

    path = QPainterPath()
    for command, *args in OUTLINE[char]:
        if command == "M":
            path.moveTo(point(*args))
        elif command == "L":
            path.lineTo(point(*args))
        elif command == "C":
            path.cubicTo(point(*args[0:2]), point(*args[2:4]), point(*args[4:6]))
        else:  # "E"
            ex, ey, ew, eh = args
            path.addEllipse(QRectF(point(ex, ey), point(ex + ew, ey + eh)).normalized())
    return path


def _paint_outline_glyph(
    painter: QPainter, badge: _Badge, char: str, x: int, y: int, colour: QColor
) -> None:
    """Draw outline ``char`` with its top left at ``(x, y)``."""
    width = _glyph_width(badge, char)
    height = badge.digit[1]
    if char == "+":
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        top = y + (height - _PLUS_SIZE) // 2
        arm = (_PLUS_SIZE - _PLUS_ARM) // 2
        painter.fillRect(x, top + arm, _PLUS_SIZE, _PLUS_ARM, colour)
        painter.fillRect(x + arm, top, _PLUS_ARM, _PLUS_SIZE, colour)
        return
    stroke = badge.stroke
    box = QRectF(x + stroke / 2, y + stroke / 2, width - stroke, height - stroke)
    pen = QPen(colour, stroke)
    pen.setCapStyle(Qt.PenCapStyle.FlatCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPath(_outline_path(char, box))


def _paint_text(
    painter: QPainter, badge: _Badge, text: str, rect: QRectF, colour: QColor
) -> None:
    """Draw ``text`` centred in ``rect`` with integer division."""
    height = badge.digit[1]
    x = int(rect.x()) + (int(rect.width()) - _text_width(badge, text)) // 2
    y = int(rect.y()) + (int(rect.height()) - height) // 2
    for char in text:
        if badge.font is not None:
            _paint_bitmap_glyph(painter, badge.font[char], x, y, colour)
        else:
            _paint_outline_glyph(painter, badge, char, x, y, colour)
        x += _glyph_width(badge, char) + 1


def _paint_badge(
    painter: QPainter, size: int, fill: str, ink: str, text: str | None
) -> None:
    """Paint the badge in the bottom right corner: a dot, or ``text`` on a pill.

    A dark gap in the square's colour is painted first, the badge shape grown
    to the left and top only, so the badge stands apart from the mark.
    """
    badge = _BADGES[size]
    gap = badge.gap
    square = QColor(SQUARE)
    if text is None:
        d = round(size * 0.4)
        grown = QRectF(size - d - gap, size - d - gap, d + gap, d + gap)
        _paint_shape(painter, grown, 0, square, ellipse=True)
        _paint_shape(
            painter, QRectF(size - d, size - d, d, d), 0, QColor(fill), ellipse=True
        )
        return
    pad = badge.pad_one if len(text) == 1 else badge.pad_more
    height = badge.height
    width = max(_text_width(badge, text) + 2 * pad, badge.digit[0] + 2 * badge.pad_one)
    radius = 0.28 * height
    _paint_shape(
        painter,
        QRectF(size - width - gap, size - height - gap, width + gap, height + gap),
        radius,
        square,
        ellipse=False,
    )
    rect = QRectF(size - width, size - height, width, height)
    _paint_shape(painter, rect, radius, QColor(fill), ellipse=False)
    _paint_text(painter, badge, text, rect, QColor(ink))


def tray_pixmap(level: Attention, count: int, size: int) -> QPixmap:
    """Return the tray icon drawn at ``size`` px (one of ``TRAY_SIZES``).

    The grey mark, with the badge of ``level`` in place of the ``_``; a level
    without a badge colour keeps the grey ``_``.
    """
    colours = BADGE_COLOURS.get(level)
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    try:
        paint_square(painter, size)
        mark = QColor(TRAY_MARK)
        if colours is None:
            paint_mark(painter, size, mark, mark)
        else:
            paint_mark(painter, size, mark, None, gt_shift=1)
            fill, ink = colours
            _paint_badge(painter, size, fill, ink, badge_text(level, count, size))
    finally:
        painter.end()
    return pixmap


def tray_icon(level: Attention, count: int) -> QIcon:
    """Return one ``QIcon`` holding the tray icon at every size of ``TRAY_SIZES``.

    ``count`` is the number of red and dark red rows the badge shows.
    """
    icon = QIcon()
    for size in TRAY_SIZES:
        icon.addPixmap(tray_pixmap(level, count, size))
    return icon
