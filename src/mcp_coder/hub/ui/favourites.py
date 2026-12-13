"""UI extension expanding the Pinned & starred group each time it appears.

The handler runs on the model's ``layoutChanged``, emitted once the rows are in
place when an applied snapshot changes the tree's structure or order (a new
Pinned & starred group is an insertion) and on every sort. Once expanded it
does nothing while the group stays in the tree, so a collapse by the user is
respected; when the group disappears (View → Pinned & starred group switched
off, nothing pinned or starred left) the next appearance expands it again.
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
    """Expand the Pinned & starred group whenever it appears in the tree."""
    done = False

    def on_layout(*_args: Any) -> None:
        nonlocal done
        index = window.model.index_of(FAVOURITES_KEY)
        if not index.isValid():
            done = False
            return
        if not done:
            window.tree.expand(index)
            done = True

    # pylint: disable-next=no-member  # inherited Qt signal
    window.model.layoutChanged.connect(on_layout)
