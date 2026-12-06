"""The hub's main window: the row tree, the column chooser and the footer.

The window only renders snapshots and dispatches; every decision stays in
``hub.core``. Snapshots arrive on the UI thread through ``QtSnapshotBridge``.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from functools import partial

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import QAbstractItemView, QLabel, QMainWindow, QMenu, QTreeView

from ..core import actions
from ..core.model import Attention, FooterItem, HubSnapshot, IssueKey
from ..core.options import HubOptions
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
