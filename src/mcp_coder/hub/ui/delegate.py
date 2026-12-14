"""Tree delegates: row height tree-wide, chips, links and the "!" marker per column.

``RowHeightDelegate`` is the tree-wide delegate: it only adds the row padding
to the size hint and paints in C++. ``CellDelegate`` sits only on the columns
that paint something custom (``custom_columns``), so plain cells never cross
into Python to paint. It reads one ``PAINT_ROLE`` value per cell. A cell with
a chip colour gets a colour square before its text, over the cell's normal
background. A cell whose link text occurs in its display text draws that part
underlined in the link colour; the delegate, installed as event filter on the
view's viewport, shows a hand cursor over it and emits ``link_clicked`` on a
left-button release on it. A cell with a ``(level, text)`` marker gets a bold,
level-coloured "!" before its text; hovering the "!" shows only ``text``, the
rest of the cell keeps its ``ToolTipRole`` tooltip.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

from PySide6.QtCore import (
    QEvent,
    QModelIndex,
    QObject,
    QPersistentModelIndex,
    QPoint,
    QRect,
    QSize,
    Qt,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QHelpEvent,
    QMouseEvent,
    QPainter,
    QPalette,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QToolTip,
    QWidget,
)

from ..core.columns.base import ColumnSpec
from ..core.model import Attention
from ..core.notify import ATTENTION_MARKER
from .theme import is_dark
from .tree_model import (
    ATTENTION_LEVELS,
    KEY_ROLE,
    LINK_ROLE,
    MARKER_ROLE,
    NEXT_ACTION_COLUMN,
    PAINT_ROLE,
    CellPaint,
)

__all__ = [
    "CellDelegate",
    "RowHeightDelegate",
    "custom_columns",
    "install_delegates",
]

_ROW_PADDING = 10
"""Vertical space added to the font height for every row, in pixels."""
_CHIP_SCALE = 0.6
"""Chip side as a fraction of the font height."""
_CHIP_INSET = 3
"""Space between the text rect's left edge and the chip, in pixels."""
_CHIP_GAP = 4
"""Space between the chip and the text, in pixels."""
_MARKER_GAP = 4
"""Space between the "!" and the cell text, in pixels."""

DrawText = Callable[[QPainter, QRect, QStyleOptionViewItem], None]
"""Draws a cell's content into the style's text rect; the option holds the text."""


def _style(option: QStyleOptionViewItem) -> QStyle:
    """Return the style of the option's widget, else the application style."""
    widget: QWidget | None = option.widget
    return widget.style() if widget is not None else QApplication.style()


def _text_colour(option: QStyleOptionViewItem) -> QColor:
    """Return the text colour the style uses for the cell's state."""
    state = option.state
    if not state & QStyle.StateFlag.State_Enabled:
        group = QPalette.ColorGroup.Disabled
    elif not state & QStyle.StateFlag.State_Active:
        group = QPalette.ColorGroup.Inactive
    else:
        group = QPalette.ColorGroup.Normal
    selected = bool(state & QStyle.StateFlag.State_Selected)
    role = QPalette.ColorRole.HighlightedText if selected else QPalette.ColorRole.Text
    return option.palette.color(group, role)


def _text_margin(option: QStyleOptionViewItem) -> int:
    """Return the margin the style keeps inside the text rect, as it draws text."""
    margin = _style(option).pixelMetric(
        QStyle.PixelMetric.PM_FocusFrameHMargin, None, option.widget
    )
    return margin + 1


def _link_start(text: str, link: object) -> int:
    """Return the position of ``link`` in ``text``; ``-1`` without a link there."""
    if not isinstance(link, str) or not link:
        return -1
    return text.find(link)


def _marker_of(
    index: QModelIndex | QPersistentModelIndex,
) -> tuple[Attention, str] | None:
    """Return the index's ``MARKER_ROLE`` value when it is a ``(level, text)`` tuple."""
    value = index.data(MARKER_ROLE)
    if (
        isinstance(value, tuple)
        and len(value) == 2
        and isinstance(value[0], Attention)
        and isinstance(value[1], str)
    ):
        return value[0], value[1]
    return None


def _marker_font(font: QFont) -> QFont:
    """Return ``font`` in bold: the "!" font."""
    bold = QFont(font)
    bold.setBold(True)
    return bold


def _marker_colour(opt: QStyleOptionViewItem, level: Attention) -> QColor:
    """Return the "!" colour: the selected text colour, else the level's dark or light marker."""
    if opt.state & QStyle.StateFlag.State_Selected:
        return _text_colour(opt)
    entry = ATTENTION_LEVELS[level]
    return QColor(entry.dark_marker if is_dark(opt.palette) else entry.marker)


def _draw_elided(painter: QPainter, rect: QRect, opt: QStyleOptionViewItem) -> None:
    """Draw ``opt.text`` elided into ``rect`` in the cell's text colour."""
    painter.setFont(opt.font)
    painter.setPen(_text_colour(opt))
    elided = QFontMetrics(opt.font).elidedText(
        opt.text, Qt.TextElideMode.ElideRight, rect.width()
    )
    painter.drawText(rect, int(opt.displayAlignment), elided)


class RowHeightDelegate(QStyledItemDelegate):
    """Tree-wide: only the row height (font height + ``_ROW_PADDING``); paints in C++.

    With uniform row heights the tree asks the size hint of the first row
    only, so this costs no Python call per paint.
    """

    def sizeHint(
        self,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> QSize:
        """Return the base hint, at least font height + ``_ROW_PADDING`` tall."""
        hint = super().sizeHint(option, index)
        height = max(hint.height(), option.fontMetrics.height() + _ROW_PADDING)
        return QSize(hint.width(), height)


class CellDelegate(RowHeightDelegate):
    """Paints chips, links and the "!"; hit-tests links and "!"."""

    link_clicked = Signal(int, object)
    """Column and the row's ``IssueKey`` of a clicked link."""

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._swallow_release = False
        # The link under the last left-button press; a release opens a link
        # only when it lands on this same link.
        self._pressed_link: QPersistentModelIndex | None = None

    @staticmethod
    def chip_rect(text_rect: QRect, metrics: QFontMetrics) -> QRect:
        """Return the chip: a square of 0.6 × font height, centred vertically."""
        side = round(metrics.height() * _CHIP_SCALE)
        top = text_rect.top() + (text_rect.height() - side) // 2
        return QRect(text_rect.left() + _CHIP_INSET, top, side, side)

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> None:
        """Paint a chip cell, a link cell, a marker cell, or a plain cell.

        One ``PAINT_ROLE`` lookup per cell: each further role would be one
        more Python crossing per paint.
        """
        cell = index.data(PAINT_ROLE)
        if not isinstance(cell, CellPaint):
            super().paint(painter, option, index)
            return
        if cell.chip is not None:
            drawer = self._chip_drawer(cell.chip)
        elif cell.link:
            drawer = self._link_drawer(cell.link, cell.plain)
        elif cell.marker is not None:
            drawer = self._marker_drawer(cell.marker[0])
        else:
            super().paint(painter, option, index)
            return
        self._paint_cell(painter, option, index, drawer)

    def _paint_cell(
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
        draw_text: DrawText,
    ) -> None:
        """Paint the cell without its text, then let ``draw_text`` draw the content.

        The style draws background, selection and focus; ``draw_text`` gets the
        style's text rect and the initialised option, text included.
        """
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        text = opt.text
        opt.text = ""
        style = _style(opt)
        style.drawControl(
            QStyle.ControlElement.CE_ItemViewItem, opt, painter, opt.widget
        )
        opt.text = text
        rect = style.subElementRect(
            QStyle.SubElement.SE_ItemViewItemText, opt, opt.widget
        )
        painter.save()
        try:
            draw_text(painter, rect, opt)
        finally:
            painter.restore()

    def _chip_drawer(self, colour: QColor) -> DrawText:
        """Return a ``DrawText`` drawing a ``colour`` chip, then the elided text."""

        def draw(painter: QPainter, rect: QRect, opt: QStyleOptionViewItem) -> None:
            metrics = QFontMetrics(opt.font)
            chip = self.chip_rect(rect, metrics)
            painter.setPen(colour.darker(130))
            painter.setBrush(colour)
            painter.drawRect(chip.adjusted(0, 0, -1, -1))
            left = chip.right() + 1 + _CHIP_GAP
            text_rect = QRect(left, rect.top(), rect.right() - left + 1, rect.height())
            _draw_elided(painter, text_rect, opt)

        return draw

    @staticmethod
    def _marker_drawer(level: Attention) -> DrawText:
        """Return a ``DrawText`` drawing the "!", then the elided text after it."""

        def draw(painter: QPainter, rect: QRect, opt: QStyleOptionViewItem) -> None:
            bold = _marker_font(opt.font)
            left = rect.left() + _text_margin(opt)
            width = QFontMetrics(bold).horizontalAdvance(ATTENTION_MARKER)
            painter.setFont(bold)
            painter.setPen(_marker_colour(opt, level))
            painter.drawText(
                QRect(left, rect.top(), width, rect.height()),
                int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                ATTENTION_MARKER,
            )
            text_left = left + width + _MARKER_GAP
            text_rect = QRect(
                text_left, rect.top(), rect.right() - text_left + 1, rect.height()
            )
            _draw_elided(painter, text_rect, opt)

        return draw

    @staticmethod
    def _link_drawer(link: str, plain: bool) -> DrawText:
        """Return a ``DrawText`` drawing prefix, underlined ``link``, elided suffix.

        The link takes the palette's link colour, unless the cell is selected or
        ``plain`` (a dimmed / stale cell): then it keeps the text colour.
        """

        def draw(painter: QPainter, rect: QRect, opt: QStyleOptionViewItem) -> None:
            text = opt.text
            start = text.find(link)
            prefix, suffix = text[:start], text[start + len(link) :]
            margin = _text_margin(opt)
            area = rect.adjusted(margin, 0, -margin, 0)
            painter.setClipRect(area)
            metrics = QFontMetrics(opt.font)
            normal = _text_colour(opt)
            selected = bool(opt.state & QStyle.StateFlag.State_Selected)
            colour = (
                normal
                if plain or selected
                else opt.palette.color(QPalette.ColorRole.Link)
            )
            underlined = QFont(opt.font)
            underlined.setUnderline(True)
            align = int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            left = area.left()
            for raw_part, font, pen, elide in (
                (prefix, opt.font, normal, False),
                (link, underlined, colour, False),
                (suffix, opt.font, normal, True),
            ):
                width = area.right() - left + 1
                if not raw_part or width <= 0:
                    continue
                part = (
                    metrics.elidedText(raw_part, Qt.TextElideMode.ElideRight, width)
                    if elide
                    else raw_part
                )
                painter.setFont(font)
                painter.setPen(pen)
                painter.drawText(
                    QRect(left, area.top(), width, area.height()), align, part
                )
                left += metrics.horizontalAdvance(part)

        return draw

    def _view(self) -> QAbstractItemView | None:
        """Return the view this delegate was created for (its parent)."""
        parent = self.parent()
        return parent if isinstance(parent, QAbstractItemView) else None

    def _view_option(
        self, index: QModelIndex | QPersistentModelIndex
    ) -> QStyleOptionViewItem | None:
        """Return the initialised option of ``index`` as the view lays it out.

        Returns:
            The option; ``None`` without a view or for an invalid index.
        """
        view = self._view()
        if view is None or not index.isValid():
            return None
        opt = QStyleOptionViewItem()
        opt.initFrom(view)
        opt.rect = view.visualRect(index)
        opt.font = view.font()
        opt.widget = view
        self.initStyleOption(opt, index)
        return opt

    def link_rect(self, index: QModelIndex | QPersistentModelIndex) -> QRect | None:
        """Return the link text's rect in viewport coordinates; ``None`` without one.

        Laid out as ``_link_drawer`` paints it: the style's text rect, its text
        margin, then the advance of the text before the link.
        """
        opt = self._view_option(index)
        if opt is None:
            return None
        link = index.data(LINK_ROLE)
        start = _link_start(opt.text, link)
        if start < 0:
            return None
        text_rect = _style(opt).subElementRect(
            QStyle.SubElement.SE_ItemViewItemText, opt, opt.widget
        )
        metrics = QFontMetrics(opt.font)
        left = (
            text_rect.left()
            + _text_margin(opt)
            + metrics.horizontalAdvance(opt.text[:start])
        )
        width = metrics.horizontalAdvance(str(link))
        return QRect(left, text_rect.top(), width, text_rect.height())

    def _marker_rect(self, index: QModelIndex | QPersistentModelIndex) -> QRect | None:
        """Return the "!" rect in viewport coordinates; ``None`` without a marker.

        Laid out as ``_marker_drawer`` paints it: the style's text rect, its
        text margin, then the advance of ``ATTENTION_MARKER`` in the bold font.
        """
        if _marker_of(index) is None:
            return None
        opt = self._view_option(index)
        if opt is None:
            return None
        text_rect = _style(opt).subElementRect(
            QStyle.SubElement.SE_ItemViewItemText, opt, opt.widget
        )
        width = QFontMetrics(_marker_font(opt.font)).horizontalAdvance(ATTENTION_MARKER)
        left = text_rect.left() + _text_margin(opt)
        return QRect(left, text_rect.top(), width, text_rect.height())

    def helpEvent(
        self,
        event: QHelpEvent,
        view: QAbstractItemView,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> bool:
        """Show the marker text over the "!"; elsewhere the base tooltip.

        Returns:
            ``True`` when the marker text was shown; else the base result.
        """
        if event.type() == QEvent.Type.ToolTip:
            marker = _marker_of(index)
            rect = self._marker_rect(index)
            if marker is not None and rect is not None and rect.contains(event.pos()):
                QToolTip.showText(event.globalPos(), marker[1], view.viewport(), rect)
                return True
        return super().helpEvent(event, view, option, index)

    def _link_at(self, pos: QPoint) -> QModelIndex | None:
        """Return the index whose link contains viewport point ``pos``, else ``None``."""
        view = self._view()
        if view is None:
            return None
        index = view.indexAt(pos)
        rect = self.link_rect(index)
        return index if rect is not None and rect.contains(pos) else None

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        """Handle the viewport's mouse events over links; else the base filter.

        Move: hand cursor over a link. Double-click on a link: swallowed with the
        release after it, so the link opens once (on the first release) and
        ``doubleClicked`` is not emitted. Release on the link the press hit:
        ``link_clicked``, not swallowed, so selection behaves as usual; a drag
        that starts elsewhere and ends on a link opens nothing.

        Returns:
            ``True`` for a swallowed event; else the base result.
        """
        view = self._view()
        if (
            view is not None
            and obj is view.viewport()
            and isinstance(event, QMouseEvent)
            and self._mouse_event(view, event)
        ):
            return True
        return super().eventFilter(obj, event)

    def _mouse_event(self, view: QAbstractItemView, event: QMouseEvent) -> bool:
        """Handle one viewport mouse event over the links.

        Returns:
            ``True`` when the event is swallowed.
        """
        kind = event.type()
        pos = event.position().toPoint()
        if kind == QEvent.Type.MouseMove:
            if self._link_at(pos) is not None:
                view.viewport().setCursor(Qt.CursorShape.PointingHandCursor)
            else:
                view.viewport().unsetCursor()
            return False
        if event.button() != Qt.MouseButton.LeftButton:
            return False
        if kind == QEvent.Type.MouseButtonPress:
            index = self._link_at(pos)
            self._pressed_link = (
                QPersistentModelIndex(index) if index is not None else None
            )
            return False
        if kind == QEvent.Type.MouseButtonDblClick:
            self._pressed_link = None
            if self._link_at(pos) is None:
                return False
            self._swallow_release = True
            return True
        if kind == QEvent.Type.MouseButtonRelease:
            pressed, self._pressed_link = self._pressed_link, None
            if self._swallow_release:
                self._swallow_release = False
                return True
            index = self._link_at(pos)
            if (
                index is not None
                and pressed is not None
                and pressed == QPersistentModelIndex(index)
            ):
                self.link_clicked.emit(index.column(), index.data(KEY_ROLE))
        return False


def custom_columns(columns: Sequence[ColumnSpec]) -> list[int]:
    """Return the positions of the columns with a chip, a link, or the "!" marker."""
    return [
        i
        for i, spec in enumerate(columns)
        if spec.chip is not None
        or spec.link is not None
        or spec.id == NEXT_ACTION_COLUMN
    ]


def install_delegates(
    tree: QAbstractItemView, columns: Sequence[ColumnSpec]
) -> CellDelegate:
    """Install ``RowHeightDelegate`` tree-wide and one ``CellDelegate`` per custom column.

    Both are parented to ``tree``: ``CellDelegate`` finds its view through
    its parent.

    Returns:
        The ``CellDelegate``, for its ``link_clicked`` and as event filter.
    """
    tree.setItemDelegate(RowHeightDelegate(tree))
    cell = CellDelegate(tree)
    for column in custom_columns(columns):
        tree.setItemDelegateForColumn(column, cell)
    return cell
