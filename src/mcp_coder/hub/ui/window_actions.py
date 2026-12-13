"""The hub window's action path.

Row menu, link and double-click, footer message and UI handlers.
The row menu ends with Details…, a UI-only entry (not a core Action) that shows
the row's details in a read-only dialog.
"""

from __future__ import annotations

from collections.abc import Sequence
from concurrent.futures import Future
from functools import partial

from PySide6.QtCore import QModelIndex, QPersistentModelIndex, QPoint
from PySide6.QtWidgets import QMainWindow, QMenu, QMessageBox, QTreeView

from ..core import actions
from ..core.actions.base import Action, applicable_actions
from ..core.columns.base import ColumnSpec
from ..core.diagnostics import key_text, row_details_text
from ..core.model import IssueKey, RepoName, RowView
from ..core.results import ActionResult
from . import extensions
from .adapter import QtSnapshotBridge
from .base import HubEngineLike
from .footer import FooterBar
from .text_dialog import show_text_dialog
from .tree_model import HubTreeModel

__all__ = ["DETAILS_LABEL", "WindowActions"]

_MESSAGE_TIMEOUT_MS = 10_000
"""How long a failed action's message or a refusal stays in the footer."""

DETAILS_LABEL = "Details…"
"""Text of the last row-menu entry."""


class WindowActions(QMainWindow):
    """Action dispatch of the hub window.

    Row menu, links, double-click and footer messages.
    ``HubMainWindow.__init__`` sets the attributes annotated here.
    """

    _engine: HubEngineLike
    _bridge: QtSnapshotBridge
    model: HubTreeModel
    tree: QTreeView
    footer: FooterBar
    _columns: tuple[ColumnSpec, ...]

    def run_action(
        self,
        action_id: str,
        key: IssueKey | None = None,
        repo: RepoName | None = None,
    ) -> None:
        """Send an action to the engine; the result is handled on the UI thread.

        Never blocks: the future's callback may run on a worker thread, so it
        hops to the UI thread through ``bridge.invoke``.
        """
        future = self._engine.run_action(action_id, key, repo)

        def done(finished: Future[ActionResult]) -> None:
            result = finished.result()
            self._bridge.invoke.emit(
                lambda: self._action_done(action_id, key, repo, result)
            )

        future.add_done_callback(done)

    def _action_done(
        self,
        action_id: str,
        key: IssueKey | None,
        repo: RepoName | None,
        result: ActionResult,
    ) -> None:
        """Show a failure in the footer; hand every result to its UI handler."""
        if not result.ok:
            self._show_message(result.message)
        handler = extensions.UI_ACTIONS.get(action_id)
        if handler is not None:
            handler(result, key, repo, self._engine, self.run_action)

    def _show_message(self, text: str) -> None:
        """Show ``text`` in the footer's message slot for ``_MESSAGE_TIMEOUT_MS``."""
        self.footer.show_message(text, _MESSAGE_TIMEOUT_MS)

    def _row_actions(self, row: RowView) -> list[Action]:
        snapshot = self.model.snapshot
        if snapshot is None:
            return []
        return applicable_actions(
            actions.ACTIONS, row=row, repo=None, snapshot=snapshot, scope="row"
        )

    def _trigger(self, action: Action, row: RowView) -> None:
        """Ask the action's confirmation (if any), then run it on ``row``."""
        text = action.confirm(row) if action.confirm else None
        if text:
            answer = QMessageBox.question(self, action.label, text)
            if answer != QMessageBox.StandardButton.Yes:
                return
        self.run_action(action.id, row.key, None)

    def row_menu(self, index: QModelIndex | QPersistentModelIndex) -> QMenu | None:
        """Return the context menu of the row at ``index`` (built, not shown).

        Returns:
            The applying row actions in registry order, a separator, then
            Details… (no separator without actions); ``None`` only for a
            label-only group or an invalid index.
        """
        row = self.model.row_view(index)
        if row is None:
            return None
        menu = QMenu(self)
        for action in self._row_actions(row):
            entry = menu.addAction(action.label)
            entry.triggered.connect(partial(self._on_menu_entry, action, row))
        if menu.actions():
            menu.addSeparator()
        details = menu.addAction(DETAILS_LABEL)
        details.triggered.connect(partial(self._show_details, row))
        return menu

    def _show_details(self, row: RowView, _checked: bool = False) -> None:
        """Slot of Details…: the row's details in a read-only dialog with Copy."""
        title = f"Details — {key_text(row.key)}"
        show_text_dialog(title, row_details_text(row), self, copy=True)

    def _on_menu_entry(
        self, action: Action, row: RowView, _checked: bool = False
    ) -> None:
        """Slot of a row menu entry; ``triggered`` passes ``checked``."""
        self._trigger(action, row)

    def _on_row_menu_requested(self, pos: QPoint) -> None:
        menu = self.row_menu(self.tree.indexAt(pos))
        if menu is not None:
            menu.exec(self.tree.viewport().mapToGlobal(pos))
            # One menu per right-click: without this they pile up on the window.
            menu.deleteLater()

    def _on_link(self, column: int, key: IssueKey) -> None:
        """Run the column's first applicable ``double_click`` action on row ``key``."""
        row = self.model.row_view(self.model.index_of(key))
        if row is None or not 0 <= column < len(self._columns):
            return
        action = self._first_applicable(row, self._columns[column].double_click)
        if action is not None:
            self._trigger(action, row)

    def _first_applicable(
        self, row: RowView, action_ids: Sequence[str]
    ) -> Action | None:
        """Return the first of ``action_ids`` that applies to ``row``, else ``None``.

        The order of ``action_ids`` decides, not the registry order.
        """
        applicable = {action.id: action for action in self._row_actions(row)}
        for action_id in action_ids:
            if action_id in applicable:
                return applicable[action_id]
        return None

    def _on_double_click(self, index: QModelIndex | QPersistentModelIndex) -> None:
        """Run the column's first applicable ``double_click`` action on the row.

        Without one, show the column's refusal text (if any); never sends an
        action to the engine then.
        """
        row = self.model.row_view(index)
        if row is None:
            return
        spec = self._columns[index.column()]
        action = self._first_applicable(row, spec.double_click)
        if action is not None:
            self._trigger(action, row)
            return
        text = spec.refusal(row) if spec.refusal is not None else None
        if text:
            self._show_message(text)
