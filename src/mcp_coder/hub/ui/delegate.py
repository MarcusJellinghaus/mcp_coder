"""Tree-wide cell delegate: row height, the inline action button, the chip.

Installed for every column, because the tree's uniform row height comes from
the size hint of every column. The button is drawn with the style (no widget
per row) only in cells whose ``INLINE_ACTION_ROLE`` holds an ``Action``; a
left-button release inside it emits ``inline_clicked``. A cell whose
``CHIP_ROLE`` holds a ``QColor`` gets a colour square before its text, over
the cell's normal background.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import (
    QAbstractItemModel,
    QEvent,
    QModelIndex,
    QPersistentModelIndex,
    QRect,
    QSize,
    Qt,
    Signal,
)
from PySide6.QtGui import QColor, QFontMetrics, QMouseEvent, QPainter, QPalette
from PySide6.QtWidgets import (
    QApplication,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionButton,
    QStyleOptionViewItem,
    QWidget,
)

from ..core.actions.base import Action
from .tree_model import CHIP_ROLE, INLINE_ACTION_ROLE, KEY_ROLE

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


class CellDelegate(QStyledItemDelegate):
    """Sizes every cell; paints an ``INLINE_ACTION_ROLE`` action as a button."""

    inline_clicked = Signal(str, object)
    """Action id and the row's ``IssueKey``."""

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
        """Paint a chip cell, a cell narrowed by its button, or a plain cell."""
        colour = index.data(CHIP_ROLE)
        if isinstance(colour, QColor):
            self._paint_cell(painter, option, index, self._chip_drawer(colour))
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
