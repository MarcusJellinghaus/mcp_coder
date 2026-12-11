"""The hub window's chrome: toolbar, menu bar and Help → Legend and About."""

from __future__ import annotations

from collections.abc import Callable
from functools import partial

import PySide6
from PySide6.QtCore import Qt, qVersion
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QComboBox,
    QLabel,
    QMenu,
    QMessageBox,
    QPushButton,
    QToolBar,
)

from ..core import ui_registry, view_modes
from ..core.about import AboutInfo, build_about
from ..core.filters import Filters
from ..core.model import HubSnapshot, RepoName
from ..core.options import HubOptions
from .base import HubEngineLike, locked_by_no_launch
from .text_dialog import show_text_dialog
from .tree_model import ATTENTION_LEGEND
from .window_actions import WindowActions

__all__ = ["WindowChrome", "current_about", "launch_tooltip"]

_FILTERS_PREFIX = "filters."
_LAUNCH_PREFIX = "launch."


def current_about() -> AboutInfo:
    """Return the About text and startup lines with this process's Qt versions."""
    return build_about(PySide6.__version__, qVersion())


def launch_tooltip(
    toggle: ui_registry.ToolbarToggle, repos: tuple[RepoName, ...] | None
) -> str | None:
    """Return ``toggle``'s tooltip plus a line naming its repo set.

    The line reads ``<label>: a, b``, or ``<label>: no repo enabled`` for an
    empty set. ``repos`` is ``None`` while the toggle is off (no key in
    ``HubSnapshot.launch_repos``): the base tooltip alone.
    """
    if repos is None:
        return toggle.tooltip
    line = f"{toggle.label}: {', '.join(repos) if repos else 'no repo enabled'}"
    return f"{toggle.tooltip}\n\n{line}" if toggle.tooltip else line


def _toggle_checked(engine: HubEngineLike, toggle: ui_registry.ToolbarToggle) -> bool:
    """Return the saved state of ``toggle``; ``filters.*`` use the filter defaults."""
    if toggle.key.startswith(_FILTERS_PREFIX):
        filters = Filters.from_settings(engine.settings.snapshot())
        return bool(getattr(filters, toggle.key.removeprefix(_FILTERS_PREFIX)))
    return bool(engine.settings.get(toggle.key))


def _set_toggle_text(
    button: QPushButton, toggle: ui_registry.ToolbarToggle, checked: bool
) -> None:
    """Slot of ``toggled``: show the new state in ``button``'s text."""
    button.setText(ui_registry.toggle_text(toggle, checked, False))


class WindowChrome(WindowActions):
    """Toolbar, menu bar and Help → Legend and About of the hub window.

    ``HubMainWindow.__init__`` sets the attributes annotated here.
    """

    _options: HubOptions
    toolbar: QToolBar
    view_mode_combo: QComboBox
    toggle_actions: dict[str, QPushButton]
    _menus: dict[str, QMenu]

    def _build_toolbar(self) -> None:
        """Add the view mode combo and the toolbar toggles as checkable buttons.

        Toggles are grouped by ``group`` in order of first appearance; each
        group starts with a separator and, when named, a ``<group>:`` label.
        """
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

        groups: dict[str | None, list[ui_registry.ToolbarToggle]] = {}
        for toggle in sorted(ui_registry.TOOLBAR_TOGGLES, key=lambda t: t.order):
            groups.setdefault(toggle.group, []).append(toggle)
        for group, members in groups.items():
            toolbar.addSeparator()
            if group:
                toolbar.addWidget(QLabel(f"{group}:"))
            for toggle in members:
                button = self._toggle_button(toggle)
                toolbar.addWidget(button)
                self.toggle_actions[toggle.id] = button

    def _toggle_button(self, toggle: ui_registry.ToolbarToggle) -> QPushButton:
        """Return a checkable button for ``toggle``, wired to the engine.

        State, text and enabled are set before ``toggled`` is connected, so a
        toggle locked by ``--no-launch`` writes nothing to ``hub.json``. The
        ``kind`` property is set before the button is polished (by
        ``addWidget``) so the stylesheet's ``[kind="switch"]`` rule applies.
        """
        locked = self._options.no_launch and locked_by_no_launch(toggle.key)
        checked = False if locked else _toggle_checked(self._engine, toggle)
        button = QPushButton()
        button.setCheckable(True)
        button.setChecked(checked)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.setProperty("kind", toggle.kind)
        button.setText(ui_registry.toggle_text(toggle, checked, locked))
        if toggle.tooltip:
            button.setToolTip(toggle.tooltip)
        button.setEnabled(not locked)
        # pylint: disable-next=no-member  # inherited Qt signal
        button.toggled.connect(partial(_set_toggle_text, button, toggle))
        # pylint: disable-next=no-member  # inherited Qt signal
        button.toggled.connect(partial(ui_registry.apply_toggle, self._engine, toggle))
        return button

    def update_launch_tooltips(self, snapshot: HubSnapshot) -> None:
        """Set each ``launch.*`` toggle's tooltip from ``snapshot.launch_repos``.

        Only a changed text is set, so an open tooltip does not flicker on
        every publish.
        """
        for toggle in ui_registry.TOOLBAR_TOGGLES:
            if not toggle.key.startswith(_LAUNCH_PREFIX):
                continue
            act = self.toggle_actions.get(toggle.id)
            if act is None:
                continue
            repos = snapshot.launch_repos.get(toggle.key.removeprefix(_LAUNCH_PREFIX))
            text = launch_tooltip(toggle, repos) or ""
            if act.toolTip() != text:
                act.setToolTip(text)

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
            if entry.shortcut:
                act.setShortcut(QKeySequence(entry.shortcut))
            act.triggered.connect(partial(self._on_menu_action, entry.action_id))

    def _on_menu_action(self, action_id: str, _checked: bool = False) -> None:
        """Slot of a menu-bar entry; ``triggered`` passes ``checked``."""
        self.run_action(action_id)

    def _build_help_menu(self) -> None:
        """Add Help → Legend and About…; UI-only, so not ``ui_registry.MenuEntry``."""
        help_menu = self.menu("Help")
        legend = help_menu.addAction("Legend")
        legend.triggered.connect(partial(self._on_view_entry, self.show_legend))
        about = help_menu.addAction("About…")
        about.triggered.connect(partial(self._on_view_entry, self.show_about))

    def show_legend(self) -> None:
        """Show the attention, grey text and link legend in a message box."""
        QMessageBox.information(self, "Legend", ATTENTION_LEGEND)

    def show_about(self) -> None:
        """Show the version and environment text, built on each call, with Copy."""
        show_text_dialog("About mcp-coder hub", current_about().text, self, copy=True)

    @staticmethod
    def _on_view_entry(slot: Callable[[], None], _checked: bool = False) -> None:
        """Slot of a View or Help entry; ``triggered`` passes ``checked``."""
        slot()
