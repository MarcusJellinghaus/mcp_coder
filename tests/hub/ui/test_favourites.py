"""Favourites UI extension: the group is expanded on each appearance, then left alone."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.hub.core.groups import FAVOURITES_KEY
from mcp_coder.hub.core.model import GroupKey, GroupNode, HubSnapshot, RowView
from tests.hub.builders import DEFAULT_REPO, make_row, make_snapshot
from tests.hub.fakes import FakeEngine

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")


def _row(number: int) -> RowView:
    return make_row(
        key=(DEFAULT_REPO, number),
        title=f"Issue {number}",
        url=f"https://github.com/{DEFAULT_REPO}/issues/{number}",
    )


def _plain(*rows: RowView) -> HubSnapshot:
    return make_snapshot(rows=rows)


def _with_favourites(favourite: RowView, *rows: RowView) -> HubSnapshot:
    groups = (
        GroupNode(FAVOURITES_KEY, "Favourites", None, [favourite], None),
        *(GroupNode(r.key, r.title, r, [], None) for r in rows),
    )
    return make_snapshot(rows=(favourite, *rows), groups=groups)


LABEL_BUG_KEY: GroupKey = ("label:bug", 0)


def _with_label_group(labelled: RowView, *rows: RowView) -> HubSnapshot:
    groups = (
        GroupNode(LABEL_BUG_KEY, "Label: bug", None, [labelled], None),
        *(GroupNode(r.key, r.title, r, [], None) for r in rows),
    )
    return make_snapshot(rows=(labelled, *rows), groups=groups)


def _window(
    make_hub_window: Callable[..., Any], tmp_path: Path, *snapshots: HubSnapshot
) -> tuple[Any, FakeEngine]:
    engine = FakeEngine(list(snapshots), settings_path=tmp_path / "hub.json")
    return make_hub_window(engine), engine


def test_favourites_group_is_expanded_when_it_first_appears(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    window, engine = _window(
        make_hub_window,
        tmp_path,
        _plain(_row(1)),
        _with_favourites(_row(2), _row(1)),
    )
    engine.emit_next()
    qtbot.waitUntil(lambda: window.model.snapshot is engine.snapshot, timeout=2000)
    assert not window.model.index_of(FAVOURITES_KEY).isValid()

    engine.emit_next()
    qtbot.waitUntil(lambda: window.model.snapshot is engine.snapshot, timeout=2000)
    index = window.model.index_of(FAVOURITES_KEY)
    assert index.isValid()
    assert window.tree.isExpanded(index)


def test_favourites_group_is_expanded_again_when_it_reappears(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    window, engine = _window(
        make_hub_window,
        tmp_path,
        _with_favourites(_row(2), _row(1)),
        _plain(_row(1)),
        _with_favourites(_row(2), _row(1)),
    )
    engine.emit_next()
    qtbot.waitUntil(lambda: window.model.snapshot is engine.snapshot, timeout=2000)
    index = window.model.index_of(FAVOURITES_KEY)
    assert window.tree.isExpanded(index)
    window.tree.collapse(index)

    engine.emit_next()
    qtbot.waitUntil(lambda: window.model.snapshot is engine.snapshot, timeout=2000)
    assert not window.model.index_of(FAVOURITES_KEY).isValid()

    engine.emit_next()
    qtbot.waitUntil(lambda: window.model.snapshot is engine.snapshot, timeout=2000)
    index = window.model.index_of(FAVOURITES_KEY)
    assert index.isValid()
    assert window.tree.isExpanded(index)


def test_user_collapse_is_respected_on_later_snapshots(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    window, engine = _window(
        make_hub_window,
        tmp_path,
        _with_favourites(_row(2), _row(1)),
        _with_favourites(_row(2), _row(1), _row(3)),
    )
    engine.emit_next()
    qtbot.waitUntil(lambda: window.model.snapshot is engine.snapshot, timeout=2000)
    index = window.model.index_of(FAVOURITES_KEY)
    assert window.tree.isExpanded(index)

    window.tree.collapse(index)
    engine.emit_next()
    qtbot.waitUntil(lambda: window.model.snapshot is engine.snapshot, timeout=2000)
    index = window.model.index_of(FAVOURITES_KEY)
    assert index.isValid()
    assert not window.tree.isExpanded(index)


def test_label_group_is_expanded_when_it_first_appears(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    window, engine = _window(
        make_hub_window,
        tmp_path,
        _plain(_row(1)),
        _with_label_group(_row(2), _row(1)),
    )
    engine.emit_next()
    qtbot.waitUntil(lambda: window.model.snapshot is engine.snapshot, timeout=2000)
    assert not window.model.index_of(LABEL_BUG_KEY).isValid()

    engine.emit_next()
    qtbot.waitUntil(lambda: window.model.snapshot is engine.snapshot, timeout=2000)
    index = window.model.index_of(LABEL_BUG_KEY)
    assert index.isValid()
    assert window.tree.isExpanded(index)


def test_label_group_collapse_is_respected_on_later_snapshots(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    window, engine = _window(
        make_hub_window,
        tmp_path,
        _with_label_group(_row(2), _row(1)),
        _with_label_group(_row(2), _row(1), _row(3)),
    )
    engine.emit_next()
    qtbot.waitUntil(lambda: window.model.snapshot is engine.snapshot, timeout=2000)
    index = window.model.index_of(LABEL_BUG_KEY)
    assert window.tree.isExpanded(index)

    window.tree.collapse(index)
    engine.emit_next()
    qtbot.waitUntil(lambda: window.model.snapshot is engine.snapshot, timeout=2000)
    index = window.model.index_of(LABEL_BUG_KEY)
    assert index.isValid()
    assert not window.tree.isExpanded(index)


def test_label_group_is_expanded_again_when_it_reappears(
    qtbot: Any, make_hub_window: Callable[..., Any], tmp_path: Path
) -> None:
    window, engine = _window(
        make_hub_window,
        tmp_path,
        _with_label_group(_row(2), _row(1)),
        _plain(_row(1)),
        _with_label_group(_row(2), _row(1)),
    )
    engine.emit_next()
    qtbot.waitUntil(lambda: window.model.snapshot is engine.snapshot, timeout=2000)
    index = window.model.index_of(LABEL_BUG_KEY)
    assert window.tree.isExpanded(index)
    window.tree.collapse(index)

    engine.emit_next()
    qtbot.waitUntil(lambda: window.model.snapshot is engine.snapshot, timeout=2000)
    assert not window.model.index_of(LABEL_BUG_KEY).isValid()

    engine.emit_next()
    qtbot.waitUntil(lambda: window.model.snapshot is engine.snapshot, timeout=2000)
    index = window.model.index_of(LABEL_BUG_KEY)
    assert index.isValid()
    assert window.tree.isExpanded(index)


def test_favourites_extension_is_registered() -> None:
    from mcp_coder.hub.ui import extensions

    assert "favourites" in [e.id for e in extensions.UI_EXTENSIONS]
