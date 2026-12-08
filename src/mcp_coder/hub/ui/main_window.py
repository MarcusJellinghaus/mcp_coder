"""The hub's main window: the row tree, the column chooser and the footer.

The window only renders snapshots and dispatches; every decision stays in
``hub.core``. Snapshots arrive on the UI thread through ``QtSnapshotBridge``.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import Future
from functools import partial
from typing import Any, cast

from PySide6.QtCore import QModelIndex, QPersistentModelIndex, QPoint, Qt, QTimer
from PySide6.QtGui import QAction, QCloseEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QDockWidget,
    QMainWindow,
    QMenu,
    QMessageBox,
    QToolBar,
    QTreeView,
)

from ..core import actions, ui_registry, view_modes
from ..core.actions.base import Action, applicable_actions
from ..core.filters import Filters
from ..core.model import FooterItem, HubSnapshot, IssueKey, RepoName, RowView
from ..core.options import HubOptions
from ..core.results import ActionResult
from . import extensions, layout, persistence
from .adapter import QtSnapshotBridge
from .base import HubEngineLike, locked_by_no_launch
from .chrome import apply_chrome
from .delegate import CellDelegate
from .footer import FooterBar
from .layout import TitleFitter
from .tree_model import HubTreeModel

__all__ = ["CloseHook", "HubMainWindow"]

CloseHook = Callable[[], bool]
"""Called on close; ``True`` keeps the window open (it is hidden instead)."""

_TITLE = "mcp-coder hub"
_TITLE_COLUMN = "title"
"""Column id that carries the tree decoration (expand arrow, indentation)."""
_INDENT = 11
"""Tree indentation per level, in pixels."""
_MESSAGE_TIMEOUT_MS = 10_000
"""How long a failed action's message or a refusal stays in the footer."""
_FILTERS_PREFIX = "filters."


def _toggle_checked(engine: HubEngineLike, toggle: ui_registry.ToolbarToggle) -> bool:
    """Return the saved state of ``toggle``; ``filters.*`` use the filter defaults."""
    if toggle.key.startswith(_FILTERS_PREFIX):
        filters = Filters.from_settings(engine.settings.snapshot())
        return bool(getattr(filters, toggle.key.removeprefix(_FILTERS_PREFIX)))
    return bool(engine.settings.get(toggle.key))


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
        self._menus: dict[str, QMenu] = {}
        self.toggle_actions: dict[str, QAction] = {}
        self.docks: dict[str, QDockWidget] = {}
        self.setWindowTitle(_TITLE)

        self._columns = tuple(sorted(engine.columns, key=lambda spec: spec.order))
        self._title_column = next(
            i for i, spec in enumerate(self._columns) if spec.id == _TITLE_COLUMN
        )
        # Set around every programmatic column resize: the header's
        # sectionResized handler then neither saves nor refits Title.
        self._programmatic_resize = False
        self.model = HubTreeModel(self._columns, actions.ACTIONS, self)
        self.tree = QTreeView(self)
        self._delegate = CellDelegate(self.tree)
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(persistence.SAVE_DELAY_MS)
        self._save_timer.timeout.connect(self.save_table)  # pylint: disable=no-member
        self._setup_tree()
        self.setCentralWidget(self.tree)
        self.footer = FooterBar(self)
        self.statusBar().addPermanentWidget(self.footer, 1)

        self.toolbar = QToolBar("Toolbar", self)
        self.toolbar.setObjectName("toolbar")
        self.view_mode_combo = QComboBox(self.toolbar)
        self._build_toolbar()
        self._build_menus()
        apply_chrome(self, self.toolbar)
        self._build_docks()
        self.apply_default_layout()
        self._install_extensions()
        # After the extensions, so it is the View menu's last entry.
        view = self.menu("View")
        view.addSeparator()
        view.addAction("Reset layout").triggered.connect(self._on_reset_layout)

        bridge.snapshot_ready.connect(self._on_snapshot)
        # Last: the saved state applies on top of what an extension set up.
        self._restore_state()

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
        # Tree-wide: the uniform row height comes from every column's size hint.
        tree.setItemDelegate(self._delegate)
        # Expand arrows and indentation sit in Title, so Repo and Issue stay aligned.
        tree.setTreePosition(self._title_column)
        tree.setIndentation(_INDENT)

        header = tree.header()
        # Title takes the leftover width (TitleFitter), not the last section.
        header.setStretchLastSection(False)
        # Parented to the tree, which keeps it alive.
        TitleFitter(tree, self._title_column, lambda: layout.TITLE_MIN_WIDTH)
        header.setSectionsMovable(False)
        header.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        header.customContextMenuRequested.connect(self._on_header_menu_requested)
        # No indicator before sorting is enabled: the default order is the snapshot's.
        header.setSortIndicator(-1, Qt.SortOrder.AscendingOrder)
        tree.setSortingEnabled(True)
        header.sectionResized.connect(self._on_section_resized)
        header.sortIndicatorChanged.connect(self._schedule_save)

        tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        # pylint: disable-next=no-member  # inherited Qt signal
        tree.customContextMenuRequested.connect(self._on_row_menu_requested)
        tree.doubleClicked.connect(self._on_double_click)  # pylint: disable=no-member
        self._delegate.inline_clicked.connect(self._on_inline)
        # Link cells: hand cursor on hover (needs tracking), open on click.
        tree.setMouseTracking(True)
        tree.viewport().installEventFilter(self._delegate)
        self._delegate.link_clicked.connect(self._on_link)

    # ----------------------------------------------------------------- chrome

    def _build_toolbar(self) -> None:
        """Add the view mode combo and one checkable action per toolbar toggle."""
        toolbar = self.toolbar
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, toolbar)

        modes = sorted(view_modes.VIEW_MODES, key=lambda mode: mode.order)
        current = view_modes.resolve_view_mode(
            modes, self._engine.settings.get("view_mode")
        ).id
        combo = self.view_mode_combo
        for mode in modes:
            combo.addItem(mode.label, mode.id)
        combo.setCurrentIndex(max(combo.findData(current), 0))
        # pylint: disable-next=no-member  # inherited Qt signal
        combo.currentIndexChanged.connect(self._on_view_mode_changed)
        toolbar.addWidget(combo)

        for toggle in sorted(ui_registry.TOOLBAR_TOGGLES, key=lambda t: t.order):
            act = QAction(toggle.label, self)
            act.setCheckable(True)
            act.setChecked(_toggle_checked(self._engine, toggle))
            if toggle.tooltip:
                act.setToolTip(toggle.tooltip)
            act.setEnabled(
                not (self._options.no_launch and locked_by_no_launch(toggle.key))
            )
            # pylint: disable-next=no-member  # inherited Qt signal
            act.toggled.connect(partial(ui_registry.apply_toggle, self._engine, toggle))
            toolbar.addAction(act)
            self.toggle_actions[toggle.id] = act

    def _on_view_mode_changed(self, index: int) -> None:
        mode_id = self.view_mode_combo.itemData(index)
        if isinstance(mode_id, str):
            self._engine.set_view_mode(mode_id)

    def menu(self, title: str) -> QMenu:
        """Return the menu-bar menu ``title``, creating it on first use."""
        found = self._menus.get(title)
        if found is None:
            found = self.menuBar().addMenu(title)
            self._menus[title] = found
        return found

    def _build_menus(self) -> None:
        """Add the menu entries, grouped by menu in order of first appearance."""
        for entry in sorted(ui_registry.MENU_ENTRIES, key=lambda e: e.order):
            act = self.menu(entry.menu).addAction(entry.label)
            act.triggered.connect(partial(self._on_menu_action, entry.action_id))

    def _on_menu_action(self, action_id: str, _checked: bool = False) -> None:
        """Slot of a menu-bar entry; ``triggered`` passes ``checked``."""
        self.run_action(action_id)

    def _build_docks(self) -> None:
        """Add one right-side dock per ``DockSpec``, toggled from the View menu."""
        for spec in sorted(extensions.DOCKS, key=lambda s: s.order):
            dock = QDockWidget(spec.title, self)
            dock.setObjectName(f"dock_{spec.id}")
            dock.setWidget(spec.factory(self, self._bridge))
            self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, dock)
            dock.setVisible(spec.default_visible)
            self.menu("View").addAction(dock.toggleViewAction())
            self.docks[spec.id] = dock

    def _install_extensions(self) -> None:
        """Run every UI extension's ``install`` on the built window."""
        app = cast(QApplication, QApplication.instance())
        for ext in extensions.UI_EXTENSIONS:
            ext.install(self, self._bridge, app, self._engine)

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
            # One menu per right-click: without this they pile up on the window.
            menu.deleteLater()

    def _on_inline(self, action_id: str, key: IssueKey) -> None:
        """Run the inline button's action through ``_trigger`` (honours confirm)."""
        action = next((a for a in actions.ACTIONS if a.id == action_id), None)
        row = self.model.row_view(self.model.index_of(key))
        if action is None or row is None:
            return
        self._trigger(action, row)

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
        menu = self._header_menu()
        menu.exec(header.mapToGlobal(pos))
        menu.deleteLater()

    def _set_column_visible(self, column: int, visible: bool) -> None:
        self.tree.setColumnHidden(column, not visible)
        self._schedule_save()
        self._fit_title()

    # ----------------------------------------------------------------- layout

    def _fit_title(self) -> None:
        """Give Title the leftover viewport width, guarded against the save."""
        self._programmatic_resize = True
        try:
            layout.fit_title(self.tree, self._title_column, layout.TITLE_MIN_WIDTH)
        finally:
            self._programmatic_resize = False

    def _on_section_resized(self, logical: int, _old: int, _new: int) -> None:
        """A user resize of a non-Title column: schedule the save, refit Title."""
        if self._programmatic_resize or logical == self._title_column:
            return
        self._schedule_save()
        self._fit_title()

    def apply_default_layout(self) -> None:
        """Apply spec columns, no sort, default docks and toolbar, screen-fit size.

        Never shows the window: it also runs during construction, and a
        ``--minimized`` start keeps the window hidden.
        """
        tree = self.tree
        self._programmatic_resize = True
        try:
            for column, spec in enumerate(self._columns):
                tree.setColumnHidden(column, not spec.default_visible)
                tree.setColumnWidth(column, spec.width)
        finally:
            self._programmatic_resize = False
        tree.header().setSortIndicator(-1, Qt.SortOrder.AscendingOrder)
        self.model.sort(-1)
        for dock_spec in extensions.DOCKS:
            dock = self.docks.get(dock_spec.id)
            if dock is None:
                continue
            dock.setFloating(False)
            self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, dock)
            dock.setVisible(dock_spec.default_visible)
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, self.toolbar)
        self.toolbar.setVisible(True)
        self.setGeometry(layout.default_geometry(self))
        self._fit_title()
        # Clearing the sort indicator scheduled a save; defaults are not saved.
        self._save_timer.stop()

    def reset_layout(self) -> None:
        """Forget the saved table and window state, then apply the defaults."""
        settings = self._engine.settings
        settings.update(persistence.TABLE_KEY, lambda _old: None, notify=False)
        settings.update(persistence.WINDOW_KEY, lambda _old: None, notify=False)
        self.apply_default_layout()

    def _on_reset_layout(self, _checked: bool = False) -> None:
        """Slot of View → Reset layout; ``triggered`` passes ``checked``."""
        self.reset_layout()

    # ------------------------------------------------------------ persistence

    def _schedule_save(self, *_args: Any) -> None:
        """(Re)start the debounced table save; header signals pass their values."""
        self._save_timer.start()

    def save_table(self) -> None:
        """Write the table state to ``hub.json`` (no re-publish)."""
        self._save_timer.stop()
        state = persistence.table_state(self.tree, self._columns)
        self._engine.settings.update(
            persistence.TABLE_KEY, lambda _old: state, notify=False
        )

    def save_state(self) -> None:
        """Write the table and window state to ``hub.json`` (no re-publish)."""
        self.save_table()
        state = persistence.window_state(self)
        self._engine.settings.update(
            persistence.WINDOW_KEY, lambda _old: state, notify=False
        )

    def _restore_state(self) -> None:
        """Apply the saved window and table state; nothing saved keeps defaults."""
        window = self._engine.settings.get(persistence.WINDOW_KEY)
        if isinstance(window, Mapping):
            persistence.restore_window(self, window)
        table = self._engine.settings.get(persistence.TABLE_KEY)
        if isinstance(table, Mapping):
            self._programmatic_resize = True
            try:
                persistence.restore_table(self.tree, self._columns, table)
            finally:
                self._programmatic_resize = False
        self._fit_title()
        # The restore itself resizes sections; that is not a user change.
        self._save_timer.stop()

    # -------------------------------------------------------------- snapshots

    def _on_snapshot(self, snapshot: HubSnapshot) -> None:
        """Apply ``snapshot`` to the model and rebuild the footer."""
        self.model.apply_snapshot(snapshot)
        self._render_footer(snapshot.footer)

    def _render_footer(self, items: Sequence[FooterItem]) -> None:
        """Update the footer's labels in place from ``items``."""
        self.footer.update_items(items)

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
        """Hide instead of closing when a close hook asks to keep the window.

        An accepted close saves the table and window state.
        """
        if any(hook() for hook in list(self.close_hooks)):
            event.ignore()
            self.hide()
            return
        self.save_state()
        event.accept()
