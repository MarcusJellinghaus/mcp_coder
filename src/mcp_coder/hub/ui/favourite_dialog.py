"""Starred rows on the UI side: Star / Unstar handler and Star an issue… dialog.

``add_favourite`` (Star) / ``remove_favourite`` (Unstar) are no-ops in the
core (an action cannot write settings); their shared handler here writes the
local list through the engine once the action ran ok.

View → Star an issue… (``add_favourite_dialog``) opens ``AddFavouriteDialog``:
the typed key is looked up in the window's last snapshot (no GitHub request),
an open issue is written through the engine and its row selected. Never
imports ``main_window`` at module level: ``extensions`` imports this module.
"""

from __future__ import annotations

import contextlib
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QVBoxLayout,
)

from mcp_coder.hub.core.actions.favourites import AddFavouritePayload
from mcp_coder.hub.core.favourite_input import lookup_message, parse_issue_input
from mcp_coder.hub.core.model import IssueKey, RepoName
from mcp_coder.hub.core.repos import RepoRef
from mcp_coder.hub.core.results import ActionResult

from .base import HubEngineLike, RunAction
from .zoom import follow_zoom

if TYPE_CHECKING:
    from concurrent.futures import Future

    from .main_window import HubMainWindow

__all__ = [
    "HIDDEN_MESSAGE",
    "AddFavouriteDialog",
    "find_window",
    "open_add_favourite_dialog",
    "set_favourite_handler",
]

HIDDEN_MESSAGE = "starred — hidden by a Show button or a column filter"
_HIDDEN_TIMEOUT_MS = 10_000
_TITLE = "Star an issue"
_PLACEHOLDER = "123, repo#123, owner/repo#123 or issue URL"


def set_favourite_handler(  # pylint: disable=too-many-arguments
    result: ActionResult,
    key: IssueKey | None,
    repo: RepoName | None,
    engine: HubEngineLike,
    run_action: RunAction,
    *,
    on: bool,
) -> None:
    """Star (``on``) or unstar the row after an ok run.

    A failed run (e.g. the row is busy) or a missing key changes nothing.
    The engine's future is not awaited: its publish updates the tree.
    """
    del repo, run_action
    if not result.ok or key is None:
        return
    engine.set_local_favourite(key, on)


class AddFavouriteDialog(QDialog):
    """One text field and a repo dropdown; OK adds an open cached issue.

    ``repo_combo`` lists the payload's repos and is used only for a bare
    number. Errors (parse, closed, not found) stay in ``error``. After the
    engine's write, ``added`` brings the key back to the UI thread.
    """

    added = Signal(object)
    """Emitted with the ``IssueKey`` once the engine's write finished, from
    any thread; queued, so the snapshot holding the row is applied first."""

    def __init__(
        self,
        payload: AddFavouritePayload,
        window: HubMainWindow,
        engine: HubEngineLike,
    ) -> None:
        super().__init__(window)
        self.setWindowTitle(_TITLE)
        self._repos = payload.repos
        self._window = window
        self._engine = engine

        self.input = QLineEdit(self)
        self.input.setPlaceholderText(_PLACEHOLDER)
        self.repo_combo = QComboBox(self)
        for ref in self._repos:
            self.repo_combo.addItem(ref.name)
        self.repo_combo.setCurrentIndex(self._default_repo_index())
        self.error = QLabel(self)
        self.error.setTextFormat(Qt.TextFormat.PlainText)
        self.error.setWordWrap(True)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            self,
        )
        self.ok_button = buttons.button(QDialogButtonBox.StandardButton.Ok)
        buttons.accepted.connect(self._on_ok)  # pylint: disable=no-member
        buttons.rejected.connect(self.reject)  # pylint: disable=no-member

        form = QFormLayout()
        form.addRow("Issue", self.input)
        form.addRow("Repo", self.repo_combo)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self.error)
        layout.addWidget(buttons)

        # Explicitly queued: with a resolved future the done callback runs on
        # the UI thread, and an auto connection would then run ahead of the
        # bridge's posted snapshot delivery.
        self.added.connect(self._on_added, Qt.ConnectionType.QueuedConnection)
        self._prefill_from_clipboard()
        follow_zoom(self)

    def selected_repo(self) -> RepoRef | None:
        """Return the repo chosen in ``repo_combo``; ``None`` without repos."""
        index = self.repo_combo.currentIndex()
        return self._repos[index] if 0 <= index < len(self._repos) else None

    def _default_repo_index(self) -> int:
        """Return the selected row's repo position, else 0."""
        window = self._window
        row = window.model.row_view(window.tree.currentIndex())
        if row is not None:
            for position, ref in enumerate(self._repos):
                if ref.name == row.repo_name:
                    return position
        return 0

    def _prefill_from_clipboard(self) -> None:
        """Put the clipboard text into ``input`` when it is an issue URL."""
        text = QApplication.clipboard().text().strip()
        if not text.startswith("http"):
            return
        if not isinstance(
            parse_issue_input(text, self._repos, self.selected_repo()), str
        ):
            self.input.setText(text)

    def _on_ok(self) -> None:
        """Parse and look up the input; write an open issue, else show why not."""
        parsed = parse_issue_input(self.input.text(), self._repos, self.selected_repo())
        if isinstance(parsed, str):
            self.error.setText(parsed)
            return
        snapshot = self._window.model.snapshot
        message = lookup_message(parsed, snapshot.issues if snapshot else {})
        if message is not None:
            self.error.setText(message)
            return
        self.error.clear()
        self.ok_button.setEnabled(False)
        key = parsed

        def done(_future: Future[None]) -> None:
            # RuntimeError: closed (and deleted) while waiting; the publish
            # still shows the row.
            with contextlib.suppress(RuntimeError):
                self.added.emit(key)

        self._engine.set_local_favourite(key, True).add_done_callback(done)

    def _on_added(self, key: IssueKey) -> None:
        """Select the new row, or say in the footer why it is not listed; close."""
        if not self._window.select_issue(key):
            self._window.footer.show_message(HIDDEN_MESSAGE, _HIDDEN_TIMEOUT_MS)
        self.accept()


def find_window() -> HubMainWindow | None:
    """Return the active hub window, else the first one; ``None`` without one."""
    # Imported here: ``main_window`` imports ``extensions``, which imports
    # this module.
    # pylint: disable-next=import-outside-toplevel
    from .main_window import HubMainWindow  # noqa: PLC0415  # import cycle

    active = QApplication.activeWindow()
    if isinstance(active, HubMainWindow):
        return active
    for widget in QApplication.topLevelWidgets():
        if isinstance(widget, HubMainWindow):
            return widget
    return None


def open_add_favourite_dialog(
    result: ActionResult,
    key: IssueKey | None,
    repo: RepoName | None,
    engine: HubEngineLike,
    run_action: RunAction,
) -> None:
    """``UI_ACTIONS`` handler of ``add_favourite_dialog``: show the dialog.

    Non-modal, deleted when closed. A failed result, or no hub window to
    parent it on, opens nothing.

    Raises:
        TypeError: An ok result carries no ``AddFavouritePayload``.
    """
    del key, repo, run_action
    if not result.ok:
        return
    payload = result.payload
    if not isinstance(payload, AddFavouritePayload):
        raise TypeError(
            f"add_favourite_dialog result without an AddFavouritePayload: {payload!r}"
        )
    window = find_window()
    if window is None:
        return
    dialog = AddFavouriteDialog(payload, window, engine)
    dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    dialog.setModal(False)
    dialog.show()
