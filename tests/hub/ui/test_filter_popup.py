"""Filter popup: values with counts, search, tri-state Select all, OK / Cancel / Clear."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.hub.core.columns.basic import REPO_COLUMN
from mcp_coder.hub.core.model import RepoName, RowView
from tests.hub.builders import make_row, make_snapshot
from tests.hub.conftest import FakeEngine

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")


def _popup(
    counts: dict[str, int], excluded: set[str] | None = None
) -> tuple[Any, list[tuple[str, ...]]]:
    from mcp_coder.hub.ui.filter_popup import FilterPopup

    applied: list[tuple[str, ...]] = []
    popup = FilterPopup(counts, excluded or set(), applied.append)
    return popup, applied


def _items(popup: Any) -> list[Any]:
    return [popup.values.item(i) for i in range(popup.values.count())]


def _labels(popup: Any) -> list[str]:
    return [item.text() for item in _items(popup)]


def _item(popup: Any, value: str) -> Any:
    from mcp_coder.hub.ui.filter_popup import VALUE_ROLE

    return next(i for i in _items(popup) if i.data(VALUE_ROLE) == value)


def _ok(popup: Any) -> None:
    from PySide6.QtWidgets import QDialogButtonBox

    popup.buttons.button(QDialogButtonBox.StandardButton.Ok).click()


def test_lists_values_with_counts_blanks_last(qtbot: Any) -> None:
    del qtbot
    popup, _ = _popup({"beta": 2, "": 1, "Alpha": 3, "gamma": 1})
    assert _labels(popup) == ["Alpha (3)", "beta (2)", "gamma (1)", "(Blanks) (1)"]


def test_previously_excluded_values_are_unchecked(qtbot: Any) -> None:
    del qtbot
    from PySide6.QtCore import Qt

    popup, _ = _popup({"a": 1, "b": 1, "": 1}, {"b", ""})
    assert _item(popup, "a").checkState() == Qt.CheckState.Checked
    assert _item(popup, "b").checkState() == Qt.CheckState.Unchecked
    assert _item(popup, "").checkState() == Qt.CheckState.Unchecked
    assert popup.select_all.checkState() == Qt.CheckState.PartiallyChecked


def test_search_hides_non_matching_items(qtbot: Any) -> None:
    del qtbot
    popup, _ = _popup({"apple": 1, "banana": 1, "Pineapple": 1})
    popup.search.setText("APP")
    assert not _item(popup, "apple").isHidden()
    assert not _item(popup, "Pineapple").isHidden()
    assert _item(popup, "banana").isHidden()
    popup.search.setText("")
    assert not any(item.isHidden() for item in _items(popup))


def test_search_ignores_the_count(qtbot: Any) -> None:
    del qtbot
    popup, _ = _popup({"alpha": 12, "beta1": 3, "": 1})
    popup.search.setText("1")
    assert _item(popup, "alpha").isHidden()
    assert not _item(popup, "beta1").isHidden()
    assert _item(popup, "").isHidden()
    popup.search.setText("blanks")
    assert not _item(popup, "").isHidden()


def test_select_all_with_search_affects_only_visible_items(qtbot: Any) -> None:
    del qtbot
    from PySide6.QtCore import Qt

    popup, _ = _popup({"apple": 1, "banana": 1, "Pineapple": 1})
    popup.search.setText("app")
    assert popup.select_all.checkState() == Qt.CheckState.Checked

    popup.select_all.click()
    assert _item(popup, "apple").checkState() == Qt.CheckState.Unchecked
    assert _item(popup, "Pineapple").checkState() == Qt.CheckState.Unchecked
    assert _item(popup, "banana").checkState() == Qt.CheckState.Checked
    assert popup.select_all.checkState() == Qt.CheckState.Unchecked

    popup.select_all.click()
    assert _item(popup, "apple").checkState() == Qt.CheckState.Checked
    assert _item(popup, "Pineapple").checkState() == Qt.CheckState.Checked
    assert popup.select_all.checkState() == Qt.CheckState.Checked


def test_select_all_is_partially_checked_for_mixed_visible_items(qtbot: Any) -> None:
    del qtbot
    from PySide6.QtCore import Qt

    popup, _ = _popup({"apple": 1, "banana": 1, "Pineapple": 1}, {"banana"})
    assert popup.select_all.checkState() == Qt.CheckState.PartiallyChecked
    popup.search.setText("app")
    assert popup.select_all.checkState() == Qt.CheckState.Checked
    _item(popup, "apple").setCheckState(Qt.CheckState.Unchecked)
    assert popup.select_all.checkState() == Qt.CheckState.PartiallyChecked


def test_ok_applies_unchecked_values_sorted(qtbot: Any) -> None:
    del qtbot
    from PySide6.QtCore import Qt

    popup, applied = _popup({"c": 1, "a": 1, "b": 1, "": 1})
    _item(popup, "c").setCheckState(Qt.CheckState.Unchecked)
    _item(popup, "").setCheckState(Qt.CheckState.Unchecked)
    _ok(popup)
    assert applied == [("", "c")]


def test_ok_keeps_excluded_values_not_listed(qtbot: Any) -> None:
    del qtbot
    from PySide6.QtCore import Qt

    popup, applied = _popup({"a": 1, "b": 1}, {"gone", "a"})
    _item(popup, "b").setCheckState(Qt.CheckState.Unchecked)
    _ok(popup)
    assert applied == [("a", "b", "gone")]


def test_cancel_closes_without_applying(qtbot: Any) -> None:
    del qtbot
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QDialogButtonBox

    popup, applied = _popup({"a": 1})
    popup.show()
    _item(popup, "a").setCheckState(Qt.CheckState.Unchecked)
    popup.buttons.button(QDialogButtonBox.StandardButton.Cancel).click()
    assert applied == []
    assert not popup.isVisible()


def test_clear_applies_no_filter(qtbot: Any) -> None:
    del qtbot
    popup, applied = _popup({"a": 1, "b": 1}, {"a"})
    popup.show()
    popup.clear_button.click()
    assert applied == [()]
    assert not popup.isVisible()


def _repo_row(repo: str, number: int) -> RowView:
    return make_row(
        key=(f"owner/{repo}", number),
        repo_name=RepoName(repo),
        title=f"Issue {number}",
        url=f"https://github.com/owner/{repo}/issues/{number}",
    )


def _engine_with_filters(
    qtbot: Any,
    make_hub_window: Callable[..., Any],
    tmp_path: Path,
    stored: dict[str, list[str]],
) -> tuple[Any, FakeEngine]:
    """Return a window showing repo rows a, a, b, with ``stored`` as column filters."""
    from mcp_coder.hub.core.filters import COLUMN_FILTERS_KEY

    rows = (_repo_row("a", 1), _repo_row("a", 2), _repo_row("b", 3))
    snapshot = make_snapshot(
        rows=rows[:1],
        scope_rows=rows,
        column_filters={k: tuple(v) for k, v in stored.items()},
    )
    engine = FakeEngine([snapshot], settings_path=tmp_path / "hub.json")
    engine.settings.update(COLUMN_FILTERS_KEY, lambda _old: stored, notify=False)
    window = make_hub_window(engine)
    engine.emit_next()
    qtbot.waitUntil(lambda: window.model.snapshot is engine.snapshot, timeout=2000)
    return window, engine


def test_show_filter_popup_applies_full_mapping(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    from PySide6.QtCore import QPoint, Qt

    from mcp_coder.hub.ui.filter_popup import FilterPopup, show_filter_popup

    window, engine = _engine_with_filters(
        qtbot, make_hub_window, tmp_path, {"pr": ["merged"]}
    )

    popup = show_filter_popup(window, engine, REPO_COLUMN, QPoint(0, 0))
    assert window.findChild(FilterPopup) is popup
    assert popup.isVisible()
    assert popup.windowType() == Qt.WindowType.Popup
    assert _labels(popup) == ["a (2)", "b (1)"]

    _item(popup, "b").setCheckState(Qt.CheckState.Unchecked)
    _ok(popup)
    assert engine.column_filters_set == [{"pr": ["merged"], "repo": ["b"]}]


def test_show_filter_popup_keeps_filters_changed_after_opening(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    """A change not yet re-published (here: Clear all, then a Status filter) is kept."""
    from PySide6.QtCore import QPoint, Qt

    from mcp_coder.hub.ui.filter_popup import show_filter_popup

    window, engine = _engine_with_filters(
        qtbot, make_hub_window, tmp_path, {"pr": ["merged"]}
    )
    popup = show_filter_popup(window, engine, REPO_COLUMN, QPoint(0, 0))

    engine.set_column_filters({})
    engine.set_column_filters({"status": ["closed"]})
    _item(popup, "b").setCheckState(Qt.CheckState.Unchecked)
    _ok(popup)

    assert engine.column_filters_set[-1] == {"status": ["closed"], "repo": ["b"]}
    assert engine.settings.get("column_filters") == {
        "status": ["closed"],
        "repo": ["b"],
    }


def test_show_filter_popup_before_any_snapshot_is_empty(
    make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    from PySide6.QtCore import QPoint

    from mcp_coder.hub.ui.filter_popup import show_filter_popup

    engine = FakeEngine(settings_path=tmp_path / "hub.json")
    window = make_hub_window(engine)
    assert window.model.snapshot is None
    popup = show_filter_popup(window, engine, REPO_COLUMN, QPoint(0, 0))
    assert popup.values.count() == 0
