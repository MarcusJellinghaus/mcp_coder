"""View → Label groups… (``extra_labels_dialog``): a checkable label list.

OK saves the ticked labels, in list order, through
``engine.set_extra_labels``; the engine's publish updates the tree. Never
imports ``main_window`` at module level: ``extensions`` imports this module.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
)

from mcp_coder.hub.core.actions.extra_labels import ExtraLabelsPayload
from mcp_coder.hub.core.model import IssueKey, RepoName
from mcp_coder.hub.core.results import ActionResult

from .base import HubEngineLike, RunAction
from .favourite_dialog import find_window
from .zoom import follow_zoom

if TYPE_CHECKING:
    from .main_window import HubMainWindow

__all__ = ["ExtraLabelsDialog", "open_extra_labels_dialog"]

_TITLE = "Label groups"


class ExtraLabelsDialog(QDialog):
    """Checkable list of labels; OK saves the ticked ones through the engine.

    ``labels`` lists ``payload.labels`` in order; a label is ticked when the
    saved choice holds it, compared casefolded.
    """

    def __init__(
        self,
        payload: ExtraLabelsPayload,
        window: HubMainWindow,
        engine: HubEngineLike,
    ) -> None:
        super().__init__(window)
        self.setWindowTitle(_TITLE)
        self._engine = engine

        chosen = {name.casefold() for name in payload.chosen}
        self.labels = QListWidget(self)
        self.labels.setObjectName("labels")
        for name in payload.labels:
            item = QListWidgetItem(name, self.labels)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(
                Qt.CheckState.Checked
                if name.casefold() in chosen
                else Qt.CheckState.Unchecked
            )

        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            self,
        )
        self.buttons.accepted.connect(self._on_ok)  # pylint: disable=no-member
        self.buttons.rejected.connect(self.reject)  # pylint: disable=no-member

        layout = QVBoxLayout(self)
        layout.addWidget(self.labels)
        layout.addWidget(self.buttons)
        follow_zoom(self)

    def ticked(self) -> list[str]:
        """Return the ticked labels in list order."""
        return [
            item.text()
            for item in (self.labels.item(i) for i in range(self.labels.count()))
            if item.checkState() == Qt.CheckState.Checked
        ]

    def _on_ok(self) -> None:
        """Save the ticked labels and close; the engine's future is not awaited."""
        self._engine.set_extra_labels(self.ticked())
        self.accept()


def open_extra_labels_dialog(
    result: ActionResult,
    key: IssueKey | None,
    repo: RepoName | None,
    engine: HubEngineLike,
    run_action: RunAction,
) -> None:
    """``UI_ACTIONS`` handler of ``extra_labels_dialog``: show the dialog.

    Non-modal, deleted when closed. A failed result, or no hub window to
    parent it on, opens nothing.

    Raises:
        TypeError: An ok result carries no ``ExtraLabelsPayload``.
    """
    del key, repo, run_action
    if not result.ok:
        return
    payload = result.payload
    if not isinstance(payload, ExtraLabelsPayload):
        raise TypeError(
            f"extra_labels_dialog result without an ExtraLabelsPayload: {payload!r}"
        )
    window = find_window()
    if window is None:
        return
    dialog = ExtraLabelsDialog(payload, window, engine)
    dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    dialog.setModal(False)
    dialog.show()
