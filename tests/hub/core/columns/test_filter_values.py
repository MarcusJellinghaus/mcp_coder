"""Tests for ``ColumnSpec.filter_values`` of every registered column."""

from __future__ import annotations

from datetime import timedelta

import pytest

from mcp_coder.hub.core.assess.jenkins_cell import JENKINS_CELL, JenkinsCell
from mcp_coder.hub.core.assess.pr_cell import PR_CELL, PrCell, PrFlag
from mcp_coder.hub.core.columns import COLUMNS
from mcp_coder.hub.core.columns.basic import REPO_COLUMN, STATUS_COLUMN
from mcp_coder.hub.core.columns.jenkins import JENKINS_COLUMN
from mcp_coder.hub.core.columns.pr import PR_COLUMN
from mcp_coder.hub.core.model import Attention, CellMap, RowView
from tests.hub.builders import NOW, make_catalogue, make_row

_CATALOGUE = make_catalogue()
_PLANNING = _CATALOGUE.status("status-03:planning")
_TWO_LABELS = "2+ status labels: status-01:created, status-03:planning"

PR_URL = "https://github.com/owner/repo/pull/518"
CONFLICT = PrFlag("merge conflict", "GitHub mergeable_state: dirty")
MERGED = PrFlag("merged", "label status-99:merged")


def _values(spec_id: str, row: RowView) -> tuple[str, ...]:
    spec = next(spec for spec in COLUMNS if spec.id == spec_id)
    assert spec.filter_values is not None
    return tuple(spec.filter_values(row))


def _jenkins_cell(
    *, status: str = "success", waiting: bool = False, number: int = 412
) -> JenkinsCell:
    return JenkinsCell(
        number=number,
        status=status,
        url=f"https://jenkins/job/x/{number}/",
        waiting=waiting,
        running_minutes=0 if status == "running" else None,
        step="implement",
        start=NOW - timedelta(minutes=5),
        duration_ms=None if status == "running" else 300_000,
        label="repo - #5 - implement",
    )


def _jenkins_row(cell: JenkinsCell | None) -> RowView:
    values = {JENKINS_CELL.name: cell} if cell is not None else {}
    return make_row(cells=CellMap(values))


def _pr_row(cell: PrCell | None) -> RowView:
    values: dict[str, object] = {} if cell is None else {PR_CELL.name: cell}
    return make_row(cells=CellMap(values))


def test_filterable_columns() -> None:
    ids = {spec.id for spec in COLUMNS if spec.filter_values is not None}
    assert ids == {
        "repo",
        "status",
        "blocked_by",
        "pr",
        "jenkins",
        "session",
        "turn",
        "assigned_to",
        "author",
        "labels",
    }


def test_repo_values() -> None:
    assert REPO_COLUMN.filter_values is not None
    assert tuple(REPO_COLUMN.filter_values(make_row())) == ("repo",)


def test_status_values_name_without_prefix() -> None:
    assert STATUS_COLUMN.filter_values is not None
    row = make_row(status=_PLANNING)
    assert tuple(STATUS_COLUMN.filter_values(row)) == ("03:planning",)


def test_status_values_blank_without_status() -> None:
    assert _values("status", make_row(status=None)) == ("",)


def test_status_values_unknown_status() -> None:
    row = make_row(
        status=None, attention=Attention.DARK_RED, attention_reasons=(_TWO_LABELS,)
    )
    assert _values("status", row) == ("?",)


@pytest.mark.parametrize(
    ("cell", "expected"),
    [
        (None, ("",)),
        (_jenkins_cell(status="failure"), ("failure",)),
        (_jenkins_cell(), ("success",)),
        (_jenkins_cell(status="running"), ("running",)),
        (_jenkins_cell(status="running", waiting=True), ("running", "waiting")),
    ],
    ids=["none", "failure", "success", "running", "waiting"],
)
def test_jenkins_values(cell: JenkinsCell | None, expected: tuple[str, ...]) -> None:
    assert JENKINS_COLUMN.filter_values is not None
    values = tuple(JENKINS_COLUMN.filter_values(_jenkins_row(cell)))
    assert values == expected
    assert not any("#" in value for value in values)


@pytest.mark.parametrize(
    ("cell", "expected"),
    [
        (None, ("",)),
        (PrCell(number=518, url=PR_URL, branch="518-fix"), ("",)),
        (
            PrCell(number=518, url=PR_URL, flags=(CONFLICT, MERGED)),
            ("merge conflict", "merged"),
        ),
    ],
    ids=["no_cell", "number_only", "flags"],
)
def test_pr_values(cell: PrCell | None, expected: tuple[str, ...]) -> None:
    assert PR_COLUMN.filter_values is not None
    assert tuple(PR_COLUMN.filter_values(_pr_row(cell))) == expected


@pytest.mark.parametrize("spec_id", ["issue", "title", "next_action"])
def test_other_columns_have_no_filter(spec_id: str) -> None:
    spec = next(spec for spec in COLUMNS if spec.id == spec_id)
    assert spec.filter_values is None
