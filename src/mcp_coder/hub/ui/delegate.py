"""Tree-wide cell delegate: row height, the inline action button, the chip, links.

Installed for every column, because the tree's uniform row height comes from
the size hint of every column. The button is drawn with the style (no widget
per row) only in cells whose ``INLINE_ACTION_ROLE`` holds an ``Action``; a
left-button release inside it emits ``inline_clicked``. A cell whose
``CHIP_ROLE`` holds a ``QColor`` gets a colour square before its text, over
the cell's normal background. A cell whose ``LINK_ROLE`` text occurs in its
display text draws that part underlined in the link colour; the delegate,
installed as event filter on the view's viewport, shows a hand cursor over it
and emits ``link_clicked`` on a left-button release on it.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import (
    QAbstractItemModel,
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
from PySide6.QtGui import QColor, QFont, QFontMetrics, QMouseEvent, QPainter, QPalette
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionButton,
    QStyleOptionViewItem,
    QWidget,
)

from ..core.actions.base import Action
from .tree_model import CHIP_ROLE, INLINE_ACTION_ROLE, KEY_ROLE, LINK_ROLE

__all__ = ["CellDelegate"]

_PADDING = 16
"""Horizontal space added to the label's text advance, in pixels."""
_ROW_PADDING = 10
"""Vertical space added to the font height for every row, in pixels."""
_CHIP_SCALE = 0.6
"""Chip side as a fraction of the font height."""
_CHIP_INSET = 3
"""Space between the text rect's left edge and the chip, in pixels."""
_CHIP_GAP = 4
"""Space between the chip and the text, in pixels."""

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


class CellDelegate(QStyledItemDelegate):
    """Sizes every cell; paints inline buttons, chips and links; hit-tests links."""

    inline_clicked = Signal(str, object)
    """Action id and the row's ``IssueKey``."""

    link_clicked = Signal(int, object)
    """Column and the row's ``IssueKey`` of a clicked link."""

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._swallow_release = False
        # The link under the last left-button press; a release opens a link
        # only when it lands on this same link.
        self._pressed_link: QPersistentModelIndex | None = None

    def sizeHint(
        self,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> QSize:
        """Return the base hint, at least font height + ``_ROW_PADDING`` tall."""
        hint = super().sizeHint(option, index)
        height = max(hint.height(), option.fontMetrics.height() + _ROW_PADDING)
        return QSize(hint.width(), height)

    @staticmethod
    def button_rect(option: QStyleOptionViewItem, label: str) -> QRect:
        """Return the button's rect: right-aligned, text width + padding."""
        cell = option.rect
        width = option.fontMetrics.horizontalAdvance(label) + _PADDING
        return QRect(cell.right() - width + 1, cell.top() + 1, width, cell.height() - 2)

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
        """Paint a chip cell, a link cell, a cell with its button, or a plain cell."""
        colour = index.data(CHIP_ROLE)
        if isinstance(colour, QColor):
            self._paint_cell(painter, option, index, self._chip_drawer(colour))
            return
        link = index.data(LINK_ROLE)
        if _link_start(str(index.data(Qt.ItemDataRole.DisplayRole) or ""), link) >= 0:
            plain = isinstance(index.data(Qt.ItemDataRole.ForegroundRole), QColor)
            drawer = self._link_drawer(str(link), plain)
            self._paint_cell(painter, option, index, drawer)
            return
        action = index.data(INLINE_ACTION_ROLE)
        if not isinstance(action, Action):
            super().paint(painter, option, index)
            return
        button = self.button_rect(option, action.label)
        cell = QStyleOptionViewItem(option)
        cell.rect = option.rect.adjusted(0, 0, -button.width(), 0)
        super().paint(painter, cell, index)

        button_option = QStyleOptionButton()
        button_option.text = action.label
        button_option.rect = button
        button_option.state = QStyle.StateFlag.State_Enabled
        _style(option).drawControl(
            QStyle.ControlElement.CE_PushButton, button_option, painter, option.widget
        )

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
            painter.setFont(opt.font)
            painter.setPen(_text_colour(opt))
            elided = metrics.elidedText(
                opt.text, Qt.TextElideMode.ElideRight, text_rect.width()
            )
            painter.drawText(text_rect, int(opt.displayAlignment), elided)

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
            for part, font, pen, elide in (
                (prefix, opt.font, normal, False),
                (link, underlined, colour, False),
                (suffix, opt.font, normal, True),
            ):
                width = area.right() - left + 1
                if not part or width <= 0:
                    continue
                if elide:
                    part = metrics.elidedText(part, Qt.TextElideMode.ElideRight, width)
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

    def link_rect(self, index: QModelIndex | QPersistentModelIndex) -> QRect | None:
        """Return the link text's rect in viewport coordinates; ``None`` without one.

        Laid out as ``_link_drawer`` paints it: the style's text rect, its text
        margin, then the advance of the text before the link.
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
        link = index.data(LINK_ROLE)
        start = _link_start(opt.text, link)
        if start < 0:
            return None
        text_rect = _style(opt).subElementRect(
            QStyle.SubElement.SE_ItemViewItemText, opt, view
        )
        metrics = QFontMetrics(opt.font)
        left = (
            text_rect.left()
            + _text_margin(opt)
            + metrics.horizontalAdvance(opt.text[:start])
        )
        width = metrics.horizontalAdvance(str(link))
        return QRect(left, text_rect.top(), width, text_rect.height())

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

    def editorEvent(
        self,
        event: QEvent,
        model: QAbstractItemModel,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> bool:
        """Emit ``inline_clicked`` for a left-button release on the button.

        Returns:
            ``True`` when the release hit the button; else the base result.
        """
        if (
            event.type() == QEvent.Type.MouseButtonRelease
            and isinstance(event, QMouseEvent)
            and event.button() == Qt.MouseButton.LeftButton
        ):
            action = index.data(INLINE_ACTION_ROLE)
            if isinstance(action, Action) and self.button_rect(
                option, action.label
            ).contains(event.position().toPoint()):
                self.inline_clicked.emit(action.id, index.data(KEY_ROLE))
                return True
        return super().editorEvent(event, model, option, index)
