"""The hub's tree view: a QTreeView that sums its repaint costs at DEBUG."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtGui import QPaintEvent
from PySide6.QtWidgets import QTreeView, QWidget

__all__ = ["REPAINT_MESSAGE", "REPAINT_WINDOW_SECONDS", "HubTreeView"]

logger = logging.getLogger(__name__)

REPAINT_MESSAGE = (
    "Tree repaints: %d in %.1f s, wall %.1f ms total / %.1f ms max, %.1f ms CPU"
)
"""DEBUG summary per window; wall minus CPU is time spent waiting, e.g. for the GIL."""

REPAINT_WINDOW_SECONDS = 1.0
"""Length of one summary window; a line per repaint would flood the UI thread's log."""


@dataclass
class _RepaintWindow:
    """Repaint timings summed since ``start``, in seconds."""

    start: float
    count: int = 0
    wall: float = 0.0
    wall_max: float = 0.0
    cpu: float = 0.0


class HubTreeView(QTreeView):
    """A ``QTreeView`` summing its repaint costs at DEBUG.

    ``QTreeView.paintEvent`` paints the whole viewport, so every model and
    delegate call of one repaint happens inside it. The first repaint that
    ends ``REPAINT_WINDOW_SECONDS`` or more after its window started logs one
    ``REPAINT_MESSAGE`` line and opens a new window; a window without a later
    repaint stays unlogged.
    """

    def __init__(
        self,
        parent: QWidget | None = None,
        clock: Callable[[], float] = time.perf_counter,
    ) -> None:
        """Create the view; ``clock`` measures wall time and the window."""
        super().__init__(parent)
        self._clock = clock
        self._window: _RepaintWindow | None = None

    def paintEvent(  # pylint: disable=invalid-name  # Qt override
        self, event: QPaintEvent
    ) -> None:
        """Paint as QTreeView does; at DEBUG, add the wall and CPU time to the window."""
        if not logger.isEnabledFor(logging.DEBUG):
            super().paintEvent(event)
            return
        start = self._clock()
        cpu = time.thread_time()
        super().paintEvent(event)
        end = self._clock()
        cpu = time.thread_time() - cpu
        window = self._window
        if window is None:
            window = self._window = _RepaintWindow(start)
        wall = end - start
        window.count += 1
        window.wall += wall
        window.wall_max = max(window.wall_max, wall)
        window.cpu += cpu
        if end - window.start >= REPAINT_WINDOW_SECONDS:
            logger.debug(
                REPAINT_MESSAGE,
                window.count,
                end - window.start,
                window.wall * 1000,
                window.wall_max * 1000,
                window.cpu * 1000,
            )
            self._window = None
