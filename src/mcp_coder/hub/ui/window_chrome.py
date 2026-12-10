"""The hub window's chrome: toolbar, menu bar and Help → Legend."""

from __future__ import annotations

from collections.abc import Callable
from functools import partial

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QComboBox, QMenu, QMessageBox, QToolBar

from ..core import ui_registry, view_modes
from ..core.filters import Filters
from ..core.model import HubSnapshot
from ..core.options import HubOptions
from .base import HubEngineLike, locked_by_no_launch
from .tree_model import ATTENTION_LEGEND
from .window_actions import WindowActions

__all__ = ["WindowChrome"]

_FILTERS_PREFIX = "filters."


def _toggle_checked(engine: HubEngineLike, toggle: ui_registry.ToolbarToggle) -> bool:
    """Return the saved state of ``toggle``; ``filters.*`` use the filter defaults."""
    if toggle.key.startswith(_FILTERS_PREFIX):
        filters = Filters.from_settings(engine.settings.snapshot())
        return bool(getattr(filters, toggle.key.removeprefix(_FILTERS_PREFIX)))
    return bool(engine.settings.get(toggle.key))


class WindowChrome(WindowActions):
    """Toolbar, menu bar and Help → Legend of the hub window.

    ``HubMainWindow.__init__`` sets the attributes annotated here.
    """

    _options: HubOptions
    toolbar: QToolBar
    view_mode_combo: QComboBox
    toggle_actions: dict[str, QAction]
    _menus: dict[str, QMenu]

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

    def _update_launch_tooltips(self, snapshot: HubSnapshot) -> None:
        """Update Launch bot / interactive toolbar action tooltips with enabled repos."""
        for toggle in ui_registry.TOOLBAR_TOGGLES:
            if not toggle.key.startswith("launch."):
                continue
            name = toggle.key.removeprefix("launch.")
            act = self.toggle_actions.get(toggle.id)
            if act is None:
                continue
            repos = snapshot.launch_repos.get(name)
            if repos:
                act.setToolTip(f"{toggle.label}: {', '.join(repos)}")
            elif name in snapshot.launch_repos:
                act.setToolTip(f"{toggle.label}: no repo enabled (Settings → Repos…)")
            elif toggle.tooltip:
                act.setToolTip(toggle.tooltip)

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

    def _build_help_menu(self) -> None:
        """Add Help → Legend; UI-only, so not a ``ui_registry.MenuEntry``."""
        legend = self.menu("Help").addAction("Legend")
        legend.triggered.connect(partial(self._on_view_entry, self.show_legend))

    def show_legend(self) -> None:
        """Show the attention, grey text and link legend in a message box."""
        QMessageBox.information(self, "Legend", ATTENTION_LEGEND)

    @staticmethod
    def _on_view_entry(slot: Callable[[], None], _checked: bool = False) -> None:
        """Slot of a View or Help entry; ``triggered`` passes ``checked``."""
        slot()
