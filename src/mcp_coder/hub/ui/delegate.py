"""Tree-wide cell delegate: row height and the inline action button.

Installed for every column, because the tree's uniform row height comes from
the size hint of every column. The button is drawn with the style (no widget
per row) only in cells whose ``INLINE_ACTION_ROLE`` holds an ``Action``; a
left-button release inside it emits ``inline_clicked``.
"""

from __future__ import annotations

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
from PySide6.QtGui import QMouseEvent, QPainter
from PySide6.QtWidgets import (
    QApplication,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionButton,
    QStyleOptionViewItem,
    QWidget,
)

from ..core.actions.base import Action
from .tree_model import INLINE_ACTION_ROLE, KEY_ROLE

__all__ = ["CellDelegate"]

_PADDING = 16
"""Horizontal space added to the label's text advance, in pixels."""
_ROW_PADDING = 10
"""Vertical space added to the font height for every row, in pixels."""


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

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> None:
        """Paint the cell narrowed by the button, then the button."""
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
        widget: QWidget | None = option.widget
        style = widget.style() if widget is not None else QApplication.style()
        style.drawControl(
            QStyle.ControlElement.CE_PushButton, button_option, painter, widget
        )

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
