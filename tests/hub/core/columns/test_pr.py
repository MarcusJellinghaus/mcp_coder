"""Tests for hub.core.columns.pr: the PR column render functions."""

from __future__ import annotations

import pytest

from mcp_coder.hub.core.assess.pr_cell import PR_CELL, PrCell, PrFlag
from mcp_coder.hub.core.columns.pr import PR_COLUMN
from mcp_coder.hub.core.model import CellMap, RowView
from tests.hub.builders import make_row

PR_URL = "https://github.com/owner/repo/pull/518"
CONFLICT = PrFlag("merge conflict", "GitHub mergeable_state: dirty")
CI_FAILING = PrFlag("CI failing", "3 CI runs on the head: failure")
MERGED = PrFlag("merged", "label status-99:merged")


def _row(cell: PrCell | None) -> RowView:
    values: dict[str, object] = {} if cell is None else {PR_CELL.name: cell}
    return make_row(cells=CellMap(values))


FULL = _row(
    PrCell(number=518, url=PR_URL, branch="518-fix", flags=(CONFLICT, CI_FAILING))
)
NUMBER_ONLY = _row(PrCell(number=518, url=PR_URL, branch="518-fix"))
NO_PR = _row(PrCell(branch="7-fix", flags=(CI_FAILING,)))
MERGED_ROW = _row(PrCell(flags=(MERGED,)))
NO_CELL = _row(None)
RUN_URL = "https://github.com/owner/repo/actions/runs/9"
WITH_RUN = _row(
    PrCell(
        number=518,
        url=PR_URL,
        branch="518-fix",
        flags=(CI_FAILING,),
        ci_run_url=RUN_URL,
        notes=(
            "alerts not checked: code scanning off or not accessible (HTTP 403)",
            "unchanged since 2026-03-04 05:06",
        ),
    )
)
NO_PR_WITH_RUN = _row(PrCell(branch="7-fix", flags=(CI_FAILING,), ci_run_url=RUN_URL))

ALL_ROWS = [FULL, NUMBER_ONLY, NO_PR, MERGED_ROW, NO_CELL]


@pytest.mark.parametrize(
    ("row", "expected"),
    [
        (FULL, "#518 · merge conflict, CI failing"),
        (NUMBER_ONLY, "#518"),
        (NO_PR, "CI failing"),
        (MERGED_ROW, "merged"),
        (NO_CELL, ""),
    ],
)
def test_text(row: RowView, expected: str) -> None:
    assert PR_COLUMN.text(row) == expected


@pytest.mark.parametrize(
    ("row", "expected"),
    [
        (
            FULL,
            f"{PR_URL}\nbranch: 518-fix\n"
            "merge conflict: GitHub mergeable_state: dirty\n"
            "CI failing: 3 CI runs on the head: failure",
        ),
        (NUMBER_ONLY, f"{PR_URL}\nbranch: 518-fix"),
        (NO_PR, "branch: 7-fix\nCI failing: 3 CI runs on the head: failure"),
        (MERGED_ROW, "merged: label status-99:merged"),
        (NO_CELL, None),
        (
            WITH_RUN,
            f"{PR_URL}\nbranch: 518-fix\nCI run: {RUN_URL}\n"
            "CI failing: 3 CI runs on the head: failure\n"
            "alerts not checked: code scanning off or not accessible (HTTP 403)\n"
            "unchanged since 2026-03-04 05:06",
        ),
        (
            NO_PR_WITH_RUN,
            f"branch: 7-fix\nCI run: {RUN_URL}\n"
            "CI failing: 3 CI runs on the head: failure",
        ),
    ],
)
def test_tooltip(row: RowView, expected: str | None) -> None:
    assert PR_COLUMN.tooltip(row) == expected


@pytest.mark.parametrize(
    ("row", "expected"),
    [(FULL, 518), (NUMBER_ONLY, 518), (NO_PR, 0), (MERGED_ROW, 0), (NO_CELL, 0)],
)
def test_sort_key(row: RowView, expected: int) -> None:
    assert PR_COLUMN.sort_key(row) == expected


@pytest.mark.parametrize(
    ("row", "expected"),
    [
        (FULL, "#518"),
        (NUMBER_ONLY, "#518"),
        (NO_PR, None),
        (MERGED_ROW, None),
        (NO_CELL, None),
    ],
)
def test_link_is_the_pr_number_without_flags(
    row: RowView, expected: str | None
) -> None:
    assert PR_COLUMN.link is not None
    assert PR_COLUMN.link(row) == expected


@pytest.mark.parametrize("row", ALL_ROWS)
def test_background_is_none_so_attention_tint_shows(row: RowView) -> None:
    assert PR_COLUMN.background(row) is None


def test_column_spec() -> None:
    assert PR_COLUMN.id == "pr"
    assert PR_COLUMN.header == "PR"
    assert PR_COLUMN.order == 44
    assert PR_COLUMN.width == 200
    assert PR_COLUMN.default_visible is True
    assert PR_COLUMN.parts == {"pr_health", "issue"}
    assert PR_COLUMN.double_click == ("open_pr",)
