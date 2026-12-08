"""Inline action: selection, the model role, and the tree-wide cell delegate."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import pytest

from mcp_coder.hub.core.actions.base import Action, ActionContext, ActionScope
from mcp_coder.hub.core.columns import COLUMNS
from mcp_coder.hub.core.model import HubSnapshot, RepoName, RowView
from mcp_coder.hub.core.results import ActionResult
from tests.hub.conftest import DEFAULT_REPO, make_catalogue, make_row, make_snapshot

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")

ORDERED_COLUMNS = sorted(COLUMNS, key=lambda c: c.order)
COL = {c.id: i for i, c in enumerate(ORDERED_COLUMNS)}


def _noop(ctx: ActionContext, row: RowView | None) -> ActionResult:
    del ctx, row
    return ActionResult(ok=True)


def _always(row: RowView | None, repo: RepoName | None, snap: HubSnapshot) -> bool:
    del row, repo, snap
    return True


def _never(row: RowView | None, repo: RepoName | None, snap: HubSnapshot) -> bool:
    del row, repo, snap
    return False


def _action(
    action_id: str,
    order: int,
    *,
    inline: bool = True,
    scope: ActionScope = "row",
    applies: Any = _always,
) -> Action:
    return Action(
        action_id,
        action_id.capitalize(),
        order,
        scope,
        applies=applies,
        run=_noop,
        inline=inline,
    )


def _row(number: int = 1, **overrides: Any) -> RowView:
    return make_row(
        key=(DEFAULT_REPO, number),
        title=f"Issue {number}",
        url=f"https://github.com/{DEFAULT_REPO}/issues/{number}",
        **overrides,
    )


def _model(actions: Sequence[Action], *rows: RowView) -> Any:
    from mcp_coder.hub.ui.tree_model import HubTreeModel

    model = HubTreeModel(ORDERED_COLUMNS, actions)
    model.apply_snapshot(make_snapshot(rows=rows))
    return model


# ----------------------------------------------------------- inline_action


def test_inline_action_picks_the_lowest_order_applicable_inline_action() -> None:
    from mcp_coder.hub.ui.tree_model import inline_action

    row = _row()
    actions = [
        _action("late", 20),
        _action("early", 10),
        _action("menu_only", 5, inline=False),
        _action("skipped", 1, applies=_never),
        _action("global", 0, scope="global"),
    ]
    snapshot = make_snapshot(rows=[row])
    chosen = inline_action(actions, row, snapshot)
    assert chosen is not None
    assert chosen.id == "early"


def test_inline_action_none_without_candidates() -> None:
    from mcp_coder.hub.ui.tree_model import inline_action

    row = _row()
    snapshot = make_snapshot(rows=[row])
    actions = [
        _action("menu_only", 5, inline=False),
        _action("skipped", 1, applies=_never),
        _action("global", 0, scope="global"),
    ]
    assert inline_action(actions, row, snapshot) is None
    assert inline_action([], row, snapshot) is None


# ------------------------------------------------------------------- model


def test_model_returns_the_inline_action_for_next_action_only(
    qtmodeltester: Any,
) -> None:
    from mcp_coder.hub.ui.tree_model import INLINE_ACTION_ROLE

    action = _action("start", 10)
    model = _model([action], _row())
    qtmodeltester.check(model, force_py=True)
    for column, index in COL.items():
        value = model.data(model.index(0, index), INLINE_ACTION_ROLE)
        assert value == (action if column == "next_action" else None)


def test_model_without_actions_has_no_inline_action() -> None:
    from mcp_coder.hub.ui.tree_model import INLINE_ACTION_ROLE, HubTreeModel

    model = HubTreeModel(ORDERED_COLUMNS)
    model.apply_snapshot(make_snapshot(rows=[_row()]))
    index = model.index(0, COL["next_action"])
    assert model.data(index, INLINE_ACTION_ROLE) is None


# ---------------------------------------------------------------- delegate


def _view(qtbot: Any, action: Action) -> tuple[Any, Any, Any]:
    from PySide6.QtWidgets import QTreeView

    from mcp_coder.hub.ui.delegate import CellDelegate

    model = _model([action], _row(1), _row(2))
    view = QTreeView()
    qtbot.addWidget(view)
    view.setUniformRowHeights(True)
    view.setModel(model)
    delegate = CellDelegate(view)
    view.setItemDelegate(delegate)
    view.setColumnWidth(COL["next_action"], 240)
    view.resize(1200, 300)
    view.show()
    qtbot.waitExposed(view)
    return view, model, delegate


def _option(view: Any, index: Any) -> Any:
    from PySide6.QtWidgets import QStyleOptionViewItem

    option = QStyleOptionViewItem()
    option.initFrom(view)
    option.rect = view.visualRect(index)
    return option


def _release_at(point: Any) -> Any:
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QMouseEvent

    pos = QPointF(point)
    return QMouseEvent(
        QEvent.Type.MouseButtonRelease,
        pos,
        pos,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
    )


def test_delegate_paints_without_error(qtbot: Any) -> None:
    view, _, _ = _view(qtbot, _action("start", 10))
    pixmap = view.grab()
    assert not pixmap.isNull()


def test_rows_are_taller_than_the_font_in_every_column(qtbot: Any) -> None:
    view, model, _ = _view(qtbot, _action("start", 10))
    font_height = view.fontMetrics().height()
    for column in COL.values():
        if view.isColumnHidden(column):
            continue
        height = view.visualRect(model.index(0, column)).height()
        assert height >= font_height + 8, column


def test_size_hint_adds_the_row_padding(qtbot: Any) -> None:
    view, model, delegate = _view(qtbot, _action("start", 10))
    index = model.index(0, COL["title"])
    hint = delegate.sizeHint(_option(view, index), index)
    assert hint.height() >= view.fontMetrics().height() + 10


def test_inline_button_is_taller_than_the_font(qtbot: Any) -> None:
    from mcp_coder.hub.ui.delegate import CellDelegate

    action = _action("start", 10)
    view, model, _ = _view(qtbot, action)
    option = _option(view, model.index(0, COL["next_action"]))
    button = CellDelegate.button_rect(option, action.label)
    assert button.height() >= view.fontMetrics().height() + 6


def test_window_uses_one_cell_delegate_for_the_whole_tree(
    make_hub_window: Any,
) -> None:
    from mcp_coder.hub.ui.delegate import CellDelegate

    window = make_hub_window()
    delegate = window.tree.itemDelegate()
    assert isinstance(delegate, CellDelegate)
    assert delegate is window._delegate  # pylint: disable=protected-access
    for column in range(window.model.columnCount()):
        assert window.tree.itemDelegateForColumn(column) is None


def test_release_on_the_button_emits_inline_clicked(qtbot: Any) -> None:
    from mcp_coder.hub.ui.delegate import CellDelegate

    action = _action("start", 10)
    view, model, delegate = _view(qtbot, action)
    index = model.index(1, COL["next_action"])
    option = _option(view, index)
    button = CellDelegate.button_rect(option, action.label)
    assert option.rect.contains(button)

    with qtbot.waitSignal(delegate.inline_clicked, timeout=2000) as blocker:
        handled = delegate.editorEvent(
            _release_at(button.center()), model, option, index
        )
    assert handled is True
    assert blocker.args == ["start", (DEFAULT_REPO, 2)]


def _status_view(qtbot: Any) -> tuple[Any, Any, Any]:
    from PySide6.QtWidgets import QTreeView

    from mcp_coder.hub.ui.delegate import CellDelegate

    status = make_catalogue().status("status-04:plan-review")
    model = _model([], _row(1, status=status))
    view = QTreeView()
    qtbot.addWidget(view)
    view.setModel(model)
    delegate = CellDelegate(view)
    view.setItemDelegate(delegate)
    view.resize(1200, 300)
    view.show()
    qtbot.waitExposed(view)
    return view, model, delegate


def test_delegate_paints_a_status_chip_into_an_image(qtbot: Any) -> None:
    from PySide6.QtGui import QImage, QPainter

    from mcp_coder.hub.ui.tree_model import CHIP_ROLE

    view, model, delegate = _status_view(qtbot)
    index = model.index(0, COL["status"])
    colour = index.data(CHIP_ROLE)
    assert colour is not None
    option = _option(view, index)
    image = QImage(view.viewport().size(), QImage.Format.Format_ARGB32)
    image.fill(0)
    painter = QPainter(image)
    try:
        delegate.paint(painter, option, index)
    finally:
        painter.end()
    cell = option.rect
    pixels = {
        image.pixelColor(x, y).name()
        for x in range(cell.left(), cell.right() + 1)
        for y in range(cell.top(), cell.bottom() + 1)
    }
    assert colour.name() in pixels


@pytest.mark.parametrize("point_size", [8, 16])
def test_chip_size_follows_the_font(qapp: Any, point_size: int) -> None:
    from PySide6.QtCore import QRect
    from PySide6.QtGui import QFont, QFontMetrics

    from mcp_coder.hub.ui.delegate import CellDelegate

    del qapp
    font = QFont()
    font.setPointSize(point_size)
    metrics = QFontMetrics(font)
    text_rect = QRect(10, 20, 200, metrics.height() + 10)
    chip = CellDelegate.chip_rect(text_rect, metrics)
    side = round(metrics.height() * 0.6)
    assert (chip.width(), chip.height()) == (side, side)
    assert chip.left() == text_rect.left() + 3
    assert abs(chip.center().y() - text_rect.center().y()) <= 1


def test_release_outside_the_button_emits_nothing(qtbot: Any) -> None:
    from PySide6.QtCore import QPoint

    from mcp_coder.hub.ui.delegate import CellDelegate

    action = _action("start", 10)
    view, model, delegate = _view(qtbot, action)
    index = model.index(0, COL["next_action"])
    option = _option(view, index)
    button = CellDelegate.button_rect(option, action.label)
    outside = QPoint(option.rect.left() + 2, button.center().y())
    assert not button.contains(outside)

    emitted: list[Any] = []
    delegate.inline_clicked.connect(lambda *args: emitted.append(args))
    delegate.editorEvent(_release_at(outside), model, option, index)
    assert not emitted
