"""The dependency chart window: a painted Gantt-style chart of one work group.

``ChartCanvas`` paints the geometry of ``chart_layout.layout_chart``; the same
layout answers double-clicks (``item_at``). ``ChartDialog`` holds the canvas
in a scroll area above a rich-text notes label (``notes_html``) and follows
the main window's zoom. Colours come in light / dark pairs (``COLOURS``),
chosen from the widget palette at paint time.

One dialog per work group, kept in ``DIALOGS``: running Dependency chart for
a member of an open chart reuses that dialog. Open charts follow each new
snapshot by recomputing ``chart_payload`` on the UI thread, never through the
engine: every action's finish publishes a snapshot, so re-running the action
would loop. Never imports ``extensions``: ``extensions`` imports this module.
"""

from __future__ import annotations

import html
from dataclasses import replace
from functools import partial
from typing import TYPE_CHECKING

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, QUrl
from PySide6.QtGui import (
    QBrush,
    QColor,
    QDesktopServices,
    QFont,
    QFontMetrics,
    QHelpEvent,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPalette,
    QPen,
    QPolygonF,
)
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QLabel,
    QScrollArea,
    QStyle,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from mcp_coder.config.label_config import LabelCatalogue, load_label_catalogue

from ..core.chart_layout import (
    Arrow,
    ChartLayout,
    ChartMetrics,
    ItemBox,
    colour_role,
    item_at,
    layout_chart,
)
from ..core.dependency_chart import (
    DONE_TITLES,
    ChartItem,
    ChartPayload,
    chart_payload,
)
from ..core.model import GroupKey, HubSnapshot, IssueKey, RepoName
from ..core.results import ActionResult
from .base import HubEngineLike, RunAction
from .keep_alive import keep_until_finished
from .layout import default_geometry
from .theme import is_dark
from .zoom import find_zoom_controller, zoomed_font

if TYPE_CHECKING:
    from .adapter import QtSnapshotBridge
    from .main_window import HubMainWindow

__all__ = [
    "COLOURS",
    "CRITICAL_MARK",
    "DIALOGS",
    "DONE_MARK",
    "TITLE_CHARS",
    "ChartCanvas",
    "ChartDialog",
    "bar_font",
    "colour",
    "install",
    "label_text",
    "notes_html",
    "open_dependency_chart",
    "row_tooltip",
    "shown_payload",
]

CRITICAL_MARK = "◆ "
"""Label prefix of a critical-path row (a text glyph, not an emoji)."""

DONE_MARK = "✓ "
"""Label prefix of a done row (a text glyph, not an emoji)."""

TITLE_CHARS = 60
"""Title elision width in average character widths; the full title goes in the tooltip."""

COLOURS: dict[str, tuple[str, str]] = {
    "progress": ("#4a90d9", "#5fa8f0"),
    "waiting": ("#b0b0b0", "#6e6e6e"),
    "error": ("#d9534f", "#ef7a76"),
    "attention": ("#f0c419", "#d4a72c"),
    "done": ("#c8e6c9", "#4f6f52"),
    "other": ("#9e9e9e", "#7a7a7a"),
    "summary": ("#424242", "#c8c8c8"),
    "critical_inner": ("#222222", "#101010"),
    "critical_outer": ("#e67e00", "#ffa040"),
    "arrow": ("#555555", "#d0d0d0"),
    "cycle": ("#8e44ad", "#c39bd3"),
    "grid": ("#e0e0e0", "#454545"),
}
"""Role -> (light, dark) colour.

Bar fills per ``colour_role`` (the six states and "summary"; "waiting" gets
diagonal stripes on top), the critical-path double outline
("critical_outer", "critical_inner"), "arrow", the "cycle" outline (not
orange, so it never reads as the critical path) and "grid".
"""

ROW_FACTOR = 1.6
"""Row height as a multiple of the font's line height."""

_HEAD = 0.25
"""Arrow head length as a share of the row height."""

_CHIP_SCALE = 0.6
"""Status chip side as a fraction of the font height, as ``CellDelegate`` draws it."""
_CHIP_INSET = 3
"""Space between the Status cell's left edge and the chip, in pixels."""
_CHIP_GAP = 4
"""Space between the chip and the Status text, in pixels."""

_NO_LONGER_OPEN = "group no longer open — not updating"

_SWATCH = '<span style="background:{}">&nbsp;&nbsp;&nbsp;</span>&nbsp;{}'


def colour(role: str, dark: bool) -> QColor:
    """Return the ``QColor`` of ``role`` for a dark or light palette."""
    light, dark_colour = COLOURS[role]
    return QColor(dark_colour if dark else light)


def bar_font(item: ChartItem, font: QFont) -> QFont:
    """Return the font of the text inside ``item``'s bar: bold on the critical path."""
    result = QFont(font)
    result.setBold(item.on_critical_path)
    return result


def label_text(item: ChartItem, title: str | None = None) -> str:
    """Return ``[◆ |✓ ]{ref} {title}[ {progress}][  (cycle)]``; the status has its own column.

    ``title`` replaces ``item.title`` (the canvas passes the elided title).
    Without a title the label is the ref alone.
    """
    shown = item.title if title is None else title
    mark = CRITICAL_MARK if item.on_critical_path else DONE_MARK if item.done else ""
    text = mark + " ".join(part for part in (item.ref, shown, item.progress) if part)
    if item.in_cycle:
        text += "  (cycle)"
    return text


def row_tooltip(item: ChartItem) -> str:
    """Return the full title, plus ``item.reason`` on a second line when set.

    The tooltip always shows the reason: a one-step bar is usually too narrow
    for it.
    """
    title = item.title or item.ref
    return f"{title}\n{item.reason}" if item.reason else title


def shown_payload(payload: ChartPayload, show_done: bool) -> ChartPayload:
    """Return ``payload``, or a copy without done items when ``show_done`` is off.

    The layout adds the Done lane only for done items, so the copy has none.
    """
    if show_done:
        return payload
    return replace(payload, items=tuple(i for i in payload.items if not i.done))


def notes_html(payload: ChartPayload, dark: bool, closed: bool) -> str:
    """Return the notes under the chart as HTML.

    Legend first, then cycle lines, links without a bar to draw from or to,
    blockers outside the group per item and, when ``closed``, the note that
    the chart no longer updates.
    """
    swatch = {role: COLOURS[role][1 if dark else 0] for role in COLOURS}
    legend = [
        _SWATCH.format(swatch["progress"], "in progress"),
        _SWATCH.format(swatch["waiting"], "waiting (striped)"),
        _SWATCH.format(swatch["error"], "error / needs action"),
        _SWATCH.format(swatch["attention"], "needs attention"),
        _SWATCH.format(swatch["done"], "done"),
        _SWATCH.format(swatch["other"], "other"),
        _SWATCH.format(swatch["summary"], "summary span"),
        _SWATCH.format(
            swatch["critical_outer"],
            "thick double outline, bold bar text, ◆ = critical path",
        ),
        html.escape("arrow = blocks"),
        html.escape("dashed arrow = link to or from a parent (no effect on steps)"),
        html.escape("(cycle) = part of a blocking cycle, listed below, not drawn"),
        _SWATCH.format(swatch["cycle"], "outline = bar in a dependency cycle"),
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

    def _label(self, item: ChartItem) -> str:
        """Return the row label with the title elided to ``TITLE_CHARS``."""
        fm = self.fontMetrics()
        title = fm.elidedText(
            item.title,
            Qt.TextElideMode.ElideRight,
            TITLE_CHARS * fm.averageCharWidth(),
        )
        return label_text(item, title)

    def _chip_side(self) -> int:
        """Return the Status chip's side for the current font."""
        return round(self.fontMetrics().height() * _CHIP_SCALE)

    def _metrics(self) -> ChartMetrics:
        """Return the grid sizes for the current font.

        The Status column is as wide as its widest text plus the chip; 0
        when no item has a status.
        """
        fm = self.fontMetrics()
        line = fm.height()
        indent = float(fm.horizontalAdvance("    "))
        padding = float(line)
        label_width = max(
            (
                item.depth * indent + fm.horizontalAdvance(self._label(item))
                for item in self.payload.items
            ),
            default=0.0,
        )
        status_text = max(
            (
                fm.horizontalAdvance(item.status)
                for item in self.payload.items
                if item.status
            ),
            default=None,
        )
        status_width = (
            0.0
            if status_text is None
            else float(
                _CHIP_INSET + self._chip_side() + _CHIP_GAP + status_text + padding
            )
        )
        return ChartMetrics(
            row_height=float(round(line * ROW_FACTOR)),
            step_width=float(fm.horizontalAdvance("Step 00") + line),
            label_width=label_width + padding,
            header_height=float(round(line * ROW_FACTOR)),
            indent=indent,
            status_width=status_width,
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
        """Paint headers, grid, labels, Status cells, bars and arrows from the layout.

        Done rows draw their label and Status text in the greyed text colour.
        """
        del event
        dark = is_dark(self.palette())
        text = self.palette().color(QPalette.ColorRole.WindowText)
        grey = self.palette().color(QPalette.ColorRole.PlaceholderText)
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
            headers = [(cell, f"Step {i}") for i, cell in enumerate(layout.steps, 1)]
            if layout.done_header is not None:
                headers.append((layout.done_header, "Done"))
            for cell, header in headers:
                painter.drawText(
                    QRectF(cell.x, cell.y, cell.w, cell.h),
                    Qt.AlignmentFlag.AlignCenter,
                    header,
                )
            for item, box in zip(self.payload.items, layout.boxes, strict=True):
                row_text = grey if item.done else text
                self._paint_cells(painter, item, box, row_text)
                if box.bar is None:
                    continue
                bar = QRectF(box.bar.x, box.bar.y, box.bar.w, box.bar.h)
                self._paint_bar(painter, item, bar, dark, text)
            head = self._head_size()
            for arrow in layout.arrows:
                _paint_arrow(painter, arrow, colour("arrow", dark), head)
        finally:
            painter.end()

    def _paint_cells(
        self, painter: QPainter, item: ChartItem, box: ItemBox, text: QColor
    ) -> None:
        """Paint the row's label and its Status cell (chip, then text) in ``text``."""
        align = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        label = box.label
        painter.setPen(text)
        painter.drawText(
            QRectF(label.x, label.y, label.w, label.h), align, self._label(item)
        )
        if not item.status:
            return
        cell = box.status
        left = cell.x + _CHIP_INSET
        if item.status_chip is not None:
            side = self._chip_side()
            chip = QColor(item.status_chip)
            painter.setPen(chip.darker(130))
            painter.setBrush(chip)
            painter.drawRect(QRectF(left, cell.y + (cell.h - side) / 2, side, side))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(text)
            left += side + _CHIP_GAP
        painter.drawText(
            QRectF(left, cell.y, cell.x + cell.w - left, cell.h), align, item.status
        )

    def _paint_bar(  # pylint: disable=too-many-arguments,too-many-positional-arguments
        self, painter: QPainter, item: ChartItem, bar: QRectF, dark: bool, text: QColor
    ) -> None:
        """Paint one bar: state fill, outlines and, when it fits, the reason inside.

        A reason wider than the bar is left out; the row tooltip shows it.
        """
        role = colour_role(item)
        painter.fillRect(bar, colour(role, dark))
        if role == "waiting":
            stripes = QBrush(
                colour("other", dark).darker(130), Qt.BrushStyle.BDiagPattern
            )
            painter.fillRect(bar, stripes)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        if item.on_critical_path and not item.is_parent:
            painter.setPen(QPen(colour("critical_outer", dark), 4))
            painter.drawRect(bar)
            painter.setPen(QPen(colour("critical_inner", dark), 2))
            painter.drawRect(bar.adjusted(2, 2, -2, -2))
        if item.in_cycle:
            painter.setPen(QPen(colour("cycle", dark), 2))
            painter.drawRect(bar)
        if not item.reason:
            return
        font = bar_font(item, self.font())
        metrics = QFontMetrics(font)
        padding = metrics.horizontalAdvance("  ")
        if metrics.horizontalAdvance(item.reason) + padding > bar.width():
            return
        painter.setFont(font)
        painter.setPen(text)
        painter.drawText(bar, Qt.AlignmentFlag.AlignCenter, item.reason)
        painter.setFont(self.font())

    def _head_size(self) -> float:
        """Return the arrow head length for the current row height."""
        boxes = self.chart_layout.boxes
        return boxes[0].label.h * _HEAD if boxes else 0.0

    def _item_at(self, x: float, y: float) -> ChartItem | None:
        """Return the item of the row at ``(x, y)``; ``None`` off the rows."""
        key = item_at(self.chart_layout, x, y)
        return next((i for i in self.payload.items if i.key == key), None)

    def event(self, event: QEvent) -> bool:
        """Show the row tooltip (full title and state reason) over a row.

        Returns:
            ``True`` for a tooltip event, else what ``QWidget.event`` returns.
        """
        if event.type() == QEvent.Type.ToolTip and isinstance(event, QHelpEvent):
            position = event.pos()
            item = self._item_at(position.x(), position.y())
            if item is None:
                QToolTip.hideText()
                event.ignore()
            else:
                QToolTip.showText(event.globalPos(), row_tooltip(item), self)
            return True
        return super().event(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        """Open the url of the row under the cursor with the desktop's browser."""
        position = event.position()
        item = self._item_at(position.x(), position.y())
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

    ``payload`` is always the full payload; the canvas shows
    ``shown_payload(payload, show_done)``. The Show done state is not
    remembered across dialogs.
    """

    def __init__(self, payload: ChartPayload, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.payload = payload
        self.closed = False
        self.setModal(False)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.show_done = QCheckBox("Show done", self)
        self.show_done.setChecked(True)
        self.show_done.toggled.connect(self._on_show_done)  # pylint: disable=no-member
        self.canvas = ChartCanvas(shown_payload(payload, True))
        self.scroll_area = QScrollArea(self)
        self.scroll_area.setWidget(self.canvas)
        self.notes = QLabel(self)
        self.notes.setTextFormat(Qt.TextFormat.RichText)
        self.notes.setWordWrap(True)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close, self)
        self.buttons.rejected.connect(self.reject)  # pylint: disable=no-member
        self.box_layout = QVBoxLayout(self)
        self.box_layout.addWidget(self.scroll_area, 1)
        self.box_layout.addWidget(self.notes)
        self.box_layout.addWidget(self.show_done)
        self.box_layout.addWidget(self.buttons)
        self._show(payload)
        zoom = find_zoom_controller(parent)
        if zoom is not None:
            self.apply_zoom(zoom.level)
            zoom.changed.connect(self.apply_zoom)
        # After the zoom: the canvas minimum size already reflects it.
        self.resize(self._fit_size())

    def _fit_size(self) -> QSize:
        """Return the content size of the dialog, clamped to the available screen.

        Computed by hand: canvas minimum size, scroll-area frame and scroll-bar
        extent, layout margins and spacing, notes height at that width, the
        Show done checkbox and the button box. The scroll-bar extent is added
        in both directions, so a vertical scroll bar after clamping the height
        never forces a horizontal one.
        """
        layout = self.box_layout
        margins = layout.contentsMargins()
        spacing = max(layout.spacing(), 0)
        frame = 2 * self.scroll_area.frameWidth()
        bar = self.style().pixelMetric(QStyle.PixelMetric.PM_ScrollBarExtent)
        width = (
            self.canvas.minimumWidth() + frame + bar + margins.left() + margins.right()
        )
        notes = self.notes.heightForWidth(width - margins.left() - margins.right())
        height = (
            self.canvas.minimumHeight()
            + frame
            + bar
            + max(notes, 0)
            + self.show_done.sizeHint().height()
            + self.buttons.sizeHint().height()
            + 3 * spacing
            + margins.top()
            + margins.bottom()
        )
        return QSize(width, height).boundedTo(default_geometry(self).size())

    def set_payload(self, payload: ChartPayload) -> None:
        """Keep the full ``payload``; show it as Show done says, with the notes."""
        self.payload = payload
        self.canvas.set_payload(shown_payload(payload, self.show_done.isChecked()))
        self._show(payload)

    def _on_show_done(self, checked: bool) -> None:
        """Show or hide the done rows and the Done lane."""
        self.canvas.set_payload(shown_payload(self.payload, checked))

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

    def on_snapshot(self, snapshot: HubSnapshot, catalogue: LabelCatalogue) -> None:
        """Follow ``snapshot``: show the recomputed chart when it differs.

        The first open anchor (the chart's anchor, then its members) decides
        the group. Without a chartable group the dialog is ``closed``: it
        keeps the last chart, shows the note and ignores later snapshots.
        ``DONE_TITLES`` keeps the done titles the chart action loaded.
        """
        if self.closed:
            return
        new = chart_payload(
            snapshot,
            (self.payload.anchor, *self.payload.members),
            catalogue,
            DONE_TITLES,
        )
        if new is None:
            self.closed = True
            self._update_notes()
            return
        if new != self.payload:
            self.set_payload(new)

    def apply_zoom(self, level: float) -> None:
        """Show the dialog at zoom ``level``: the canvas relayouts on the font change."""
        self.setFont(zoomed_font(QApplication.font(), level))

    def changeEvent(self, event: QEvent) -> None:
        """Rebuild the notes on a palette change (swatches follow light / dark)."""
        super().changeEvent(event)
        # Qt may send a change event before __init__ has built the notes.
        if event.type() == QEvent.Type.PaletteChange and hasattr(self, "notes"):
            self._update_notes()


DIALOGS: list[ChartDialog] = []
"""Open dependency charts; tests clear it."""


def open_dependency_chart(
    result: ActionResult,
    key: IssueKey | None,
    repo: RepoName | None,
    engine: HubEngineLike,
    run_action: RunAction,
) -> None:
    """``UI_ACTIONS`` handler of ``dependency_chart``: show the group's chart.

    A failed result opens nothing: the status bar already shows its message.
    An open chart whose members contain ``key`` is reused, also a closed one,
    which then follows snapshots again.

    Raises:
        TypeError: An ok result carries no ``ChartPayload``.
    """
    del repo, engine, run_action
    if not result.ok or key is None:
        return
    payload = result.payload
    if not isinstance(payload, ChartPayload):
        raise TypeError(f"dependency_chart result without a ChartPayload: {payload!r}")
    dialog = next((d for d in DIALOGS if key in d.payload.members), None)
    if dialog is None:
        parent = QApplication.activeWindow()
        # Never parent to another chart: closing it (WA_DeleteOnClose) would
        # destroy this one too.
        if isinstance(parent, ChartDialog):
            parent = parent.parentWidget()
        dialog = ChartDialog(payload, parent)
        DIALOGS.append(dialog)
        forget = partial(_forget, dialog)
        dialog.finished.connect(forget)  # pylint: disable=no-member
        dialog.destroyed.connect(forget)  # pylint: disable=no-member
        if parent is None:
            keep_until_finished(dialog)
    else:
        # Reset first: set_payload rebuilds the notes without the closed note.
        dialog.closed = False
        dialog.set_payload(payload)
    # raise_() alone leaves a minimized dialog minimized: the rerun would show nothing.
    dialog.setWindowState(dialog.windowState() & ~Qt.WindowState.WindowMinimized)
    dialog.show()
    dialog.raise_()
    dialog.activateWindow()


def _forget(dialog: ChartDialog, *_args: object) -> None:
    """Drop ``dialog`` from ``DIALOGS`` (finished and destroyed both call this)."""
    DIALOGS[:] = [d for d in DIALOGS if d is not dialog]


def _on_snapshot(catalogue: LabelCatalogue, snapshot: HubSnapshot) -> None:
    """Pass ``snapshot`` to every open chart; close charts that now repeat a group.

    Two groups can merge into one: the oldest updating chart of a group stays,
    later ones close, so no two windows show the same group.
    """
    shown: set[GroupKey] = set()
    for dialog in list(DIALOGS):
        dialog.on_snapshot(snapshot, catalogue)
        if dialog.closed:
            continue
        if dialog.payload.group in shown:
            dialog.close()
            _forget(dialog)
        else:
            shown.add(dialog.payload.group)


def install(
    window: HubMainWindow,  # pylint: disable=unused-argument
    bridge: QtSnapshotBridge,
    app: QApplication,  # pylint: disable=unused-argument
    engine: HubEngineLike,  # pylint: disable=unused-argument
) -> None:
    """Forward each snapshot to the open charts, with the catalogue loaded once."""
    bridge.snapshot_ready.connect(partial(_on_snapshot, load_label_catalogue()))
