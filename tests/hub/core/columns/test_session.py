"""Tests for hub.core.columns.session: ``SESSION_COLUMN``."""

from __future__ import annotations

from dataclasses import replace

from mcp_coder.hub.core.actions.sessions import (
    OPEN_SESSION,
    REOPEN_SESSION,
    SHOW_SESSION,
)
from mcp_coder.hub.core.assess.interactive_session import SESSION_CELL, SessionCell
from mcp_coder.hub.core.columns.session import SESSION_COLUMN
from mcp_coder.hub.core.model import CellMap, RowView
from mcp_coder.hub.core.sources.sessions import SESSIONS
from tests.hub.builders import make_row

LINES = ("Folder: C:/w/repo_1", "Git: Clean", "VS Code: closed")


def _cell(
    text: str = "closed",
    lines: tuple[str, ...] = LINES,
    refusal: str | None = None,
) -> SessionCell:
    return SessionCell(
        folder="C:/w/repo_1",
        git="Clean",
        active=False,
        to_be_deleted=False,
        session_count=1,
        kind=None,
        no_launch=False,
        capacity=None,
        open_mode=None,
        can_delete=True,
        text=text,
        lines=lines,
        refusal=refusal,
    )


def _row(cell: SessionCell | None) -> RowView:
    values = {SESSION_CELL.name: cell} if cell is not None else {}
    return make_row(cells=CellMap(values))


def test_spec() -> None:
    assert SESSION_COLUMN.id == "session"
    assert SESSION_COLUMN.header == "Session"
    assert SESSION_COLUMN.order == 47
    assert SESSION_COLUMN.default_visible is True
    assert SESSION_COLUMN.parts == {SESSIONS.name}
    assert SESSION_COLUMN.double_click == (SHOW_SESSION.id, REOPEN_SESSION.id)
    assert OPEN_SESSION.id not in SESSION_COLUMN.double_click


def test_text_and_sort_key() -> None:
    row = _row(_cell("▶ open"))
    assert SESSION_COLUMN.text(row) == "▶ open"
    assert SESSION_COLUMN.sort_key(row) == "▶ open"
    assert SESSION_COLUMN.background(row) is None


def test_no_cell() -> None:
    row = _row(None)
    assert SESSION_COLUMN.text(row) == ""
    assert SESSION_COLUMN.tooltip(row) is None
    assert SESSION_COLUMN.refusal is not None
    assert SESSION_COLUMN.refusal(row) is None
    assert SESSION_COLUMN.filter_values is not None
    assert tuple(SESSION_COLUMN.filter_values(row)) == ("",)


def test_tooltip_lines() -> None:
    assert SESSION_COLUMN.tooltip(_row(_cell())) == "\n".join(LINES)


def test_tooltip_adds_the_refusal() -> None:
    row = _row(_cell(refusal="issue closed"))
    assert SESSION_COLUMN.tooltip(row) == "\n".join(
        [*LINES, "Not reopenable: issue closed"]
    )


def test_tooltip_adds_decision_lines_before_the_refusal() -> None:
    cell = replace(
        _cell(refusal="issue closed"),
        decision_lines=("Decision: delete — issue closed", "rule"),
    )
    assert SESSION_COLUMN.tooltip(_row(cell)) == "\n".join(
        [
            *LINES,
            "Decision: delete — issue closed",
            "rule",
            "Not reopenable: issue closed",
        ]
    )


def test_tooltip_empty_cell() -> None:
    assert SESSION_COLUMN.tooltip(_row(_cell("", ()))) is None


def test_refusal() -> None:
    assert SESSION_COLUMN.refusal is not None
    assert SESSION_COLUMN.refusal(_row(_cell(refusal="folder missing"))) == (
        "folder missing"
    )
    assert SESSION_COLUMN.refusal(_row(_cell())) is None


def test_filter_values_are_the_text() -> None:
    assert SESSION_COLUMN.filter_values is not None
    assert tuple(SESSION_COLUMN.filter_values(_row(_cell("dirty")))) == ("dirty",)
    assert tuple(SESSION_COLUMN.filter_values(_row(_cell("", ())))) == ("",)
