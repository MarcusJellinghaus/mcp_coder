"""HubTreeModel ``MARKER_ROLE``: the "!" level and hover text of Next Action cells."""

from __future__ import annotations

from typing import Any

import pytest

from mcp_coder.hub.core.columns import COLUMNS
from mcp_coder.hub.core.groups import attention_lines_text
from mcp_coder.hub.core.model import Attention, GroupNode, RowView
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
