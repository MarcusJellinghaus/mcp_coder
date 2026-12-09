"""Title takes the tree viewport's leftover width; default window geometry.

Title is a normal interactive section, not a ``QHeaderView.Stretch`` one: a
stretch section ignores ``setColumnWidth`` and resizes on every window resize.
It is sized from the tree viewport's resize, which also covers a dock or a
scroll bar shrinking the viewport without a window resize.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QEvent, QObject, QRect
from PySide6.QtWidgets import QStyle, QTreeView, QWidget

__all__ = [
    "TITLE_MIN_WIDTH",
    "TitleFitter",
    "default_geometry",
    "fit_title",
    "title_min_width",
]

TITLE_MIN_WIDTH = 200
"""Title's minimum width at zoom 1.0; narrower viewports get a scroll bar."""


def title_min_width(zoom: float) -> int:
    """Return Title's minimum width at ``zoom``: ``TITLE_MIN_WIDTH`` × zoom."""
    return round(TITLE_MIN_WIDTH * zoom)


def fit_title(tree: QTreeView, title_column: int, min_width: int) -> None:
    """Give ``title_column`` the viewport width the other visible columns leave.

    Header signals stay connected: ``QTreeView`` repaints and updates its scroll
    range from ``sectionResized``. A hidden Title is left alone.
    """
    if tree.isColumnHidden(title_column):
        return
    others = sum(
        tree.columnWidth(column)
        for column in range(tree.header().count())
        if column != title_column and not tree.isColumnHidden(column)
    )
    target = max(min_width, tree.viewport().width() - others)
    if tree.columnWidth(title_column) != target:
        tree.setColumnWidth(title_column, target)


class TitleFitter(QObject):
    """Event filter on ``tree.viewport()``: refit Title on every viewport resize."""

    def __init__(
        self, tree: QTreeView, title_column: int, min_width: Callable[[], int]
    ) -> None:
        super().__init__(tree)
        self._tree = tree
        self._title_column = title_column
        self._min_width = min_width
        tree.viewport().installEventFilter(self)

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        """Refit Title on a viewport resize.

        Returns:
            Always ``False``: the event is never consumed.
        """
        if event.type() == QEvent.Type.Resize and obj is self._tree.viewport():
            fit_title(self._tree, self._title_column, self._min_width())
        return False


def default_geometry(window: QWidget) -> QRect:
    """Return a client rect that, with the window frame, fits the available screen."""
    screen = window.screen()
    available = screen.availableGeometry()
    style = window.style()
    title_bar = style.pixelMetric(QStyle.PixelMetric.PM_TitleBarHeight)
    frame = style.pixelMetric(QStyle.PixelMetric.PM_DefaultFrameWidth)
    return available.adjusted(frame, title_bar + frame, -frame, -frame)
