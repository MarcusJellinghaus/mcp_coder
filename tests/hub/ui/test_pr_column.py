"""PR column in the window: text, attention tint, row menu and double-click."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.hub.core.actions import open_pr
from mcp_coder.hub.core.assess.pr_cell import PrCell, PrFlag
from mcp_coder.hub.core.columns import COLUMNS
from mcp_coder.hub.core.model import Attention, CellMap, RowView
from tests.hub.builders import DEFAULT_REPO, make_row, make_snapshot
from tests.hub.conftest import FakeEngine

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")

COL = {c.id: i for i, c in enumerate(sorted(COLUMNS, key=lambda c: c.order))}
PR_URL = f"https://github.com/{DEFAULT_REPO}/pull/518"


def _pr_row() -> RowView:
    cell = PrCell(
        number=518,
        url=PR_URL,
        flags=(PrFlag("merge conflict", "GitHub mergeable state"),),
    )
    return make_row(attention=Attention.RED, cells=CellMap({"pr": cell}))


def test_pr_column_text_tint_and_open_pr(
    qtbot: Any,
    make_hub_window: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    from PySide6.QtCore import QModelIndex, Qt

    from mcp_coder.hub.ui.tree_model import ATTENTION_COLOURS

    # Guard: the fake runner never runs the action, so no browser may open.
    monkeypatch.setattr(f"{open_pr.__name__}.webbrowser.open", lambda url: True)
    engine = FakeEngine(
        [make_snapshot(rows=[_pr_row()])], settings_path=tmp_path / "hub.json"
    )
    window = make_hub_window(engine)
    engine.emit_next()
    qtbot.waitUntil(lambda: window.model.rowCount(QModelIndex()) == 1, timeout=2000)

    index = window.model.index(0, COL["pr"])
    assert (
        window.model.data(index, Qt.ItemDataRole.DisplayRole) == "#518 · merge conflict"
    )
    assert (
        window.model.data(index, Qt.ItemDataRole.BackgroundRole)
        == ATTENTION_COLOURS[Attention.RED]
    )

    menu = window.row_menu(window.model.index(0, 0))
    assert menu is not None
    assert "Open PR" in [entry.text() for entry in menu.actions()]

    window._on_double_click(index)
    assert window.engine.runner.calls[-1] == ("open_pr", (DEFAULT_REPO, 1), None)
