"""The dependency chart window: a painted Gantt-style chart of one work group.

``ChartCanvas`` paints the geometry of ``chart_layout.layout_chart``; the same
layout answers double-clicks (``item_at``). ``ChartDialog`` holds the canvas
in a scroll area above a rich-text notes label (``notes_html``) and follows
the main window's zoom. Colours come in light / dark pairs (``COLOURS``),
chosen from the widget palette at paint time. Never imports ``extensions``:
``extensions`` imports this module.
"""

from __future__ import annotations

import html

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, QUrl
from PySide6.QtGui import (
    QBrush,
    QColor,
    QDesktopServices,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPalette,
    QPen,
    QPolygonF,
)
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QDialogButtonBox,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..core.chart_layout import (
    Arrow,
    ChartLayout,
    ChartMetrics,
    colour_role,
    item_at,
    layout_chart,
)
from ..core.dependency_chart import ChartItem, ChartPayload
from .theme import is_dark
from .zoom import find_zoom_controller, zoomed_font

__all__ = ["COLOURS", "ChartCanvas", "ChartDialog", "colour", "notes_html"]

COLOURS: dict[str, tuple[str, str]] = {
    "critical": ("#d9534f", "#ef7a76"),
    "slack": ("#5b9bd5", "#6cb4f0"),
    "neutral": ("#9e9e9e", "#7a7a7a"),
    "summary": ("#424242", "#c8c8c8"),
    "arrow": ("#555555", "#d0d0d0"),
    "cycle": ("#e69500", "#ffb74d"),
    "grid": ("#e0e0e0", "#454545"),
}
"""Role -> (light, dark) colour: "critical", "slack", "neutral", "summary", "arrow", "cycle", "grid"."""

ROW_FACTOR = 1.6
"""Row height as a multiple of the font's line height."""

_HEAD = 0.25
"""Arrow head length as a share of the row height."""

_NO_LONGER_OPEN = "group no longer open — not updating"

_SWATCH = '<span style="background:{}">&nbsp;&nbsp;&nbsp;</span>&nbsp;{}'


def colour(role: str, dark: bool) -> QColor:
    """Return the ``QColor`` of ``role`` for a dark or light palette."""
    light, dark_colour = COLOURS[role]
    return QColor(dark_colour if dark else light)


def label_text(item: ChartItem) -> str:
    """Return the row label: ``{ref} {title}  {status}``, plus ``(cycle)``."""
    parts = [f"{item.ref} {item.title}"]
    if item.status:
        parts.append(item.status)
    if item.in_cycle:
        parts.append("(cycle)")
    return "  ".join(parts)


def notes_html(payload: ChartPayload, dark: bool, closed: bool) -> str:
    """Return the notes under the chart as HTML.

    Legend first, then cycle lines, links without a bar to draw from or to,
    blockers outside the group per item and, when ``closed``, the note that
    the chart no longer updates.
    """
    swatch = {role: COLOURS[role][1 if dark else 0] for role in COLOURS}
    legend = [
        _SWATCH.format(swatch["critical"], "critical path"),
        _SWATCH.format(swatch["slack"], "has slack"),
        _SWATCH.format(swatch["neutral"], "no slack, off the critical path"),
        _SWATCH.format(swatch["summary"], "summary span"),
        html.escape("arrow = blocks"),
        html.escape("dashed arrow = link to or from a parent (no effect on steps)"),
        html.escape("(cycle) = part of a blocking cycle, listed below, not drawn"),
    ]
    lines = [" &nbsp; ".join(legend)]
    lines.extend(html.escape(line) for line in payload.cycles)
    lines.extend(html.escape(line) for line in payload.unplaced)
    lines.extend(
        html.escape(f"{item.ref}: {line}")
        for item in payload.items
        for line in item.outside
    )
    if closed:
        lines.append(f"<i>{html.escape(_NO_LONGER_OPEN)}</i>")
    return "<br>".join(lines)


class ChartCanvas(QWidget):
    """Paints one chart payload: step headers, labels, bars and arrows.

    The layout is recomputed from the font metrics on ``set_payload`` and on
    a font change, and fixes the minimum size so the scroll area scrolls.
    """

    def __init__(self, payload: ChartPayload, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.payload = payload
        self.chart_layout = self._relayout()

    def set_payload(self, payload: ChartPayload) -> None:
        """Show ``payload``: relayout and repaint."""
        self.payload = payload
        self.chart_layout = self._relayout()
        self.update()

    def _metrics(self) -> ChartMetrics:
        """Return the grid sizes for the current font."""
        fm = self.fontMetrics()
        line = fm.height()
        indent = float(fm.horizontalAdvance("    "))
        padding = float(line)
        label_width = max(
            (
                item.depth * indent + fm.horizontalAdvance(label_text(item))
                for item in self.payload.items
            ),
            default=0.0,
        )
        return ChartMetrics(
            row_height=float(round(line * ROW_FACTOR)),
            step_width=float(fm.horizontalAdvance("Step 00") + line),
            label_width=label_width + padding,
            header_height=float(round(line * ROW_FACTOR)),
            indent=indent,
        )

    def _relayout(self) -> ChartLayout:
        """Return the layout for the current payload and font; set the minimum size."""
        result = layout_chart(self.payload, self._metrics())
        self.setMinimumSize(int(result.width) + 1, int(result.height) + 1)
        return result

    def changeEvent(self, event: QEvent) -> None:
        """Relayout on a font change; repaint on a palette change."""
        super().changeEvent(event)
        if not hasattr(self, "chart_layout"):
            return  # Qt may send a change event before __init__ has laid out.
        if event.type() == QEvent.Type.FontChange:
            self.chart_layout = self._relayout()
            self.update()
        elif event.type() == QEvent.Type.PaletteChange:
            self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        """Paint headers, grid, labels, bars and arrows from the layout."""
        del event
        dark = is_dark(self.palette())
        text = self.palette().color(QPalette.ColorRole.WindowText)
        layout = self.chart_layout
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(QPen(colour("grid", dark), 1))
            for cell in layout.steps:
                painter.drawLine(
                    QPointF(cell.x, 0.0), QPointF(cell.x, float(layout.height))
                )
            painter.setPen(text)
            for index, cell in enumerate(layout.steps, start=1):
                painter.drawText(
                    QRectF(cell.x, cell.y, cell.w, cell.h),
                    Qt.AlignmentFlag.AlignCenter,
                    f"Step {index}",
                )
            for item, box in zip(self.payload.items, layout.boxes, strict=True):
                painter.setPen(text)
                label = box.label
                painter.drawText(
                    QRectF(label.x, label.y, label.w, label.h),
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                    label_text(item),
                )
                if box.bar is None:
                    continue
                bar = QRectF(box.bar.x, box.bar.y, box.bar.w, box.bar.h)
                painter.fillRect(bar, colour(colour_role(item), dark))
                if item.in_cycle:
                    painter.setPen(QPen(colour("cycle", dark), 2))
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    painter.drawRect(bar)
            head = self._head_size()
            for arrow in layout.arrows:
                _paint_arrow(painter, arrow, colour("arrow", dark), head)
        finally:
            painter.end()

    def _head_size(self) -> float:
        """Return the arrow head length for the current row height."""
        boxes = self.chart_layout.boxes
        return boxes[0].label.h * _HEAD if boxes else 0.0

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        """Open the url of the row under the cursor with the desktop's browser."""
        position = event.position()
        key = item_at(self.chart_layout, position.x(), position.y())
        item = next((i for i in self.payload.items if i.key == key), None)
        if item is None:
            super().mouseDoubleClickEvent(event)
            return
        QDesktopServices.openUrl(QUrl(item.url))
        event.accept()


def _paint_arrow(
    painter: QPainter, arrow: Arrow, pen_colour: QColor, head: float
) -> None:
    """Paint ``arrow`` as a polyline with a filled triangular head at its end."""
    pen = QPen(pen_colour, 1.5)
    if arrow.dashed:
        pen.setStyle(Qt.PenStyle.DashLine)
    points = [QPointF(x, y) for x, y in arrow.points]
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPolyline(points)
    tip, before = points[-1], points[-2]
    dx, dy = tip.x() - before.x(), tip.y() - before.y()
    length = (dx * dx + dy * dy) ** 0.5 or 1.0
    ux, uy = dx / length, dy / length
    base = QPointF(tip.x() - ux * head, tip.y() - uy * head)
    side = QPointF(-uy * head / 2, ux * head / 2)
    painter.setPen(QPen(pen_colour, 1))
    painter.setBrush(QBrush(pen_colour))
    painter.drawPolygon(QPolygonF([tip, base + side, base - side]))


class ChartDialog(QDialog):
    """Non-modal dependency chart of one work group; deletes itself when closed.

    With a ``ZoomController`` on the parent's (or any) window, the dialog
    font follows its level; the canvas relayouts on the font change.
    """

    def __init__(self, payload: ChartPayload, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.payload = payload
        self.closed = False
        self.setModal(False)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.canvas = ChartCanvas(payload)
        scroll = QScrollArea(self)
        scroll.setWidget(self.canvas)
        self.scroll_area = scroll
        self.notes = QLabel(self)
        self.notes.setTextFormat(Qt.TextFormat.RichText)
        self.notes.setWordWrap(True)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close, self)
        buttons.rejected.connect(self.reject)  # pylint: disable=no-member
        layout = QVBoxLayout(self)
        layout.addWidget(scroll, 1)
        layout.addWidget(self.notes)
        layout.addWidget(buttons)
        self._show(payload)
        self.resize(900, 600)
        zoom = find_zoom_controller(parent)
        if zoom is not None:
            self.apply_zoom(zoom.level)
            zoom.changed.connect(self.apply_zoom)

    def set_payload(self, payload: ChartPayload) -> None:
        """Show ``payload`` in the canvas and the notes."""
        self.payload = payload
        self.canvas.set_payload(payload)
        self._show(payload)

    def _show(self, payload: ChartPayload) -> None:
        """Set the title and the notes for ``payload``."""
        group = next(
            (i.ref for i in payload.items if i.key == payload.group),
            f"#{payload.group[1]}",
        )
        self.setWindowTitle(f"Dependency chart — {group}")
        self._update_notes()

    def _update_notes(self) -> None:
        """Rebuild the notes for the current payload, palette and ``closed``."""
        self.notes.setText(
            notes_html(self.payload, is_dark(self.palette()), self.closed)
        )

    def apply_zoom(self, level: float) -> None:
        """Show the dialog at zoom ``level``: the canvas relayouts on the font change."""
        self.setFont(zoomed_font(QApplication.font(), level))

    def changeEvent(self, event: QEvent) -> None:
        """Rebuild the notes on a palette change (swatches follow light / dark)."""
        super().changeEvent(event)
        # Qt may send a change event before __init__ has built the notes.
        if event.type() == QEvent.Type.PaletteChange and hasattr(self, "notes"):
            self._update_notes()
