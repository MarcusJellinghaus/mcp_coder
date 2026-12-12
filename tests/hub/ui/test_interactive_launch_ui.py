"""Launch interactive in the hub UI: repo dialog entries and session row actions.

Runs over the real repo-setting and action registries, so the entries the
interactive launch registers are checked as the window renders them.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.hub.core import settings_ui
from mcp_coder.hub.core.actions import repo_extras
from mcp_coder.hub.core.actions.menu import ReposPayload
from mcp_coder.hub.core.assess.interactive_session import (
    SESSION_CELL,
    OpenMode,
    SessionCell,
)
from mcp_coder.hub.core.model import CellMap, RepoName, RowView
from mcp_coder.hub.core.results import ActionResult
from tests.hub.builders import DEFAULT_REPO, make_row, make_snapshot
from tests.hub.conftest import FakeActionRunner, FakeEngine

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")

A = RepoName("a")


def _dialogs() -> list[Any]:
    from PySide6.QtWidgets import QApplication

    from mcp_coder.hub.ui.repo_dialog import RepoDialog

    return [
        widget
        for widget in QApplication.topLevelWidgets()
        if isinstance(widget, RepoDialog) and widget.isVisible()
    ]


def test_repo_dialog_shows_launch_interactive_and_auto_merge(
    qtbot: Any,
    make_hub_window: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    from PySide6.QtWidgets import QCheckBox, QLabel

    def fake_get_config_values(
        keys: list[tuple[str, str, str | None]],
    ) -> dict[tuple[str, str], Any]:
        return {(section, key): key == "auto_merge" for section, key, _env in keys}

    def no_workspace_base() -> Any:
        raise ValueError("workspace_base not configured")

    monkeypatch.setattr(settings_ui, "get_config_values", fake_get_config_values)
    monkeypatch.setattr(
        repo_extras,
        "get_config_values",
        lambda keys: {(section, key): None for section, key, _env in keys},
    )
    monkeypatch.setattr(repo_extras, "load_vscodeclaude_config", no_workspace_base)
    payload = ReposPayload(repos=(A,), no_launch=False, snapshot=make_snapshot())
    engine = FakeEngine(
        runner=FakeActionRunner({"repos": ActionResult(ok=True, payload=payload)}),
        settings_path=tmp_path / "hub.json",
    )
    window = make_hub_window(engine)
    entry = next(a for a in window.menu("Settings").actions() if a.text() == "Repos…")
    entry.trigger()
    qtbot.waitUntil(lambda: len(_dialogs()) == 1, timeout=2000)
    dialog = _dialogs()[0]
    try:
        assert isinstance(dialog.widgets[(A, "interactive")], QCheckBox)
        auto_merge = dialog.widgets[(A, "auto_merge")]
        assert isinstance(auto_merge, QLabel)
        assert auto_merge.text() == "on"
    finally:
        dialog.close()


def _session_row(
    number: int, *, open_mode: OpenMode | None, can_delete: bool
) -> RowView:
    folder = f"C:/sessions/repo_{number}"
    cell = SessionCell(
        folder=folder,
        git="Clean",
        active=open_mode == "show",
        to_be_deleted=False,
        session_count=1,
        kind=None,
        no_launch=False,
        capacity=None,
        open_mode=open_mode,
        can_delete=can_delete,
    )
    return make_row(
        key=(DEFAULT_REPO, number),
        title=f"Issue {number}",
        url=f"https://github.com/{DEFAULT_REPO}/issues/{number}",
        cells=CellMap({SESSION_CELL.name: cell}),
    )


def test_row_menu_offers_open_and_delete_session(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    row_show = _session_row(1, open_mode="show", can_delete=False)
    row_delete = _session_row(2, open_mode=None, can_delete=True)
    row_launch = _session_row(3, open_mode="launch", can_delete=False)
    engine = FakeEngine(
        [make_snapshot(rows=[row_show, row_delete, row_launch])],
        settings_path=tmp_path / "hub.json",
    )
    window = make_hub_window(engine)
    engine.emit_next()
    qtbot.waitUntil(lambda: window.model.snapshot is not None, timeout=2000)

    session_labels = {"Show session", "Open session", "Force-delete session folder"}
    for row, label in (
        (row_show, "Show session"),
        (row_delete, "Force-delete session folder"),
        (row_launch, "Open session"),
    ):
        menu = window.row_menu(window.model.index_of(row.key))
        assert menu is not None
        labels = [entry.text() for entry in menu.actions()]
        assert label in labels
        assert not (session_labels - {label}) & set(labels)
