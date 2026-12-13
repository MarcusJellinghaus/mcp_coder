"""Merge in the row's context menu: the real ``MERGE`` action through the hub window."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.config.label_config import get_labels_config_path, load_labels_config
from mcp_coder.hub.core.assess.interactive_session import SESSION_CELL, SessionCell
from mcp_coder.hub.core.assess.pr_cell import PR_CELL, PrCell
from mcp_coder.hub.core.labels import catalogue_from_config
from mcp_coder.hub.core.model import CellMap, RowView
from mcp_coder.hub.core.results import ActionResult
from tests.hub.builders import DEFAULT_REPO, make_row, make_snapshot
from tests.hub.fakes import FakeActionRunner, FakeEngine

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")

KEY = (DEFAULT_REPO, 1)
NOT_MERGED = "PR changed — not merged"
REAL = catalogue_from_config(load_labels_config(get_labels_config_path()))


def _merge_ready_row() -> RowView:
    status = next(s for s in REAL.statuses.values() if s.internal_id == "pr_created")
    pr = PrCell(
        number=7,
        url=f"https://github.com/{DEFAULT_REPO}/pull/7",
        branch="1-x",
        head_sha="0123456789abcdef0123456789abcdef01234567",
        base_branch="main",
        merge_ready=True,
    )
    session = SessionCell(
        folder=None,
        git=None,
        active=None,
        to_be_deleted=False,
        session_count=0,
        kind=None,
        no_launch=False,
        capacity=None,
        open_mode=None,
        can_delete=False,
    )
    return make_row(
        status=status,
        cells=CellMap({PR_CELL.name: pr, SESSION_CELL.name: session}),
    )


def _window(qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path) -> Any:
    """Build a window over one merge-ready row with the real action registry."""
    from PySide6.QtCore import QModelIndex

    snapshot = make_snapshot(rows=[_merge_ready_row()])
    engine = FakeEngine(
        [snapshot],
        FakeActionRunner({"merge": ActionResult(ok=False, message=NOT_MERGED)}),
        settings_path=tmp_path / "hub.json",
    )
    window = make_hub_window(engine)
    engine.emit_next()
    qtbot.waitUntil(lambda: window.model.rowCount(QModelIndex()) == 1, timeout=2000)
    return window


def _patch_question(monkeypatch: pytest.MonkeyPatch, answer: str) -> list[str]:
    from PySide6.QtWidgets import QMessageBox

    asked: list[str] = []
    button = getattr(QMessageBox.StandardButton, answer)

    def question(_parent: Any, _title: str, text: str, *_args: Any) -> Any:
        asked.append(text)
        return button

    monkeypatch.setattr(QMessageBox, "question", staticmethod(question))
    return asked


def test_next_action_cell_has_no_button(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    from PySide6.QtCore import Qt

    from mcp_coder.hub.ui import tree_model

    window = _window(qtbot, make_hub_window, tmp_path)
    delegate = window._delegate  # pylint: disable=protected-access
    assert not hasattr(delegate, "inline_clicked")
    assert not hasattr(delegate, "button_rect")
    assert not hasattr(tree_model, "INLINE_ACTION_ROLE")
    column = next(
        i for i, spec in enumerate(window._columns) if spec.id == "next_action"
    )
    index = window.model.index_of(KEY).siblingAtColumn(column)
    assert window.model.data(index, Qt.ItemDataRole.UserRole + 2) is None


@pytest.mark.parametrize(("answer", "sent"), [("No", False), ("Yes", True)])
def test_right_click_merge_asks_and_runs_only_on_yes(  # pylint: disable=too-many-arguments
    qtbot: Any,
    make_hub_window: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    answer: str,
    sent: bool,
) -> None:
    asked = _patch_question(monkeypatch, answer)
    window = _window(qtbot, make_hub_window, tmp_path)
    menu = window.row_menu(window.model.index_of(KEY))
    assert menu is not None
    (entry,) = [a for a in menu.actions() if a.text() == "Merge"]
    entry.trigger()
    assert asked == ["Squash-merge PR #7 into main?"]
    assert window.engine.runner.calls == ([("merge", KEY, None)] if sent else [])
    if sent:
        qtbot.waitUntil(
            lambda: window.footer.message.text() == NOT_MERGED, timeout=2000
        )
