"""UI extension expanding each pinned group (Pinned & starred, "Label: X").

The handler runs on the model's ``layoutChanged``, emitted once the rows are in
place when an applied snapshot changes the tree's structure or order (a new
group is an insertion) and on every sort. A pinned group is expanded once and
then left alone while it stays in the tree, so a collapse by the user is
respected; when it disappears (View → Pinned & starred group switched off,
nothing pinned, starred or labelled left, label deselected) its next
appearance expands it again.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from PySide6.QtWidgets import QApplication

from ..core.groups import is_pinned_group
from ..core.model import GroupKey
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
    """Expand every pinned group whenever it appears in the tree."""
    expanded: set[GroupKey] = set()

    def on_layout(*_args: Any) -> None:
        snapshot = window.model.snapshot
        keys = (
            {n.key for n in snapshot.groups if is_pinned_group(n.key)}
            if snapshot is not None
            else set()
        )
        # in place: a group that disappeared is expanded again when it returns
        expanded.intersection_update(keys)
        for key in keys - expanded:
            index = window.model.index_of(key)
            if index.isValid():
                window.tree.expand(index)
                expanded.add(key)

    # pylint: disable-next=no-member  # inherited Qt signal
    window.model.layoutChanged.connect(on_layout)
