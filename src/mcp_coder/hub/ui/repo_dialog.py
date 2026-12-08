"""The repo settings dialog: one group per configured repo, one row per setting.

Rows come from ``settings_ui.REPO_SETTINGS``; each setting ``kind`` is drawn
by its ``WIDGET_KINDS`` factory (a kind without a factory is skipped). Both
are read as module attributes when the dialog is built, so extensions and
tests add kinds without changing this module. The chores entry opens a small
non-modal list dialog of the repo's chore issues (``show_chores_dialog``).
Never imports ``extensions``: ``extensions`` imports this module.
"""

from __future__ import annotations

import webbrowser
from collections.abc import Callable, Sequence
from functools import partial
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGroupBox,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..core import settings_ui
from ..core.actions.menu import ReposPayload
from ..core.model import IssueKey, RepoName
from ..core.results import ActionResult
from ..core.settings_ui import ChoreIssue, RepoSetting, setting_key
from .base import HubEngineLike, RunAction, locked_by_no_launch
from .keep_alive import keep_until_finished
from .persistence import ZOOM_KEY
from .zoom import zoom_level, zoomed_font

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

_NO_LINK = "–"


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
    """Return a label linking to ``value`` (opened in the browser); ``–`` without."""
    del setting, repo, engine, run_action, disabled
    if not value:
        return QLabel(_NO_LINK)
    label = QLabel(f'<a href="{value}">{value}</a>')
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


class RepoDialog(QDialog):
    """Per-repo settings of every configured repo, shown or hidden.

    ``widgets`` maps ``(repo, setting id)`` to the widget built for it.
    """

    def __init__(
        self,
        payload: ReposPayload,
        engine: HubEngineLike,
        run_action: RunAction,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(_TITLE)
        self.widgets: dict[tuple[RepoName, str], QWidget] = {}
        settings = engine.settings.snapshot()
        self.setFont(
            zoomed_font(QApplication.font(), zoom_level(settings.get(ZOOM_KEY)))
        )

        content = QWidget()
        column = QVBoxLayout(content)
        repo_settings = sorted(settings_ui.REPO_SETTINGS, key=lambda s: s.order)
        for repo in payload.repos:
            box = QGroupBox(repo, content)
            form = QFormLayout(box)
            for setting in repo_settings:
                factory = WIDGET_KINDS.get(setting.kind)
                if factory is None:
                    continue
                key = setting_key(setting, repo)
                reason = (
                    setting.disabled(repo) if setting.disabled is not None else None
                )
                disabled = reason is not None or (
                    payload.no_launch
                    and (
                        (key is not None and locked_by_no_launch(key))
                        or (setting.kind == "button" and setting.id in _LAUNCH_BUTTONS)
                    )
                )
                value = setting.value(repo, settings, payload.snapshot)
                widget = factory(setting, repo, value, engine, run_action, disabled)
                label = QLabel(setting.label, box)
                # The disabled reason replaces the setting's own tooltip.
                tooltip = reason or setting.tooltip
                if tooltip:
                    label.setToolTip(tooltip)
                    widget.setToolTip(tooltip)
                form.addRow(label, widget)
                self.widgets[(repo, setting.id)] = widget
            column.addWidget(box)
        column.addStretch(1)

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setWidget(content)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close, self)
        buttons.rejected.connect(self.reject)  # pylint: disable=no-member
        layout = QVBoxLayout(self)
        layout.addWidget(scroll)
        layout.addWidget(buttons)
        self.resize(420, 480)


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
    dialog = RepoDialog(payload, engine, run_action, parent)
    dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    if parent is None:
        keep_until_finished(dialog)
    dialog.show()
