"""Zoom: one font size factor for the hub window and the dialogs that follow it.

The tree, the footer, the Repos dialog and every dialog that calls
``follow_zoom`` show the main window's zoom level. Dialogs that call
``follow_zoom`` follow only: they have no own zoom input.

Column widths follow the zoom from stored base widths (pixels at zoom 1.0),
never by rescaling the current widths, so zooming in and out again restores
the exact widths.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import partial

from PySide6.QtCore import QEvent, QObject, Qt, Signal
from PySide6.QtGui import QFont, QWheelEvent
from PySide6.QtWidgets import QApplication, QWidget

__all__ = [
    "ZOOM_STEPS",
    "WheelZoomFilter",
    "ZoomController",
    "find_zoom_controller",
    "follow_zoom",
    "set_zoomed_font",
    "step_zoom",
    "zoom_level",
    "zoomed_font",
]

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


class ZoomController(QObject):
    """The main window's zoom level, shared with the windows that follow it.

    The main window owns the level: it ``announce``s every applied level, and
    a follower (the Repos dialog) applies ``changed``. A follower's own zoom
    input goes through ``request``, so the main window applies and saves it
    and every follower then gets it via ``changed``.
    """

    changed = Signal(float)
    """The level now applied by the main window."""

    requested = Signal(float)
    """A level a follower asks the main window to apply."""

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.level = 1.0

    def announce(self, level: float) -> None:
        """Record ``level`` as applied; emit ``changed`` when it differs."""
        if level != self.level:
            self.level = level
            self.changed.emit(level)

    def request(self, level: float) -> None:
        """Ask the owner to apply ``level`` (emits ``requested``)."""
        self.requested.emit(level)


def find_zoom_controller(widget: QWidget | None) -> ZoomController | None:
    """Return the zoom controller of ``widget``'s window, else of any top-level window.

    Returns:
        The first ``ZoomController`` found, or ``None`` without one.
    """
    windows = [widget.window()] if widget is not None else []
    windows.extend(QApplication.topLevelWidgets())
    for window in windows:
        found = window.findChild(ZoomController)
        if found is not None:
            return found
    return None


def set_zoomed_font(widget: QWidget, level: float) -> None:
    """Set ``widget``'s font to the application font × ``level``."""
    widget.setFont(zoomed_font(QApplication.font(), level))


class _ZoomFollower(QObject):
    """Child of the followed widget; its bound slot is what ``changed`` connects to.

    A bound slot of a ``QObject`` child, never a lambda: the follower dies
    with the widget, so Qt drops the connection and a later ``changed`` never
    reaches a deleted dialog.
    """

    def __init__(self, apply: Callable[[float], None], parent: QObject) -> None:
        super().__init__(parent)
        self._apply = apply

    def on_changed(self, level: float) -> None:
        """Apply ``level`` to the followed widget."""
        self._apply(level)


def follow_zoom(widget: QWidget, apply: Callable[[float], None] | None = None) -> None:
    """Apply the hub zoom to ``widget`` now and on every change.

    A no-op without a ``ZoomController``. ``apply`` receives the level; it
    defaults to ``set_zoomed_font(widget, level)``. Call it once the widget's
    children exist.
    """
    # A dialog is its own window: search from its parent first.
    zoom = find_zoom_controller(widget.parentWidget() or widget)
    if zoom is None:
        return
    apply_level = apply if apply is not None else partial(set_zoomed_font, widget)
    follower = _ZoomFollower(apply_level, widget)
    apply_level(zoom.level)
    zoom.changed.connect(follower.on_changed)
