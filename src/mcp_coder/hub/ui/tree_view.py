"""The hub's tree view: a QTreeView that logs the cost of each repaint at DEBUG."""

from __future__ import annotations

import logging
import time

from PySide6.QtGui import QPaintEvent
from PySide6.QtWidgets import QTreeView

__all__ = ["REPAINT_MESSAGE", "HubTreeView"]

logger = logging.getLogger(__name__)

REPAINT_MESSAGE = "Tree repaint %.1f ms wall, %.1f ms CPU"
"""DEBUG line per repaint; wall minus CPU is time spent waiting, e.g. for the GIL."""


class HubTreeView(QTreeView):
    """A ``QTreeView`` timing every repaint at DEBUG.

    ``QTreeView.paintEvent`` paints the whole viewport, so every model and
    delegate call of one repaint happens inside it.
    """

    def paintEvent(  # pylint: disable=invalid-name  # Qt override
        self, event: QPaintEvent
    ) -> None:
        """Paint as QTreeView does; at DEBUG, log wall and UI-thread CPU time."""
        if not logger.isEnabledFor(logging.DEBUG):
            super().paintEvent(event)
            return
        wall = time.perf_counter()
        cpu = time.thread_time()
        super().paintEvent(event)
        logger.debug(
            REPAINT_MESSAGE,
            (time.perf_counter() - wall) * 1000,
            (time.thread_time() - cpu) * 1000,
        )
