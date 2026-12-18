"""The repo settings dialog: a table with one row per configured repo.

Columns come from ``settings_ui.REPO_SETTINGS``, sorted by ``order``; each
setting ``kind`` is drawn by its ``WIDGET_KINDS`` factory (a kind without a
factory gets no column). Both are read as module attributes when the dialog
is built, so extensions and tests add kinds without changing this module.
The chores cell opens a small non-modal list dialog of the repo's chore
issues (``show_chores_dialog``). Never imports ``extensions``: ``extensions``
imports this module.
"""

from __future__ import annotations

import html
import webbrowser
from collections.abc import Callable, Sequence
from functools import partial
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QAbstractScrollArea,
    QApplication,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..core import settings_ui
from ..core.actions.menu import ReposPayload
from ..core.model import IssueKey, RepoName
from ..core.results import ActionResult
from ..core.settings import Settings
from ..core.settings_ui import ChoreIssue, RepoSetting, header_label, setting_key
from .base import HubEngineLike, RunAction, locked_by_no_launch
from .keep_alive import keep_until_finished
from .persistence import ZOOM_KEY
from .zoom import (
    WheelZoomFilter,
    ZoomController,
    find_zoom_controller,
    follow_zoom,
    step_zoom,
    zoom_level,
    zoomed_font,
)

__all__ = [
    "WIDGET_KINDS",
    "RepoDialog",
    "WidgetFactory",
    "open_repo_dialog",
    "show_chores_dialog",
]

WidgetFactory = Callable[
    [RepoSetting, RepoName, Any, HubEngineLike, RunAction, bool], QWidget
]
"""Builds one setting's widget from ``(setting, repo, value, engine, run_action,
disabled)``; a widget sending a repo action calls ``run_action(id, None, repo)``."""

_TITLE = "Repos"

_LAUNCH_BUTTONS = frozenset({"open_repo_session"})
"""Button settings that start something, disabled under ``--no-launch``."""


def _write(engine: HubEngineLike, key: str, value: Any) -> None:
    """Save ``value`` at ``key``; the store's change callback runs (``notify``)."""
    engine.settings.update(key, lambda _old: value)


def _open_url(url: str) -> None:
    """Open ``url`` in the browser; ``webbrowser.open`` is looked up per call."""
    webbrowser.open(url)


def _toggle(  # pylint: disable=too-many-arguments,too-many-positional-arguments
    setting: RepoSetting,
    repo: RepoName,
    value: Any,
    engine: HubEngineLike,
    run_action: RunAction,
    disabled: bool,
) -> QWidget:
    """Return a checkbox that writes its state to the setting's ``hub.json`` key."""
    del run_action
    box = QCheckBox()
    box.setChecked(bool(value))
    box.setEnabled(not disabled)
    key = setting_key(setting, repo)
    if key is not None:
        # pylint: disable-next=no-member  # inherited Qt signal
        box.toggled.connect(partial(_write, engine, key))
    return box


def _readonly(  # pylint: disable=too-many-arguments,too-many-positional-arguments
    setting: RepoSetting,
    repo: RepoName,
    value: Any,
    engine: HubEngineLike,
    run_action: RunAction,
    disabled: bool,
) -> QWidget:
    """Return a label showing the value."""
    del setting, repo, engine, run_action, disabled
    return QLabel(str(value))


def _link(  # pylint: disable=too-many-arguments,too-many-positional-arguments
    setting: RepoSetting,
    repo: RepoName,
    value: Any,
    engine: HubEngineLike,
    run_action: RunAction,
    disabled: bool,
) -> QWidget:
    """Return the repo name linking to ``value`` (opened in the browser).

    Without a URL the repo name is plain text.
    """
    del setting, engine, run_action, disabled
    if not value:
        plain = QLabel(repo)
        plain.setTextFormat(Qt.TextFormat.PlainText)
        return plain
    label = QLabel(f'<a href="{html.escape(str(value))}">{html.escape(repo)}</a>')
    # pylint: disable-next=no-member  # inherited Qt signal
    label.linkActivated.connect(_open_url)
    return label


def _button(  # pylint: disable=too-many-arguments,too-many-positional-arguments
    setting: RepoSetting,
    repo: RepoName,
    value: Any,
    engine: HubEngineLike,
    run_action: RunAction,
    disabled: bool,
) -> QWidget:
    """Return a button sending the repo action named by the setting's id."""
    del value, engine
    button = QPushButton(setting.label)
    button.setEnabled(not disabled)

    def clicked() -> None:
        run_action(setting.id, None, repo)

    # pylint: disable-next=no-member  # inherited Qt signal
    button.clicked.connect(clicked)
    return button


def _text(  # pylint: disable=too-many-arguments,too-many-positional-arguments
    setting: RepoSetting,
    repo: RepoName,
    value: Any,
    engine: HubEngineLike,
    run_action: RunAction,
    disabled: bool,
) -> QWidget:
    """Return a line edit that writes its stripped text once editing finishes.

    Compares with the text last shown (the value callback supplies the
    default when nothing is saved): finishing without an edit writes nothing
    and fires no change callback.
    """
    del run_action
    shown = [str(value)]
    edit = QLineEdit(shown[0])
    edit.setEnabled(not disabled)
    key = setting_key(setting, repo)
    if key is not None:

        def finished() -> None:
            text = edit.text().strip()
            if text != shown[0]:
                _write(engine, key, text)
                shown[0] = text

        # pylint: disable-next=no-member  # inherited Qt signal
        edit.editingFinished.connect(finished)
    return edit


def _chores(  # pylint: disable=too-many-arguments,too-many-positional-arguments
    setting: RepoSetting,
    repo: RepoName,
    value: Any,
    engine: HubEngineLike,
    run_action: RunAction,
    disabled: bool,
) -> QWidget:
    """Return a ``Chores (N)`` button opening the list; a disabled ``–`` without."""
    del setting, engine, run_action, disabled
    if isinstance(value, str):
        button = QPushButton(value)
        button.setEnabled(False)
        return button
    chores: tuple[ChoreIssue, ...] = tuple(value)
    button = QPushButton(f"Chores ({len(chores)})")

    def clicked() -> None:
        show_chores_dialog(repo, chores, button.window())

    # pylint: disable-next=no-member  # inherited Qt signal
    button.clicked.connect(clicked)
    return button


def _chore_text(chore: ChoreIssue) -> str:
    """Return ``#<n>  <title>``, followed by ``  [<status>]`` when it has one."""
    text = f"#{chore.number}  {chore.title}"
    return f"{text}  [{chore.status}]" if chore.status else text


def _open_item(item: QListWidgetItem) -> None:
    """Open the issue URL stored on a chores list item."""
    _open_url(str(item.data(Qt.ItemDataRole.UserRole)))


def show_chores_dialog(
    repo: RepoName, chores: Sequence[ChoreIssue], parent: QWidget | None
) -> QDialog:
    """Show the repo's chore issues; double-clicking one opens it in the browser.

    Non-modal, deleted when closed; without a parent, a module-level
    reference keeps it alive until it finishes.

    Returns:
        The shown dialog.
    """
    dialog = QDialog(parent)
    dialog.setWindowTitle(f"Chores – {repo}")
    dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    dialog.setModal(False)
    items = QListWidget(dialog)
    for chore in chores:
        item = QListWidgetItem(_chore_text(chore), items)
        item.setData(Qt.ItemDataRole.UserRole, chore.url)
    items.itemDoubleClicked.connect(_open_item)  # pylint: disable=no-member
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close, dialog)
    buttons.rejected.connect(dialog.reject)  # pylint: disable=no-member
    layout = QVBoxLayout(dialog)
    layout.addWidget(items)
    layout.addWidget(buttons)
    dialog.resize(480, 320)
    follow_zoom(dialog)
    if parent is None:
        keep_until_finished(dialog)
    dialog.show()
    return dialog


WIDGET_KINDS: dict[str, WidgetFactory] = {
    "toggle": _toggle,
    "readonly": _readonly,
    "link": _link,
    "button": _button,
    "text": _text,
    "chores": _chores,
}


def _disabled_reason(
    setting: RepoSetting, repo: RepoName, settings: Settings
) -> str | None:
    """Return why ``setting`` is disabled for ``repo``; ``None`` when enabled."""
    if setting.disabled is None:
        return None
    return setting.disabled(repo, settings)


def _locked(setting: RepoSetting, repo: RepoName, no_launch: bool) -> bool:
    """Return whether ``--no-launch`` disables the setting's widget."""
    if not no_launch:
        return False
    key = setting_key(setting, repo)
    if key is not None and locked_by_no_launch(key):
        return True
    return setting.kind == "button" and setting.id in _LAUNCH_BUTTONS


_ZOOM_KEYS: tuple[tuple[str, int], ...] = (
    ("Ctrl++", 1),
    ("Ctrl+=", 1),
    ("Ctrl+-", -1),
    ("Ctrl+0", 0),
)
"""Dialog zoom shortcuts and their step; ``0`` resets to zoom 1.0."""


class RepoDialog(QDialog):
    """Per-repo settings of every configured repo, shown or hidden.

    ``table`` has one row per repo and one column per setting with a widget
    factory; ``widgets`` maps ``(repo, setting id)`` to the cell widget.
    With a ``ZoomController`` the dialog follows the main window's zoom, and
    its Ctrl+=/-/0 and Ctrl+wheel zoom the main window too; without one it
    starts at the saved zoom and zooms only itself.
    """

    def __init__(  # pylint: disable=too-many-arguments,too-many-positional-arguments
        self,
        payload: ReposPayload,
        engine: HubEngineLike,
        run_action: RunAction,
        parent: QWidget | None = None,
        zoom: ZoomController | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(_TITLE)
        self.widgets: dict[tuple[RepoName, str], QWidget] = {}
        settings = engine.settings.snapshot()
        self._zoom_controller = zoom
        self.zoom = (
            zoom.level if zoom is not None else zoom_level(settings.get(ZOOM_KEY))
        )
        self.setFont(zoomed_font(QApplication.font(), self.zoom))

        columns = sorted(
            (s for s in settings_ui.REPO_SETTINGS if s.kind in WIDGET_KINDS),
            key=lambda s: s.order,
        )
        table = QTableWidget(len(payload.repos), len(columns), self)
        self.table = table
        table.verticalHeader().hide()
        table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        table.setSizeAdjustPolicy(QAbstractScrollArea.SizeAdjustPolicy.AdjustToContents)
        for col, setting in enumerate(columns):
            header = QTableWidgetItem(header_label(setting))
            header.setToolTip(setting.label)
            table.setHorizontalHeaderItem(col, header)
        for row, repo in enumerate(payload.repos):
            for col, setting in enumerate(columns):
                reason = _disabled_reason(setting, repo, settings)
                disabled = reason is not None or _locked(
                    setting, repo, payload.no_launch
                )
                value = setting.value(repo, settings, payload.snapshot)
                factory = WIDGET_KINDS[setting.kind]
                widget = factory(setting, repo, value, engine, run_action, disabled)
                # The disabled reason replaces the setting's own tooltip.
                tooltip = reason or setting.tooltip
                if tooltip:
                    widget.setToolTip(tooltip)
                table.setCellWidget(row, col, widget)
                self.widgets[(repo, setting.id)] = widget
        table.resizeColumnsToContents()
        table.resizeRowsToContents()

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close, self)
        buttons.rejected.connect(self.reject)  # pylint: disable=no-member
        layout = QVBoxLayout(self)
        layout.addWidget(table)
        layout.addWidget(buttons)
        self.adjustSize()

        for key, direction in _ZOOM_KEYS:
            shortcut = QShortcut(QKeySequence(key), self)
            # pylint: disable-next=no-member  # inherited Qt signal
            shortcut.activated.connect(partial(self._on_zoom_step, direction))
        # Parented to the dialog, which keeps it alive.
        table.viewport().installEventFilter(WheelZoomFilter(self._on_zoom_step, self))
        if zoom is not None:
            zoom.changed.connect(self.apply_zoom)

    def apply_zoom(self, level: float) -> None:
        """Show the table at zoom ``level``: zoomed font, cells sized to fit."""
        self.zoom = level
        self.setFont(zoomed_font(QApplication.font(), level))
        self.table.resizeColumnsToContents()
        self.table.resizeRowsToContents()
        self.adjustSize()

    def _on_zoom_step(self, direction: int) -> None:
        """Zoom one step in or out, or back to 1.0 for ``direction == 0``.

        With a controller the main window applies (and saves) the level and
        this dialog follows its ``changed``; without one only this dialog zooms.
        """
        level = step_zoom(self.zoom, direction) if direction else 1.0
        if self._zoom_controller is not None:
            self._zoom_controller.request(level)
        else:
            self.apply_zoom(level)


def open_repo_dialog(
    result: ActionResult,
    key: IssueKey | None,
    repo: RepoName | None,
    engine: HubEngineLike,
    run_action: RunAction,
) -> None:
    """``UI_ACTIONS`` handler of ``repos``: show a non-modal ``RepoDialog``.

    A failed result opens nothing: the status bar already shows its message.

    Raises:
        TypeError: An ok result carries no ``ReposPayload``.
    """
    del key, repo
    if not result.ok:
        return
    payload = result.payload
    if not isinstance(payload, ReposPayload):
        raise TypeError(f"repos result without a ReposPayload: {payload!r}")
    parent = QApplication.activeWindow()
    dialog = RepoDialog(
        payload, engine, run_action, parent, find_zoom_controller(parent)
    )
    dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    if parent is None:
        keep_until_finished(dialog)
    dialog.show()
