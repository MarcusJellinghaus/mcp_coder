"""The hub's main window: the row tree, the column chooser and the footer.

The window only renders snapshots and dispatches; every decision stays in
``hub.core``. Snapshots arrive on the UI thread through ``QtSnapshotBridge``.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from concurrent.futures import Future
from functools import partial

from PySide6.QtCore import QModelIndex, QPersistentModelIndex, QPoint, Qt
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QTreeView,
)

from ..core import actions
from ..core.actions.base import Action, applicable_actions
from ..core.model import Attention, FooterItem, HubSnapshot, IssueKey, RepoName, RowView
from ..core.options import HubOptions
from ..core.results import ActionResult
from . import extensions
from .adapter import QtSnapshotBridge
from .base import HubEngineLike
from .delegate import InlineButtonDelegate
from .tree_model import ATTENTION_COLOURS, HubTreeModel

__all__ = ["CloseHook", "HubMainWindow"]

CloseHook = Callable[[], bool]
"""Called on close; ``True`` keeps the window open (it is hidden instead)."""

_TITLE = "mcp-coder hub"
_NEXT_ACTION = "next_action"
"""Column id whose cells get the inline-button delegate."""
_STATUS_TIMEOUT_MS = 10_000
"""How long a failed action's message stays in the status bar."""


class HubMainWindow(QMainWindow):
    """One window over an engine: tree of ``HubSnapshot.groups`` plus footer.

    ``close_hooks`` run on every close request; any hook returning ``True``
    hides the window instead of closing it (the engine keeps running).
    """

    def __init__(
        self,
        engine: HubEngineLike,
        bridge: QtSnapshotBridge,
        options: HubOptions,
    ) -> None:
        super().__init__()
        self._engine = engine
        self._bridge = bridge
        self._options = options
        self.close_hooks: list[CloseHook] = []
        self._footer_labels: list[QLabel] = []
        self.setWindowTitle(_TITLE)
        self.resize(1200, 700)

        self._columns = tuple(sorted(engine.columns, key=lambda spec: spec.order))
        self.model = HubTreeModel(self._columns, actions.ACTIONS, self)
        self.tree = QTreeView(self)
        self._delegate = InlineButtonDelegate(self.tree)
        self._setup_tree()
        self.setCentralWidget(self.tree)

        bridge.snapshot_ready.connect(self._on_snapshot)

    @property
    def engine(self) -> HubEngineLike:
        """The engine this window renders and dispatches to."""
        return self._engine

    @property
    def bridge(self) -> QtSnapshotBridge:
        """The bridge delivering the engine's snapshots on the UI thread."""
        return self._bridge

    def _setup_tree(self) -> None:
        tree = self.tree
        tree.setUniformRowHeights(True)
        tree.setRootIsDecorated(True)
        tree.setAlternatingRowColors(False)
        tree.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        tree.setModel(self.model)
        for column, spec in enumerate(self._columns):
            if spec.id == _NEXT_ACTION:
                tree.setItemDelegateForColumn(column, self._delegate)
            tree.setColumnWidth(column, spec.width)
            tree.setColumnHidden(column, not spec.default_visible)

        header = tree.header()
        header.setSectionsMovable(False)
        header.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        header.customContextMenuRequested.connect(self._on_header_menu_requested)
        # No indicator before sorting is enabled: the default order is the snapshot's.
        header.setSortIndicator(-1, Qt.SortOrder.AscendingOrder)
        tree.setSortingEnabled(True)

        tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        # pylint: disable-next=no-member  # inherited Qt signal
        tree.customContextMenuRequested.connect(self._on_row_menu_requested)
        tree.doubleClicked.connect(self._on_double_click)  # pylint: disable=no-member
        self._delegate.inline_clicked.connect(self._on_inline)

    # ------------------------------------------------------------ action path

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
        """Show a failure in the status bar; hand every result to its UI handler."""
        if not result.ok:
            self.statusBar().showMessage(result.message, _STATUS_TIMEOUT_MS)
        handler = extensions.UI_ACTIONS.get(action_id)
        if handler is not None:
            handler(result, key, repo, self._engine, self.run_action)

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
            One entry per applying row action in registry order; ``None`` for a
            label-only group, an invalid index or no applying action.
        """
        row = self.model.row_view(index)
        if row is None:
            return None
        row_actions = self._row_actions(row)
        if not row_actions:
            return None
        menu = QMenu(self)
        for action in row_actions:
            entry = menu.addAction(action.label)
            entry.triggered.connect(partial(self._on_menu_entry, action, row))
        return menu

    def _on_menu_entry(
        self, action: Action, row: RowView, _checked: bool = False
    ) -> None:
        """Slot of a row menu entry; ``triggered`` passes ``checked``."""
        self._trigger(action, row)

    def _on_row_menu_requested(self, pos: QPoint) -> None:
        menu = self.row_menu(self.tree.indexAt(pos))
        if menu is not None:
            menu.exec(self.tree.viewport().mapToGlobal(pos))

    def _on_inline(self, action_id: str, key: IssueKey) -> None:
        """Run the inline button's action through ``_trigger`` (honours confirm)."""
        action = next((a for a in actions.ACTIONS if a.id == action_id), None)
        row = self.model.row_view(self.model.index_of(key))
        if action is None or row is None:
            return
        self._trigger(action, row)

    def _on_double_click(self, index: QModelIndex | QPersistentModelIndex) -> None:
        """Run the column's ``double_click`` action when it applies to the row."""
        row = self.model.row_view(index)
        if row is None:
            return
        action_id = self._columns[index.column()].double_click
        if action_id is None:
            return
        for action in self._row_actions(row):
            if action.id == action_id:
                self._trigger(action, row)
                return

    # ---------------------------------------------------------- column chooser

    def _header_menu(self) -> QMenu:
        """Return the column chooser: one checkable entry per column."""
        menu = QMenu(self)
        for column, spec in enumerate(self._columns):
            entry = menu.addAction(spec.header)
            entry.setCheckable(True)
            entry.setChecked(not self.tree.isColumnHidden(column))
            entry.toggled.connect(partial(self._set_column_visible, column))
        return menu

    def _on_header_menu_requested(self, pos: QPoint) -> None:
        header = self.tree.header()
        self._header_menu().exec(header.mapToGlobal(pos))

    def _set_column_visible(self, column: int, visible: bool) -> None:
        self.tree.setColumnHidden(column, not visible)

    # -------------------------------------------------------------- snapshots

    def _on_snapshot(self, snapshot: HubSnapshot) -> None:
        """Apply ``snapshot`` to the model and rebuild the footer."""
        self.model.apply_snapshot(snapshot)
        self._render_footer(snapshot.footer)

    def _render_footer(self, items: Sequence[FooterItem]) -> None:
        """Replace the status bar's permanent labels with one per footer item."""
        status_bar = self.statusBar()
        for label in self._footer_labels:
            status_bar.removeWidget(label)
            label.deleteLater()
        self._footer_labels = []
        for item in items:
            label = QLabel(item.text, status_bar)
            label.setToolTip(item.tooltip or "")
            if item.attention != Attention.NONE:
                colour = ATTENTION_COLOURS[item.attention].name()
                label.setStyleSheet(f"background-color: {colour};")
            status_bar.addPermanentWidget(label)
            self._footer_labels.append(label)

    # ------------------------------------------------------------- window API

    def select_issue(self, key: IssueKey) -> bool:
        """Select and scroll to row ``key``.

        Returns:
            ``True`` when the row is listed; ``False`` for an unknown key.
        """
        index = self.model.index_of(key)
        if not index.isValid():
            return False
        self.tree.setCurrentIndex(index)
        self.tree.scrollTo(index)
        return True

    def show_and_raise(self) -> None:
        """Show the window (restoring it when minimised) and bring it to front."""
        if self.isMinimized():
            self.showNormal()
        else:
            self.show()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event: QCloseEvent) -> None:
        """Hide instead of closing when a close hook asks to keep the window."""
        if any(hook() for hook in list(self.close_hooks)):
            event.ignore()
            self.hide()
            return
        event.accept()
