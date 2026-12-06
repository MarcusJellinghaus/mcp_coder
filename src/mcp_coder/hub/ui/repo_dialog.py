"""The repo settings dialog: one group per configured repo, one row per setting.

Rows come from ``settings_ui.REPO_SETTINGS``; each setting ``kind`` is drawn
by its ``WIDGET_KINDS`` factory (a kind without a factory is skipped). Both
are read as module attributes when the dialog is built, so extensions and
tests add kinds without changing this module. Never imports ``extensions``:
``extensions`` imports this module.
"""

from __future__ import annotations

from collections.abc import Callable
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
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..core import settings_ui
from ..core.actions.menu import ReposPayload
from ..core.model import IssueKey, RepoName
from ..core.results import ActionResult
from ..core.settings_ui import RepoSetting, setting_key
from .base import HubEngineLike, RunAction, locked_by_no_launch

__all__ = ["WIDGET_KINDS", "RepoDialog", "WidgetFactory", "open_repo_dialog"]

WidgetFactory = Callable[
    [RepoSetting, RepoName, Any, HubEngineLike, RunAction, bool], QWidget
]
"""Builds one setting's widget from ``(setting, repo, value, engine, run_action,
disabled)``; a widget sending a repo action calls ``run_action(id, None, repo)``."""

_TITLE = "Repos"

_parentless: list[QDialog] = []
"""Dialogs opened without an active window; kept referenced until they finish."""


def _write(engine: HubEngineLike, key: str, checked: bool) -> None:
    """Save ``checked`` at ``key``; the store's change callback runs (``notify``)."""
    engine.settings.update(key, lambda _old: checked)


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


WIDGET_KINDS: dict[str, WidgetFactory] = {"toggle": _toggle, "readonly": _readonly}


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

        content = QWidget()
        column = QVBoxLayout(content)
        settings = engine.settings.snapshot()
        repo_settings = sorted(settings_ui.REPO_SETTINGS, key=lambda s: s.order)
        for repo in payload.repos:
            box = QGroupBox(repo, content)
            form = QFormLayout(box)
            for setting in repo_settings:
                factory = WIDGET_KINDS.get(setting.kind)
                if factory is None:
                    continue
                key = setting_key(setting, repo)
                disabled = (
                    payload.no_launch and key is not None and locked_by_no_launch(key)
                )
                value = setting.value(repo, settings, payload.snapshot)
                widget = factory(setting, repo, value, engine, run_action, disabled)
                label = QLabel(setting.label, box)
                if setting.tooltip:
                    label.setToolTip(setting.tooltip)
                    widget.setToolTip(setting.tooltip)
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

    Raises:
        TypeError: The result carries no ``ReposPayload``.
    """
    del key, repo
    payload = result.payload
    if not isinstance(payload, ReposPayload):
        raise TypeError(f"repos result without a ReposPayload: {payload!r}")
    parent = QApplication.activeWindow()
    dialog = RepoDialog(payload, engine, run_action, parent)
    dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    if parent is None:
        # Without a Qt parent, the Python reference alone keeps the dialog alive.
        _parentless.append(dialog)
        dialog.finished.connect(partial(_forget, dialog))  # pylint: disable=no-member
    dialog.show()


def _forget(dialog: QDialog, _result: int) -> None:
    """Drop the reference to a parentless dialog once it has finished."""
    if dialog in _parentless:
        _parentless.remove(dialog)
