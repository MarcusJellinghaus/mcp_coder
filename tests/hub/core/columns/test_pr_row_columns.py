"""Tests for the columns on PR rows: ``#`` double-click, ``for #N`` tip, Author."""

from __future__ import annotations

import pytest

from mcp_coder.hub.core.columns import COLUMNS
from mcp_coder.hub.core.columns.author import AUTHOR_COLUMN
from mcp_coder.hub.core.columns.basic import ISSUE_COLUMN, TITLE_COLUMN
from mcp_coder.hub.core.model import CellMap, RowView
from mcp_coder.hub.core.pr_rows import FOR_ISSUES, PR_AUTHOR
from tests.hub.conftest import make_row


def _pr_row(**cells: object) -> RowView:
    return make_row(
        title="Bump deps",
        url="https://github.com/owner/repo/pull/7",
        kind="pr",
        cells=CellMap(cells),
    )


def test_issue_column_double_click_falls_back_to_open_pr() -> None:
    assert ISSUE_COLUMN.double_click == ("open_issue", "open_pr")


def test_title_tip_names_one_issue() -> None:
    row = _pr_row(**{FOR_ISSUES.name: (1631,)})
    assert TITLE_COLUMN.tooltip(row) == "Bump deps\nfor #1631"


def test_title_tip_names_two_issues() -> None:
    row = _pr_row(**{FOR_ISSUES.name: (1631, 1640)})
    tip = TITLE_COLUMN.tooltip(row)
    assert tip is not None
    assert "for #1631, #1640" in tip.splitlines()


@pytest.mark.parametrize("cells", [{}, {FOR_ISSUES.name: ()}])
def test_title_tip_without_issues_has_no_for_line(cells: dict[str, object]) -> None:
    assert TITLE_COLUMN.tooltip(_pr_row(**cells)) == "Bump deps"


def test_author_column_spec() -> None:
    assert AUTHOR_COLUMN.id == "author"
    assert AUTHOR_COLUMN.header == "Author"
    assert AUTHOR_COLUMN.order == 57
    assert AUTHOR_COLUMN.default_visible is False
    assert AUTHOR_COLUMN.parts == {"pr_health", "me"}
    assert AUTHOR_COLUMN in COLUMNS


def test_author_registered_after_assigned_to() -> None:
    ids = [column.id for column in COLUMNS]
    assert ids.index("author") == ids.index("assigned_to") + 1


@pytest.mark.parametrize("author", ["Alice", "me"])
def test_author_on_pr_row(author: str) -> None:
    row = _pr_row(**{PR_AUTHOR.name: author})
    assert AUTHOR_COLUMN.text(row) == author
    assert AUTHOR_COLUMN.tooltip(row) == author
    assert AUTHOR_COLUMN.sort_key(row) == author.casefold()
    assert AUTHOR_COLUMN.filter_values is not None
    assert tuple(AUTHOR_COLUMN.filter_values(row)) == (author,)


def test_author_empty_on_issue_row() -> None:
    row = make_row()
    assert AUTHOR_COLUMN.text(row) == ""
    assert AUTHOR_COLUMN.tooltip(row) is None
    assert AUTHOR_COLUMN.filter_values is not None
    assert tuple(AUTHOR_COLUMN.filter_values(row)) == ("",)
    assert AUTHOR_COLUMN.background(row) is None
