"""UI extension expanding the Favourites group the first time it appears.

The handler runs on the model's ``layoutChanged``, emitted once the rows are in
place when an applied snapshot changes the tree's structure or order (a new
Favourites group is an insertion) and on every sort. After the first
expansion it does nothing for the rest of the run, so a later collapse by the
user is respected.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from PySide6.QtWidgets import QApplication

from ..core.groups import FAVOURITES_KEY
from .base import HubEngineLike

if TYPE_CHECKING:
    from .adapter import QtSnapshotBridge
    from .main_window import HubMainWindow

__all__ = ["install"]


def install(
    window: HubMainWindow,
    bridge: QtSnapshotBridge,  # pylint: disable=unused-argument
    app: QApplication,  # pylint: disable=unused-argument
    engine: HubEngineLike,  # pylint: disable=unused-argument
) -> None:
    """Expand the Favourites group the first time it appears in this run."""
    done = False

    def on_layout(*_args: Any) -> None:
        nonlocal done
        if done:
            return
        index = window.model.index_of(FAVOURITES_KEY)
        if index.isValid():
            window.tree.expand(index)
            done = True

    # pylint: disable-next=no-member  # inherited Qt signal
    window.model.layoutChanged.connect(on_layout)
