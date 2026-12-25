"""The hub window's chrome: toolbar, menu bar, refresh, File and Help menus.

File holds Exit (Ctrl+Q); Help holds Legend, Copy diagnostics… and About….
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from functools import partial

import PySide6
from PySide6.QtCore import QSignalBlocker, Qt, qVersion
from PySide6.QtGui import QAction, QActionGroup, QKeySequence
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QLabel,
    QMenu,
    QPushButton,
    QSizePolicy,
    QToolBar,
    QWidget,
)

from ..core import ui_registry, view_modes
from ..core.about import AboutInfo, build_about
from ..core.diagnostics import LOG_TAIL_LINES, NO_SNAPSHOT_TEXT, build_diagnostics
from ..core.filters import Filters
from ..core.log_buffer import LOG_BUFFER_ID, RingBufferHandler
from ..core.model import HubSnapshot, RepoName
from ..core.options import HubOptions
from ..core.sources.pr_health import UNLINKED_KEY, UnlinkedMode, unlinked_mode
from .base import HubEngineLike, locked_by_no_launch
from .chrome import REFRESH_BUTTON_NAME
from .legend import show_legend_dialog
from .text_dialog import show_text_dialog
from .window_actions import WindowActions

__all__ = [
    "BUSY_TEXT",
    "EXIT_SHORTCUT",
    "NEW_SESSION_NO_LAUNCH_TIP",
    "NEW_SESSION_TEXT",
    "PINNED_GROUP_TOGGLE",
    "REFRESH_GLYPH",
    "REFRESH_TOOLTIP",
    "UNLINKED_LABELS",
    "WindowChrome",
    "current_about",
    "launch_tooltip",
]

_FILTERS_PREFIX = "filters."
_LAUNCH_PREFIX = "launch."

REFRESH_GLYPH = "⟳"
"""Toolbar text of the refresh action; text, so it follows the palette."""
REFRESH_TOOLTIP = "Refresh all (F5)"
"""Tooltip of the refresh action before the first manual refresh ends."""
BUSY_TEXT = "refreshing…"
"""Footer busy text while a manual refresh runs."""
EXIT_SHORTCUT = "Ctrl+Q"
"""Shortcut of File → Exit."""

NEW_SESSION_TEXT = "New session"
"""Text of the toolbar button.

The ▾ is the menu indicator Qt draws for a button with a menu.
"""
NEW_SESSION_NO_LAUNCH_TIP = "New session: disabled (--no-launch)"
"""Tooltip of the New session button under ``--no-launch``."""
_NEW_SESSION_TIP = "Open a session without an issue in a shown repo"
_OPEN_REPO_SESSION = "open_repo_session"
"""Action a New session entry runs, with the entry's repo."""

_UNLINKED_MENU_TITLE = "Pull requests without issue"
UNLINKED_LABELS: tuple[tuple[UnlinkedMode, str], ...] = (
    ("mine", "Mine"),
    ("all", "All"),
    ("none", "None"),
)
"""Items of View → Pull requests without issue and the toolbar combo, in order."""
_PRS_LABEL = "PRs:"

PINNED_GROUP_TOGGLE = ui_registry.ToolbarToggle(
    "show_favourites", "Pinned & starred group", 0, "filters.show_favourites"
)
"""View-menu switch of the Pinned & starred group; not in ``TOOLBAR_TOGGLES``."""
_PINNED_GROUP_TEXT = "Pinned && starred group"
"""Menu text of ``PINNED_GROUP_TOGGLE``; ``&&``, as a single ``&`` is a mnemonic."""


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
    """Toolbar, menu bar, File → Exit and Help → Legend, Copy diagnostics…, About….

    ``HubMainWindow.__init__`` sets the attributes annotated here.
    """

    _options: HubOptions
    toolbar: QToolBar
    view_mode_combo: QComboBox
    prs_combo: QComboBox
    _unlinked_actions: dict[str, QAction]
    toggle_actions: dict[str, QPushButton]
    new_session_button: QPushButton
    new_session_menu: QMenu
    _menus: dict[str, QMenu]
    refresh_action: QAction
    full_refresh_action: QAction
    pinned_group_action: QAction
    exit_action: QAction

    def _build_refresh_actions(self) -> None:
        """Create Refresh (F5) and Full refresh (Shift+F5).

        One ``QAction`` each, shared by the View menu and the toolbar, so a
        shortcut is never ambiguous. The icon text is the toolbar's glyph.
        """
        self.refresh_action = QAction("Refresh", self)
        self.refresh_action.setIconText(REFRESH_GLYPH)
        self.refresh_action.setToolTip(REFRESH_TOOLTIP)
        self.refresh_action.setShortcut(QKeySequence("F5"))
        # pylint: disable-next=no-member  # inherited Qt signal
        self.refresh_action.triggered.connect(self._on_refresh)
        self.full_refresh_action = QAction("Full refresh", self)
        self.full_refresh_action.setShortcut(QKeySequence("Shift+F5"))
        # pylint: disable-next=no-member  # inherited Qt signal
        self.full_refresh_action.triggered.connect(self._on_full_refresh)

    def _on_refresh(self, _checked: bool = False) -> None:
        """Slot of Refresh; Shift held (Shift+click) makes it a full refresh."""
        shift = QApplication.keyboardModifiers() & Qt.KeyboardModifier.ShiftModifier
        self._run_refresh(bool(shift))

    def _on_full_refresh(self, _checked: bool = False) -> None:
        """Slot of Full refresh."""
        self._run_refresh(True)

    def _run_refresh(self, full: bool) -> None:
        """Refresh every enabled source; both actions stay disabled until done.

        Disabled actions ignore shortcuts, clicks and menu entries, which is
        the only re-entrancy guard needed. The done callback may run on a
        worker or synchronously here; ``bridge.invoke`` queues it either way.
        """
        self.refresh_action.setEnabled(False)
        self.full_refresh_action.setEnabled(False)
        self.footer.set_busy(BUSY_TEXT)
        future = self._engine.refresh(None, full)
        future.add_done_callback(
            lambda _f: self._bridge.invoke.emit(self._refresh_done)
        )

    def _refresh_done(self) -> None:
        """Re-enable both actions, clear the busy slot, stamp the tooltip."""
        self.refresh_action.setEnabled(True)
        self.full_refresh_action.setEnabled(True)
        self.footer.set_busy("")
        self.refresh_action.setToolTip(
            f"{REFRESH_TOOLTIP} · last refresh {datetime.now():%H:%M:%S}"
        )

    def _build_toolbar(self) -> None:
        """Add the view mode and PR mode combos, the toggles, New session, refresh.

        Toggles are grouped by ``group`` in order of first appearance; each
        group starts with a separator and, when named, a ``<group>:`` label.
        New session follows the toggles. An expanding spacer pushes the
        refresh button to the right end.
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
        self._build_prs_combo()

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

        self._build_new_session_button()

        spacer = QWidget(toolbar)
        spacer.setSizePolicy(
            QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        )
        toolbar.addWidget(spacer)
        toolbar.addAction(self.refresh_action)
        refresh_button = toolbar.widgetForAction(self.refresh_action)
        refresh_button.setObjectName(REFRESH_BUTTON_NAME)

    def _build_new_session_button(self) -> None:
        """Add a separator and the New session button with its repo menu.

        The button is disabled until a snapshot with shown repos arrives
        (``update_new_session``). The menu is refilled on every show from the
        last snapshot, so opening it reads no file.
        """
        self.toolbar.addSeparator()
        button = QPushButton(NEW_SESSION_TEXT)
        button.setMenu(self.new_session_menu)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.setEnabled(False)
        button.setToolTip(self._new_session_tip())
        # pylint: disable-next=no-member  # inherited Qt signal
        self.new_session_menu.aboutToShow.connect(self._fill_new_session_menu)
        # The menu's signal, not ``partial`` on each entry's ``triggered``:
        # PySide6 does not pass ``checked`` to a ``partial`` slot.
        # pylint: disable-next=no-member  # inherited Qt signal
        self.new_session_menu.triggered.connect(self._on_new_session_entry)
        self.toolbar.addWidget(button)
        self.new_session_button = button

    def _new_session_tip(self) -> str:
        """Return the New session tooltip for the window's options."""
        if self._options.no_launch:
            return NEW_SESSION_NO_LAUNCH_TIP
        return _NEW_SESSION_TIP

    def _fill_new_session_menu(self) -> None:
        """Replace the menu's entries with one per shown repo of the last snapshot."""
        menu = self.new_session_menu
        menu.clear()
        snapshot = self.model.snapshot
        for repo in snapshot.repos if snapshot is not None else ():
            act = menu.addAction(repo)
            act.setData(repo)

    def _on_new_session_entry(self, act: QAction) -> None:
        """Slot of the menu's ``triggered``: open a session in the entry's repo.

        The action itself reports a repo without a folder; nothing is checked here.
        """
        repo = act.data()
        if isinstance(repo, str):
            self.run_action(_OPEN_REPO_SESSION, None, RepoName(repo))

    def update_new_session(self, snapshot: HubSnapshot) -> None:
        """Enable New session when launching is allowed and a repo is shown.

        Only a change is applied, so an open tooltip does not flicker on
        every publish.
        """
        enabled = not self._options.no_launch and bool(snapshot.repos)
        button = self.new_session_button
        if button.isEnabled() != enabled:
            button.setEnabled(enabled)
        tip = self._new_session_tip()
        if button.toolTip() != tip:
            button.setToolTip(tip)

    def _build_prs_combo(self) -> None:
        """Add ``PRs:`` and the Mine / All / None combo for ``prs.unlinked``.

        Like the toggle groups, the label follows a separator. The saved mode
        is selected before ``currentIndexChanged`` is connected, so building
        the combo writes nothing to ``hub.json``.
        """
        self.toolbar.addSeparator()
        self.toolbar.addWidget(QLabel(_PRS_LABEL))
        combo = self.prs_combo
        for mode, label in UNLINKED_LABELS:
            combo.addItem(label, mode)
        current = unlinked_mode(self._engine.settings.snapshot())
        combo.setCurrentIndex(max(combo.findData(current), 0))
        # pylint: disable-next=no-member  # inherited Qt signal
        combo.currentIndexChanged.connect(self._on_prs_combo_changed)
        self.toolbar.addWidget(combo)

    def _on_prs_combo_changed(self, index: int) -> None:
        """Slot of the PR mode combo; the item's data is its mode."""
        mode = self.prs_combo.itemData(index)
        for known, _label in UNLINKED_LABELS:
            if mode == known:
                self._on_unlinked_mode(known, True)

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

    def _build_file_menu(self) -> None:
        """Add File → Exit (Ctrl+Q); created first, so File is the first menu.

        Exit quits through ``QApplication.quit``, the path of tray Quit, so the
        state is saved via ``aboutToQuit`` also with close-to-tray on.
        """
        self.exit_action = self.menu("File").addAction("Exit")
        self.exit_action.setShortcut(QKeySequence(EXIT_SHORTCUT))
        self.exit_action.triggered.connect(QApplication.quit)

    def _build_menus(self) -> None:
        """Add the menu entries, grouped by menu in order of first appearance.

        The refresh actions come first, so View follows File.
        """
        view = self.menu("View")
        view.addAction(self.refresh_action)
        view.addAction(self.full_refresh_action)
        view.addSeparator()
        for entry in sorted(ui_registry.MENU_ENTRIES, key=lambda e: e.order):
            act = self.menu(entry.menu).addAction(entry.label)
            if entry.shortcut:
                act.setShortcut(QKeySequence(entry.shortcut))
            act.triggered.connect(partial(self._on_menu_action, entry.action_id))

    def _on_menu_action(self, action_id: str, _checked: bool = False) -> None:
        """Slot of a menu-bar entry; ``triggered`` passes ``checked``."""
        self.run_action(action_id)

    def _build_prs_menu(self) -> None:
        """Add View → Pull requests without issue: Mine / All / None.

        UI-only, so not a ``ui_registry.MenuEntry``: a ``MenuEntry`` has no
        radio form. The items are exclusive and checkable; the saved
        ``prs.unlinked`` mode starts checked.
        """
        submenu = self.menu("View").addMenu(_UNLINKED_MENU_TITLE)
        current = unlinked_mode(self._engine.settings.snapshot())
        group = QActionGroup(self)
        group.setExclusive(True)
        for mode, label in UNLINKED_LABELS:
            act = submenu.addAction(label)
            act.setCheckable(True)
            act.setChecked(mode == current)
            act.setData(mode)
            group.addAction(act)
            self._unlinked_actions[mode] = act
        # The group's signal, not ``partial`` on each action's ``triggered``:
        # PySide6 does not pass ``checked`` to a ``partial`` slot.
        # pylint: disable-next=no-member  # inherited Qt signal
        group.triggered.connect(self._on_unlinked_action)

    def _build_pinned_group_action(self) -> None:
        """Add the checkable View → Pinned & starred group.

        UI-only, so not a ``ui_registry.MenuEntry``: a ``MenuEntry`` cannot be
        checkable. The saved state is set before ``toggled`` is connected, so
        building the window writes nothing to ``hub.json``.
        """
        act = self.menu("View").addAction(_PINNED_GROUP_TEXT)
        act.setCheckable(True)
        act.setChecked(_toggle_checked(self._engine, PINNED_GROUP_TOGGLE))
        # A bound method, not ``partial``: PySide6 does not pass ``checked``
        # to a ``partial`` slot on actions.
        # pylint: disable-next=no-member  # inherited Qt signal
        act.toggled.connect(self._on_pinned_group_toggled)
        self.pinned_group_action = act

    def _on_pinned_group_toggled(self, checked: bool) -> None:
        """Slot of ``toggled``: save the switch through the engine's filters."""
        ui_registry.apply_toggle(self._engine, PINNED_GROUP_TOGGLE, checked)

    def _on_unlinked_action(self, act: QAction) -> None:
        """Slot of the submenu's action group; the action's data is its mode."""
        mode = act.data()
        for known, _label in UNLINKED_LABELS:
            if mode == known:
                self._on_unlinked_mode(known, act.isChecked())

    def _on_unlinked_mode(self, mode: UnlinkedMode, checked: bool) -> None:
        """Save ``prs.unlinked`` when an item is checked; show it in both places.

        ``notify`` stays on, so the engine re-publishes and refreshes
        ``pr_health``. Called once per user choice, from the combo or the
        submenu.
        """
        if checked:
            self._engine.settings.update(UNLINKED_KEY, lambda _old: mode)
            self._show_unlinked_mode(mode)

    def _show_unlinked_mode(self, mode: UnlinkedMode) -> None:
        """Select ``mode`` in the toolbar combo and the View submenu.

        The combo's signals are blocked, so its slot does not save again;
        ``setChecked`` does not emit ``triggered``, so the submenu's slot
        does not run either.
        """
        with QSignalBlocker(self.prs_combo):
            self.prs_combo.setCurrentIndex(self.prs_combo.findData(mode))
        act = self._unlinked_actions.get(mode)
        if act is not None:
            act.setChecked(True)

    def _build_help_menu(self) -> None:
        """Add Help → Legend, Copy diagnostics… and About….

        UI-only, so not ``ui_registry.MenuEntry``.
        """
        help_menu = self.menu("Help")
        legend = help_menu.addAction("Legend")
        legend.triggered.connect(partial(self._on_view_entry, self.show_legend))
        diagnostics = help_menu.addAction("Copy diagnostics…")
        diagnostics.triggered.connect(
            partial(self._on_view_entry, self.show_diagnostics)
        )
        about = help_menu.addAction("About…")
        about.triggered.connect(partial(self._on_view_entry, self.show_about))

    def show_legend(self) -> None:
        """Show the colour legend (attention, grey text, Jenkins) in a dialog."""
        show_legend_dialog(self)

    def show_about(self) -> None:
        """Show the version and environment text, built on each call, with Copy."""
        show_text_dialog("About mcp-coder hub", current_about().text, self, copy=True)

    def show_diagnostics(self) -> None:
        """Show the redacted diagnostics of the last applied snapshot, with Copy.

        The dialog lets the user review the text before copying it. Without a
        ``RingBufferHandler`` the log tail reads as unavailable.
        """
        snapshot = self.model.snapshot
        if snapshot is None:
            text = NO_SNAPSHOT_TEXT
        else:
            handler = self._engine.log_handlers.get(LOG_BUFFER_ID)
            tail = (
                handler.snapshot_since(0)[-LOG_TAIL_LINES:]
                if isinstance(handler, RingBufferHandler)
                else None
            )
            text = build_diagnostics(
                snapshot,
                current_about().text,
                tail,
                self._engine.settings.snapshot(),
                self._columns,
            )
        show_text_dialog("Diagnostics", text, self, copy=True)

    @staticmethod
    def _on_view_entry(slot: Callable[[], None], _checked: bool = False) -> None:
        """Slot of a View or Help entry; ``triggered`` passes ``checked``."""
        slot()
