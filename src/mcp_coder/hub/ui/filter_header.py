"""UI extension decorating the table header with per-column filter glyphs.

Every filterable column's header section gets a ``▾`` glyph at its right edge,
bold and coloured while the column is filtered. A left click on the glyph
opens the column's filter popup; right clicks (column chooser) and clicks on
the label (sorting) pass through. The View menu gets "Clear all filters".
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING, cast

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, Qt
from PySide6.QtGui import QColor, QMouseEvent, QPainter
from PySide6.QtWidgets import (
    QApplication,
    QHeaderView,
    QProxyStyle,
    QStyle,
    QStyleOption,
    QStyleOptionHeader,
    QWidget,
)

from ..core.columns.base import ColumnSpec
from ..core.filters import filterable_columns
from ..core.model import HubSnapshot
from .base import HubEngineLike
from .filter_popup import show_filter_popup

if TYPE_CHECKING:
    from .adapter import QtSnapshotBridge
    from .main_window import HubMainWindow

__all__ = ["ACTIVE_COLOUR", "GLYPH", "ICON_WIDTH", "FilterHeaderStyle", "install"]

GLYPH = "▾"
ICON_WIDTH = 14
"""Width in pixels taken from the right edge of a filterable section's label."""
ACTIVE_COLOUR = QColor("#0b5ed7")
"""Glyph colour of a filtered column."""

_MOUSE_EVENTS = (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease)


class FilterHeaderStyle(QProxyStyle):
    """Paints a filter glyph in filterable header sections and opens their popup.

    Also the event filter of the header viewport: left press / release on a
    painted glyph is consumed and opens the popup; everything else passes
    through.
    """

    def __init__(
        self,
        columns: Sequence[ColumnSpec],
        on_click: Callable[[int, QPoint], None],
    ) -> None:
        # Never QProxyStyle(app.style()): that takes ownership of the app style.
        super().__init__()
        self._columns = tuple(columns)
        self._filterable = frozenset(filterable_columns(self._columns))
        self._on_click = on_click
        self._pressed: int | None = None
        self.active: set[str] = set()
        """Ids of the filtered columns."""
        self.icon_rects: dict[int, QRect] = {}
        """Section -> glyph rect, in header viewport coordinates."""

    def _is_filterable(self, section: int) -> bool:
        return (
            0 <= section < len(self._columns)
            and self._columns[section].id in self._filterable
        )

    def drawControl(  # pylint: disable=invalid-name  # Qt override
        self,
        element: QStyle.ControlElement,
        option: QStyleOption,
        painter: QPainter,
        widget: QWidget | None = None,
    ) -> None:
        """Draw a filterable section's label narrowed, with the glyph beside it."""
        if (
            element != QStyle.ControlElement.CE_HeaderLabel
            or not isinstance(option, QStyleOptionHeader)
            or not self._is_filterable(option.section)
        ):
            super().drawControl(element, option, painter, widget)
            return
        section = option.section
        rect = option.rect
        icon = QRect(
            rect.right() - ICON_WIDTH + 1, rect.top(), ICON_WIDTH, rect.height()
        )
        label = QStyleOptionHeader(option)
        label.rect = rect.adjusted(0, 0, -ICON_WIDTH, 0)
        super().drawControl(element, label, painter, widget)

        painter.save()
        if self._columns[section].id in self.active:
            font = painter.font()
            font.setBold(True)
            painter.setFont(font)
            painter.setPen(ACTIVE_COLOUR)
        else:
            painter.setPen(option.palette.buttonText().color())
        painter.drawText(icon, Qt.AlignmentFlag.AlignCenter, GLYPH)
        painter.restore()
        self.icon_rects[section] = icon

    def eventFilter(  # pylint: disable=invalid-name  # Qt override
        self, watched: QObject, event: QEvent
    ) -> bool:
        """Consume a left press / release on a glyph; open the popup on release.

        Returns:
            ``True`` for a consumed event; ``False`` passes it to the header.
        """
        if event.type() not in _MOUSE_EVENTS:
            return False
        mouse = cast(QMouseEvent, event)
        header = watched.parent()
        if mouse.button() != Qt.MouseButton.LeftButton or not isinstance(
            header, QHeaderView
        ):
            return False
        viewport = cast(QWidget, watched)
        pos = mouse.position().toPoint()
        section = header.logicalIndexAt(pos)
        icon = self.icon_rects.get(section)
        if icon is None or not icon.contains(pos):
            self._pressed = None
            return False
        if event.type() == QEvent.Type.MouseButtonPress:
            self._pressed = section
            return True
        pressed, self._pressed = self._pressed, None
        if pressed != section:
            # The press went to the header (label, resize grip): so does the release.
            return False
        self._on_click(section, viewport.mapToGlobal(icon.bottomLeft()))
        return True


def install(
    window: HubMainWindow,
    bridge: QtSnapshotBridge,
    app: QApplication,  # pylint: disable=unused-argument
    engine: HubEngineLike,
) -> None:
    """Decorate the window's header, follow snapshots, add View → Clear all filters."""
    # Same order as the window's columns: section index = list index.
    columns = sorted(engine.columns, key=lambda spec: spec.order)

    def on_click(section: int, pos: QPoint) -> None:
        # The popup stays alive through its parent, the window.
        show_filter_popup(window, engine, columns[section], pos)

    style = FilterHeaderStyle(columns, on_click)
    style.setParent(window)
    header = window.tree.header()
    header.setStyle(style)
    header.viewport().installEventFilter(style)

    # This closure is the Python reference keeping ``style`` alive.
    def on_snapshot(snapshot: HubSnapshot) -> None:
        # Repaint only when the set of filtered columns changes: most snapshots
        # keep it, and a header repaint per snapshot costs UI thread time.
        active = set(snapshot.column_filters)
        if active == style.active:
            return
        style.active = active
        header.viewport().update()

    bridge.snapshot_ready.connect(on_snapshot)

    def clear_all(_checked: bool = False) -> None:
        engine.set_column_filters({})

    clear = window.menu("View").addAction("Clear all filters")
    clear.triggered.connect(clear_all)  # pylint: disable=no-member
