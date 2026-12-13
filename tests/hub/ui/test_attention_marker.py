"""The "!" marker: ``MARKER_ROLE`` data, and its painting and hover in ``CellDelegate``."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import pytest

from mcp_coder.hub.core.actions.base import Action, ActionContext
from mcp_coder.hub.core.columns import COLUMNS
from mcp_coder.hub.core.groups import attention_lines_text
from mcp_coder.hub.core.model import (
    Attention,
    GroupNode,
    HubSnapshot,
    RepoName,
    RowView,
)
from mcp_coder.hub.core.results import ActionResult
from tests.hub.builders import DEFAULT_REPO, make_row, make_snapshot

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")

ORDERED_COLUMNS = sorted(COLUMNS, key=lambda c: c.order)
COL = {c.id: i for i, c in enumerate(ORDERED_COLUMNS)}
CHILD_LINE = f"{DEFAULT_REPO}#5 Child — failed step"


def _row(number: int = 1, **overrides: Any) -> RowView:
    return make_row(
        key=(DEFAULT_REPO, number),
        title=f"Issue {number}",
        url=f"https://github.com/{DEFAULT_REPO}/issues/{number}",
        **overrides,
    )


def _model(*nodes: GroupNode, rows: tuple[RowView, ...] = ()) -> Any:
    from mcp_coder.hub.ui.tree_model import HubTreeModel

    model = HubTreeModel(ORDERED_COLUMNS)
    overrides: dict[str, Any] = {"groups": nodes} if nodes else {}
    model.apply_snapshot(make_snapshot(rows=rows, **overrides))
    return model


def _marker(model: Any, column: str = "next_action", row: int = 0) -> Any:
    from mcp_coder.hub.ui.tree_model import MARKER_ROLE

    return model.data(model.index(row, COL[column]), MARKER_ROLE)


def _header(
    row: RowView | None,
    children: list[RowView],
    attention: Attention,
    lines: tuple[str, ...],
) -> GroupNode:
    return GroupNode(
        key=(DEFAULT_REPO, 100),
        label="Epic",
        row=row,
        children=children,
        summary=None,
        attention=attention,
        attention_lines=lines,
    )


def test_dark_red_row_marks_next_action_only(qtmodeltester: Any) -> None:
    row = _row(
        attention=Attention.DARK_RED, attention_reasons=("untrusted PR author @x",)
    )
    model = _model(rows=(row,))
    qtmodeltester.check(model, force_py=True)

    assert _marker(model) == (Attention.DARK_RED, "Dark red\nuntrusted PR author @x")
    assert _marker(model, "title") is None


def test_plain_row_has_no_marker(qtmodeltester: Any) -> None:
    model = _model(rows=(_row(),))
    qtmodeltester.check(model, force_py=True)
    assert _marker(model) is None


def test_yellow_context_row_has_a_marker(qtmodeltester: Any) -> None:
    row = _row(attention=Attention.YELLOW, attention_reasons=("stale",), context=True)
    model = _model(rows=(row,))
    qtmodeltester.check(model, force_py=True)
    assert _marker(model) == (Attention.YELLOW, "Yellow\nstale")


def test_child_row_has_its_own_marker(qtmodeltester: Any) -> None:
    child = _row(5, attention=Attention.RED, attention_reasons=("failed step",))
    node = _header(None, [child], Attention.RED, (CHILD_LINE,))
    model = _model(node, rows=(child,))
    qtmodeltester.check(model, force_py=True)
    index = model.index(0, COL["next_action"], model.index(0, 0))

    from mcp_coder.hub.ui.tree_model import MARKER_ROLE

    assert model.data(index, MARKER_ROLE) == (Attention.RED, "Red\nfailed step")


def test_issue_headed_header_lists_own_reasons_then_red_children(
    qtmodeltester: Any,
) -> None:
    head = _row(1, attention=Attention.YELLOW, attention_reasons=("own reason",))
    child = _row(5, attention=Attention.RED, attention_reasons=("failed step",))
    node = _header(head, [child], Attention.RED, (CHILD_LINE,))
    model = _model(node, rows=(head, child))
    qtmodeltester.check(model, force_py=True)

    marker = _marker(model)
    assert marker == (Attention.RED, f"Red\nown reason\n{CHILD_LINE}")
    assert _marker(model, "title") is None


def test_issue_headed_header_with_only_a_yellow_child_has_no_marker(
    qtmodeltester: Any,
) -> None:
    head = _row(1)
    child = _row(5, attention=Attention.YELLOW)
    node = _header(head, [child], Attention.YELLOW, ())
    model = _model(node, rows=(head, child))
    qtmodeltester.check(model, force_py=True)
    assert _marker(model) is None


def test_label_only_header_with_a_red_child(qtmodeltester: Any) -> None:
    child = _row(5, attention=Attention.RED)
    node = _header(None, [child], Attention.RED, (CHILD_LINE,))
    model = _model(node, rows=(child,))
    qtmodeltester.check(model, force_py=True)

    assert _marker(model) == (node.attention, attention_lines_text(node))
    assert _marker(model) == (Attention.RED, CHILD_LINE)
    assert _marker(model, "title") is None


def test_label_only_header_with_only_a_yellow_child_has_no_marker(
    qtmodeltester: Any,
) -> None:
    child = _row(5, attention=Attention.YELLOW)
    node = _header(None, [child], Attention.YELLOW, ())
    model = _model(node, rows=(child,))
    qtmodeltester.check(model, force_py=True)
    assert _marker(model) is None


def test_marker_role_is_served() -> None:
    from mcp_coder.hub.ui.tree_model import _SERVED_ROLES, MARKER_ROLE

    assert MARKER_ROLE in _SERVED_ROLES


# ---------------------------------------------------------------- delegate

DARK_RED_TEXT = "Dark red\nuntrusted PR author @x"


def _noop(ctx: ActionContext, row: RowView | None) -> ActionResult:
    del ctx, row
    return ActionResult(ok=True)


def _always(row: RowView | None, repo: RepoName | None, snap: HubSnapshot) -> bool:
    del row, repo, snap
    return True


def _action(action_id: str = "start") -> Action:
    return Action(
        action_id,
        action_id.capitalize(),
        10,
        "row",
        applies=_always,
        run=_noop,
        inline=True,
    )


def _palette(dark: bool) -> Any:
    from PySide6.QtGui import QColor, QPalette

    palette = QPalette()
    window, text = ("#202020", "#f0f0f0") if dark else ("#f0f0f0", "#202020")
    for role in (QPalette.ColorRole.Window, QPalette.ColorRole.Base):
        palette.setColor(role, QColor(window))
    for role in (QPalette.ColorRole.WindowText, QPalette.ColorRole.Text):
        palette.setColor(role, QColor(text))
    return palette


def _marker_view(
    qtbot: Any, actions: Sequence[Action] = (), **overrides: Any
) -> tuple[Any, Any, Any]:
    """Return view, model and delegate: a dark-red row 1 and a plain row 2."""
    from PySide6.QtWidgets import QTreeView

    from mcp_coder.hub.ui.delegate import CellDelegate
    from mcp_coder.hub.ui.tree_model import HubTreeModel

    marked = _row(
        1,
        attention=Attention.DARK_RED,
        attention_reasons=("untrusted PR author @x",),
        **overrides,
    )
    model = HubTreeModel(ORDERED_COLUMNS, actions)
    model.apply_snapshot(make_snapshot(rows=(marked, _row(2, **overrides))))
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


def _tooltip_event(view: Any, point: Any) -> Any:
    from PySide6.QtCore import QEvent
    from PySide6.QtGui import QHelpEvent

    return QHelpEvent(QEvent.Type.ToolTip, point, view.viewport().mapToGlobal(point))


def _spy_tooltip(monkeypatch: pytest.MonkeyPatch) -> list[tuple[Any, ...]]:
    from mcp_coder.hub.ui import delegate as delegate_module

    calls: list[tuple[Any, ...]] = []

    class _Spy:
        @staticmethod
        def showText(*args: Any) -> None:  # pylint: disable=invalid-name
            calls.append(args)

    monkeypatch.setattr(delegate_module, "QToolTip", _Spy)
    return calls


def test_marker_rect_lies_at_the_start_of_the_next_action_cell(qtbot: Any) -> None:
    view, model, delegate = _marker_view(qtbot)
    index = model.index(0, COL["next_action"])
    rect = delegate._marker_rect(index)  # pylint: disable=protected-access
    assert rect is not None
    cell = view.visualRect(index)
    assert cell.contains(rect)
    assert 0 <= rect.left() - cell.left() <= 10
    assert 0 < rect.width() < cell.width()


def test_plain_row_and_title_have_no_marker_rect(qtbot: Any) -> None:
    _, model, delegate = _marker_view(qtbot)
    # pylint: disable=protected-access
    assert delegate._marker_rect(model.index(1, COL["next_action"])) is None
    assert delegate._marker_rect(model.index(0, COL["title"])) is None


def test_hover_over_the_marker_shows_its_text(
    qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = _spy_tooltip(monkeypatch)
    view, model, delegate = _marker_view(qtbot)
    index = model.index(0, COL["next_action"])
    rect = delegate._marker_rect(index)  # pylint: disable=protected-access
    assert rect is not None

    shown = delegate.helpEvent(
        _tooltip_event(view, rect.center()),
        view,
        _view_item_option(view, index),
        index,
    )
    assert shown is True
    assert [call[1] for call in calls] == [DARK_RED_TEXT]


def test_hover_over_the_rest_of_the_cell_does_not_show_the_marker_text(
    qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from PySide6.QtCore import QPoint

    calls = _spy_tooltip(monkeypatch)
    view, model, delegate = _marker_view(qtbot)
    index = model.index(0, COL["next_action"])
    cell = view.visualRect(index)
    point = QPoint(cell.left() + cell.width() * 3 // 4, cell.center().y())

    delegate.helpEvent(
        _tooltip_event(view, point), view, _view_item_option(view, index), index
    )
    assert all(DARK_RED_TEXT not in call for call in calls)


def _view_item_option(view: Any, index: Any) -> Any:
    from PySide6.QtWidgets import QStyleOptionViewItem

    option = QStyleOptionViewItem()
    option.initFrom(view)
    option.rect = view.visualRect(index)
    return option


@pytest.mark.parametrize("dark", [False, True])
@pytest.mark.parametrize("selected", [False, True])
@pytest.mark.parametrize("inline", [False, True])
def test_marker_cells_paint_without_error(
    qtbot: Any, dark: bool, selected: bool, inline: bool
) -> None:
    from PySide6.QtCore import QItemSelectionModel

    action = _action()
    if inline:
        view, model, _ = _marker_view(qtbot, [action], inline_action=action.id)
    else:
        view, model, _ = _marker_view(qtbot)
    view.setPalette(_palette(dark))
    if selected:
        view.selectionModel().select(
            model.index(0, 0),
            QItemSelectionModel.SelectionFlag.Select
            | QItemSelectionModel.SelectionFlag.Rows,
        )
    pixmap = view.viewport().grab()
    assert not pixmap.isNull()


@pytest.mark.parametrize("case", ["selected", "dark", "light"])
@pytest.mark.parametrize("level", [Attention.YELLOW, Attention.RED, Attention.DARK_RED])
def test_marker_colour(qapp: Any, case: str, level: Attention) -> None:
    from PySide6.QtGui import QColor, QPalette
    from PySide6.QtWidgets import QStyle, QStyleOptionViewItem

    from mcp_coder.hub.ui.delegate import _marker_colour
    from mcp_coder.hub.ui.tree_model import ATTENTION_LEVELS

    del qapp
    option = QStyleOptionViewItem()
    option.palette = _palette(case == "dark")
    state = QStyle.StateFlag.State_Enabled | QStyle.StateFlag.State_Active
    if case == "selected":
        state |= QStyle.StateFlag.State_Selected
    option.state = state

    colour = _marker_colour(option, level)
    if case == "selected":
        expected = option.palette.color(
            QPalette.ColorGroup.Normal, QPalette.ColorRole.HighlightedText
        )
    elif case == "dark":
        expected = QColor(ATTENTION_LEVELS[level].dark_marker)
    else:
        expected = QColor(ATTENTION_LEVELS[level].marker)
    assert colour == expected
