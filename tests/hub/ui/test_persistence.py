"""Table and window state survive a restart through ``hub.json``.

A restart closes window 1 and builds window 2 over a new ``FakeEngine`` on
the same settings file.
"""

from __future__ import annotations

import dataclasses
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.hub.core.columns import COLUMNS
from mcp_coder.hub.core.columns.base import ColumnSpec
from mcp_coder.hub.core.filters import Filters
from tests.hub.conftest import FakeEngine

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")

ORDERED = sorted(COLUMNS, key=lambda c: c.order)
IDS = [c.id for c in ORDERED]
TITLE_COL = IDS.index("title")
REPO_COL = IDS.index("repo")
STATUS_COL = IDS.index("status")

Builder = Callable[..., Any]


def _open(
    qtbot: Any,
    make_hub_window: Builder,
    path: Path,
    columns: list[ColumnSpec] | None = None,
) -> Any:
    window = make_hub_window(FakeEngine(settings_path=path, columns=columns))
    window.show()
    qtbot.waitExposed(window)
    return window


def _restart(
    qtbot: Any,
    make_hub_window: Builder,
    window: Any,
    path: Path,
    columns: list[ColumnSpec] | None = None,
) -> Any:
    assert window.close() is True
    return _open(qtbot, make_hub_window, path, columns)


def _saved(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    loaded: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return loaded


def test_sort_hidden_column_and_width_survive(
    qtbot: Any, make_hub_window: Builder, tmp_path: Path
) -> None:
    from PySide6.QtCore import Qt

    path = tmp_path / "persist_hub.json"
    first = _open(qtbot, make_hub_window, path)
    first.tree.sortByColumn(STATUS_COL, Qt.SortOrder.DescendingOrder)
    first.tree.setColumnHidden(REPO_COL, True)
    first.tree.setColumnWidth(STATUS_COL, 222)

    second = _restart(qtbot, make_hub_window, first, path)

    header = second.tree.header()
    assert header.sortIndicatorSection() == STATUS_COL
    assert header.sortIndicatorOrder() == Qt.SortOrder.DescendingOrder
    assert second.tree.isColumnHidden(REPO_COL)
    assert second.tree.columnWidth(STATUS_COL) == 222
    table = _saved(path)["table"]
    assert table["sort"] == {"column": "status", "order": "desc"}
    assert table["columns"]["repo"] == {"visible": False}
    assert table["columns"]["status"] == {"visible": True, "width": 222}
    assert table["columns"]["title"] == {"visible": True}


def test_unknown_column_ignored_and_new_column_uses_spec_defaults(
    qtbot: Any, make_hub_window: Builder, tmp_path: Path
) -> None:
    path = tmp_path / "persist_hub.json"
    first = _open(qtbot, make_hub_window, path)
    first.tree.setColumnWidth(STATUS_COL, 210)
    assert first.close() is True
    data = _saved(path)
    data["table"]["columns"]["gone"] = {"visible": False, "width": 999}
    data["table"]["sort"] = {"column": "gone", "order": "desc"}
    path.write_text(json.dumps(data), encoding="utf-8")

    new = dataclasses.replace(ORDERED[0], id="new", header="New", order=1, width=77)
    second = _open(qtbot, make_hub_window, path, [new, *COLUMNS])

    assert not second.tree.isColumnHidden(0)
    assert second.tree.columnWidth(0) == 77
    # Index of "status" shifted by one: the restore matches by id.
    assert second.tree.columnWidth(STATUS_COL + 1) == 210
    assert second.tree.header().sortIndicatorSection() == -1


def test_hidden_column_gets_a_width_when_shown_again(
    qtbot: Any, make_hub_window: Builder, tmp_path: Path
) -> None:
    path = tmp_path / "persist_hub.json"
    first = _open(qtbot, make_hub_window, path)
    first.tree.setColumnHidden(REPO_COL, True)

    second = _restart(qtbot, make_hub_window, first, path)
    assert second.tree.isColumnHidden(REPO_COL)
    second.tree.setColumnHidden(REPO_COL, False)
    assert second.tree.columnWidth(REPO_COL) > 0


def test_filters_and_view_mode_survive(
    qtbot: Any, make_hub_window: Builder, tmp_path: Path
) -> None:
    path = tmp_path / "persist_hub.json"
    first = _open(qtbot, make_hub_window, path)
    first.toggle_actions["show_bot"].setChecked(False)
    combo = first.view_mode_combo
    other = next(
        combo.itemData(i) for i in range(combo.count()) if i != combo.currentIndex()
    )
    combo.setCurrentIndex(combo.findData(other))
    assert first.engine.filters_set == [Filters(show_bot=False)]

    second = _restart(qtbot, make_hub_window, first, path)
    assert not second.toggle_actions["show_bot"].isChecked()
    assert second.view_mode_combo.currentData() == other


def _fake_dock(monkeypatch: pytest.MonkeyPatch) -> None:
    from PySide6.QtWidgets import QLabel

    from mcp_coder.hub.ui import extensions
    from mcp_coder.hub.ui.extensions import DockSpec

    def factory(window: Any, bridge: Any) -> Any:
        del bridge
        return QLabel("fake dock", window)

    monkeypatch.setattr(
        extensions, "DOCKS", [DockSpec("fake", "Fake dock", 10, factory)]
    )


def test_hidden_dock_stays_hidden(
    qtbot: Any,
    make_hub_window: Builder,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    _fake_dock(monkeypatch)
    path = tmp_path / "persist_hub.json"
    first = _open(qtbot, make_hub_window, path)
    assert not first.docks["fake"].isHidden()
    first.docks["fake"].hide()

    second = _restart(qtbot, make_hub_window, first, path)
    assert second.docks["fake"].isHidden()


def test_dock_area_survives(
    qtbot: Any,
    make_hub_window: Builder,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    from PySide6.QtCore import Qt

    _fake_dock(monkeypatch)
    path = tmp_path / "persist_hub.json"
    first = _open(qtbot, make_hub_window, path)
    first.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, first.docks["fake"])

    second = _restart(qtbot, make_hub_window, first, path)
    assert (
        second.dockWidgetArea(second.docks["fake"])
        == Qt.DockWidgetArea.LeftDockWidgetArea
    )


def test_geometry_survives(
    qtbot: Any, make_hub_window: Builder, tmp_path: Path
) -> None:
    # The offscreen screen is 800 x 600 and restoreGeometry fits the window
    # to the screen, so the size stays inside it.
    path = tmp_path / "persist_hub.json"
    first = _open(qtbot, make_hub_window, path)
    first.resize(700, 450)
    qtbot.waitUntil(lambda: first.width() == 700, timeout=2000)

    second = _restart(qtbot, make_hub_window, first, path)
    assert (second.width(), second.height()) == (700, 450)


def test_table_state_survives_a_header_decorating_extension(
    qtbot: Any,
    make_hub_window: Builder,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    from PySide6.QtCore import QObject, Qt

    from mcp_coder.hub.ui import extensions
    from mcp_coder.hub.ui.extensions import UiExtension

    headers: list[Any] = []

    class Filter(QObject):
        """Event filter that passes every event on."""

        def eventFilter(self, watched: Any, event: Any) -> bool:
            del watched, event
            return False

    def install(window: Any, bridge: Any, app: Any, engine: Any) -> None:
        del bridge, app, engine
        header = window.tree.header()
        header.setStyleSheet("QHeaderView::section { font-weight: bold; }")
        header.installEventFilter(Filter(window))
        headers.append(header)

    monkeypatch.setattr(extensions, "UI_EXTENSIONS", [UiExtension("deco", install)])
    path = tmp_path / "persist_hub.json"
    first = _open(qtbot, make_hub_window, path)
    first.tree.sortByColumn(TITLE_COL, Qt.SortOrder.AscendingOrder)
    first.tree.setColumnHidden(STATUS_COL, True)
    first.tree.setColumnWidth(REPO_COL, 205)

    second = _restart(qtbot, make_hub_window, first, path)
    assert second.tree.header() is headers[-1]
    assert "font-weight" in second.tree.header().styleSheet()
    assert second.tree.header().sortIndicatorSection() == TITLE_COL
    assert second.tree.isColumnHidden(STATUS_COL)
    assert second.tree.columnWidth(REPO_COL) == 205


def test_header_change_saves_after_the_debounce(
    qtbot: Any, make_hub_window: Builder, tmp_path: Path
) -> None:
    path = tmp_path / "persist_hub.json"
    window = _open(qtbot, make_hub_window, path)
    assert "table" not in _saved(path)

    window.tree.setColumnWidth(STATUS_COL, 199)

    qtbot.waitUntil(lambda: "table" in _saved(path), timeout=3000)
    assert _saved(path)["table"]["columns"]["status"]["width"] == 199


def test_column_chooser_toggle_saves_after_the_debounce(
    qtbot: Any, make_hub_window: Builder, tmp_path: Path
) -> None:
    path = tmp_path / "persist_hub.json"
    window = _open(qtbot, make_hub_window, path)

    window._header_menu().actions()[REPO_COL].setChecked(False)

    qtbot.waitUntil(lambda: "table" in _saved(path), timeout=3000)
    assert _saved(path)["table"]["columns"]["repo"] == {"visible": False}


def test_saves_do_not_notify(
    qtbot: Any, make_hub_window: Builder, tmp_path: Path
) -> None:
    path = tmp_path / "persist_hub.json"
    window = _open(qtbot, make_hub_window, path)
    changes: list[str] = []
    window.engine.settings.set_on_change(lambda key, _old, _new: changes.append(key))

    window.save_state()

    saved = _saved(path)
    assert "table" in saved and "window" in saved
    assert changes == []


def test_close_kept_open_by_a_hook_does_not_save(
    qtbot: Any, make_hub_window: Builder, tmp_path: Path
) -> None:
    path = tmp_path / "persist_hub.json"
    window = _open(qtbot, make_hub_window, path)
    window.close_hooks.append(lambda: True)

    assert window.close() is False
    assert "window" not in _saved(path)


def test_invalid_window_state_is_skipped(
    qtbot: Any, make_hub_window: Builder, tmp_path: Path
) -> None:
    path = tmp_path / "persist_hub.json"
    path.write_text(
        json.dumps({"window": {"geometry": "not base64!", "state": 5}}),
        encoding="utf-8",
    )
    window = _open(qtbot, make_hub_window, path)
    assert window.isVisible()


def test_table_state_has_no_title_width(hub_window: Any) -> None:
    from mcp_coder.hub.ui import persistence

    state = persistence.table_state(hub_window.tree, ORDERED)

    assert state["columns"]["title"] == {"visible": True}
    assert "width" in state["columns"]["status"]


def test_restore_table_ignores_a_saved_title_width(hub_window: Any) -> None:
    from mcp_coder.hub.ui import persistence

    before = hub_window.tree.columnWidth(TITLE_COL)
    state = {"columns": {"title": {"visible": True, "width": before + 123}}}

    persistence.restore_table(hub_window.tree, ORDERED, state)

    assert hub_window.tree.columnWidth(TITLE_COL) == before


def test_saved_title_width_is_not_applied_on_startup(
    qtbot: Any, make_hub_window: Builder, tmp_path: Path
) -> None:
    path = tmp_path / "persist_hub.json"
    path.write_text(
        json.dumps({"table": {"columns": {"title": {"visible": True, "width": 987}}}}),
        encoding="utf-8",
    )

    window = _open(qtbot, make_hub_window, path)

    assert window.tree.columnWidth(TITLE_COL) != 987
