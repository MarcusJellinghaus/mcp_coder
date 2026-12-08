"""Zoom: one font size factor for the tree, the footer and the Repos dialog.

Column widths follow the zoom from stored base widths (pixels at zoom 1.0),
never by rescaling the current widths, so zooming in and out again restores
the exact widths.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QFont, QWheelEvent

__all__ = ["ZOOM_STEPS", "WheelZoomFilter", "step_zoom", "zoom_level", "zoomed_font"]

ZOOM_STEPS = (0.8, 0.9, 1.0, 1.1, 1.25, 1.5, 1.75, 2.0)
"""Zoom levels Zoom in / Zoom out step through; also the allowed range."""


def zoom_level(value: object) -> float:
    """Return ``value`` as a zoom level clamped to ``ZOOM_STEPS``; ``1.0`` if invalid.

    Reads a saved ``hub.json`` value: anything but a positive number is invalid.
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
        return 1.0
    return min(max(float(value), ZOOM_STEPS[0]), ZOOM_STEPS[-1])


def step_zoom(level: float, direction: int) -> float:
    """Return the next larger (``direction > 0``) or smaller step than ``level``.

    A level between two steps moves to the neighbouring step; at either end
    the level stays at that end. ``direction == 0`` returns ``level``.
    """
    if direction > 0:
        return next((step for step in ZOOM_STEPS if step > level), ZOOM_STEPS[-1])
    if direction < 0:
        smaller = [step for step in ZOOM_STEPS if step < level]
        return smaller[-1] if smaller else ZOOM_STEPS[0]
    return level


def zoomed_font(base: QFont, level: float) -> QFont:
    """Return a copy of ``base`` with its size multiplied by ``level``.

    A font sized in pixels (point size ``-1``) scales its pixel size instead.
    """
    font = QFont(base)
    if base.pointSizeF() > 0:
        font.setPointSizeF(base.pointSizeF() * level)
    elif base.pixelSize() > 0:
        font.setPixelSize(max(1, round(base.pixelSize() * level)))
    return font


class WheelZoomFilter(QObject):
    """Event filter: Ctrl+wheel calls ``on_step(+1 | -1)`` and is consumed.

    Consuming the event keeps the filtered view from scrolling.
    """

    def __init__(
        self, on_step: Callable[[int], None], parent: QObject | None = None
    ) -> None:
        super().__init__(parent)
        self._on_step = on_step

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        """Zoom on a Ctrl+wheel event.

        Returns:
            ``True`` for a Ctrl+wheel event (consumed), else ``False``.
        """
        del obj
        if event.type() != QEvent.Type.Wheel or not isinstance(event, QWheelEvent):
            return False
        if not event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            return False
        delta = event.angleDelta().y()
        if delta:
            self._on_step(1 if delta > 0 else -1)
        return True
