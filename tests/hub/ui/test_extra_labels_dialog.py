"""View → Also show labels…: the checklist dialog and its UI-action handler."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.hub.core.actions.extra_labels import ExtraLabelsPayload
from mcp_coder.hub.core.model import HubSnapshot, IssueKey, RepoName
from mcp_coder.hub.core.results import ActionResult
from tests.hub.builders import make_row, make_snapshot
from tests.hub.fakes import FakeActionRunner, FakeEngine

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")

# pylint: disable=wrong-import-position
from mcp_coder.hub.ui import extensions  # noqa: E402
from mcp_coder.hub.ui.extra_labels_dialog import (  # noqa: E402
    ExtraLabelsDialog,
    open_extra_labels_dialog,
)

PAYLOAD = ExtraLabelsPayload(labels=("bug", "docs", "Hub"), chosen=("HUB",))


def _no_run(action_id: str, key: IssueKey | None, repo: RepoName | None) -> None:
    raise AssertionError(f"unexpected run_action({action_id!r}, {key!r}, {repo!r})")


def _snapshot() -> HubSnapshot:
    return make_snapshot(rows=[make_row()])


def _window(
    qtbot: Any,
    make_hub_window: Callable[..., Any],
    tmp_path: Path,
    runner: FakeActionRunner | None = None,
) -> tuple[Any, FakeEngine]:
    """Return a window showing one row and its engine."""
    engine = FakeEngine([_snapshot()], runner, settings_path=tmp_path / "xl_hub.json")
    window = make_hub_window(engine)
    shown = engine.emit_next()
    qtbot.waitUntil(lambda: window.model.snapshot is shown, timeout=2000)
    return window, engine


def _open(
    window: Any,
    engine: FakeEngine,
    monkeypatch: pytest.MonkeyPatch,
    payload: ExtraLabelsPayload = PAYLOAD,
) -> ExtraLabelsDialog:
    from PySide6.QtWidgets import QApplication

    monkeypatch.setattr(QApplication, "activeWindow", staticmethod(lambda: window))
    open_extra_labels_dialog(
        ActionResult(ok=True, payload=payload), None, None, engine, _no_run
    )
    dialogs = window.findChildren(ExtraLabelsDialog)
    assert len(dialogs) == 1
    dialog: ExtraLabelsDialog = dialogs[0]
    assert dialog.isVisible()
    return dialog


def _items(dialog: ExtraLabelsDialog) -> list[tuple[str, bool]]:
    from PySide6.QtCore import Qt

    widget = dialog.labels
    return [
        (
            widget.item(i).text(),
            widget.item(i).checkState() == Qt.CheckState.Checked,
        )
        for i in range(widget.count())
    ]


def _set_checked(dialog: ExtraLabelsDialog, text: str, on: bool) -> None:
    from PySide6.QtCore import Qt

    widget = dialog.labels
    for i in range(widget.count()):
        item = widget.item(i)
        if item.text() == text:
            item.setCheckState(Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)
            return
    raise AssertionError(f"no item {text!r}")


def _finished(dialog: ExtraLabelsDialog) -> list[int]:
    finished: list[int] = []
    dialog.finished.connect(finished.append)
    return finished


def test_items_follow_payload_order_and_saved_ones_are_checked(
    qtbot: Any,
    make_hub_window: Callable[..., Any],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    window, engine = _window(qtbot, make_hub_window, tmp_path)
    dialog = _open(window, engine, monkeypatch)
    assert dialog.windowTitle() == "Also show labels"
    assert dialog.labels.objectName() == "labels"
    assert _items(dialog) == [("bug", False), ("docs", False), ("Hub", True)]
    assert dialog.ticked() == ["Hub"]


def test_ok_saves_the_ticked_labels_in_display_order_and_closes(
    qtbot: Any,
    make_hub_window: Callable[..., Any],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from PySide6.QtWidgets import QDialog, QDialogButtonBox

    window, engine = _window(qtbot, make_hub_window, tmp_path)
    dialog = _open(window, engine, monkeypatch)
    finished = _finished(dialog)
    _set_checked(dialog, "bug", True)

    dialog.buttons.button(QDialogButtonBox.StandardButton.Ok).click()

    assert engine.extra_labels_set == [["bug", "Hub"]]
    assert finished == [QDialog.DialogCode.Accepted.value]


def test_cancel_saves_nothing(
    qtbot: Any,
    make_hub_window: Callable[..., Any],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from PySide6.QtWidgets import QDialog, QDialogButtonBox

    window, engine = _window(qtbot, make_hub_window, tmp_path)
    dialog = _open(window, engine, monkeypatch)
    finished = _finished(dialog)
    _set_checked(dialog, "bug", True)

    dialog.buttons.button(QDialogButtonBox.StandardButton.Cancel).click()

    assert not engine.extra_labels_set
    assert finished == [QDialog.DialogCode.Rejected.value]


def test_unticking_everything_saves_an_empty_list(
    qtbot: Any,
    make_hub_window: Callable[..., Any],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from PySide6.QtWidgets import QDialogButtonBox

    window, engine = _window(qtbot, make_hub_window, tmp_path)
    dialog = _open(window, engine, monkeypatch)
    _set_checked(dialog, "Hub", False)

    dialog.buttons.button(QDialogButtonBox.StandardButton.Ok).click()

    assert engine.extra_labels_set == [[]]


def test_failed_result_opens_no_dialog(
    qtbot: Any,
    make_hub_window: Callable[..., Any],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from PySide6.QtWidgets import QApplication

    window, engine = _window(qtbot, make_hub_window, tmp_path)
    monkeypatch.setattr(QApplication, "activeWindow", staticmethod(lambda: window))
    open_extra_labels_dialog(
        ActionResult(ok=False, message="hub is stopping"), None, None, engine, _no_run
    )
    assert not window.findChildren(ExtraLabelsDialog)


def test_wrong_payload_raises_type_error(tmp_path: Path) -> None:
    engine = FakeEngine(settings_path=tmp_path / "hub.json")
    with pytest.raises(TypeError, match="ExtraLabelsPayload"):
        open_extra_labels_dialog(
            ActionResult(ok=True, payload="nope"), None, None, engine, _no_run
        )


def test_no_hub_window_opens_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, qapp: Any
) -> None:
    del qapp
    from PySide6.QtWidgets import QApplication

    monkeypatch.setattr(QApplication, "activeWindow", staticmethod(lambda: None))
    monkeypatch.setattr(QApplication, "topLevelWidgets", staticmethod(lambda: []))
    engine = FakeEngine(settings_path=tmp_path / "hub.json")
    open_extra_labels_dialog(
        ActionResult(ok=True, payload=PAYLOAD), None, None, engine, _no_run
    )
    assert not engine.extra_labels_set


def test_view_menu_entry_opens_the_dialog(
    qtbot: Any,
    make_hub_window: Callable[..., Any],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from PySide6.QtWidgets import QApplication

    runner = FakeActionRunner(
        {"extra_labels_dialog": ActionResult(ok=True, payload=PAYLOAD)}
    )
    window, _engine = _window(qtbot, make_hub_window, tmp_path, runner=runner)
    monkeypatch.setattr(QApplication, "activeWindow", staticmethod(lambda: window))
    assert extensions.UI_ACTIONS["extra_labels_dialog"] is open_extra_labels_dialog
    entry = next(
        a for a in window.menu("View").actions() if a.text() == "Also show labels…"
    )
    entry.trigger()
    qtbot.waitUntil(
        lambda: len(window.findChildren(ExtraLabelsDialog)) == 1, timeout=2000
    )
