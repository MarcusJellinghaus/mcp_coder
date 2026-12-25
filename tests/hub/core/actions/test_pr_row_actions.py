"""Tests of which row actions apply to a PR row (``kind="pr"``)."""

from __future__ import annotations

import pytest

from mcp_coder.hub.core.actions.base import Action
from mcp_coder.hub.core.actions.favourites import ADD_FAVOURITE, REMOVE_FAVOURITE
from mcp_coder.hub.core.actions.issue_history import HISTORY
from mcp_coder.hub.core.actions.open_issue import OPEN_ISSUE
from mcp_coder.hub.core.actions.open_pr import OPEN_PR
from mcp_coder.hub.core.actions.refresh_issue import REFRESH_ISSUE, REFRESH_PR
from mcp_coder.hub.core.assess.pr_cell import PR_CELL, PrCell
from mcp_coder.hub.core.model import CellMap, RowView
from mcp_coder.hub.core.rows.favourites import LOCAL_FAVOURITES
from mcp_coder.hub.core.sources.pr_health import UNLINKED_PRS
from tests.hub.builders import DEFAULT_REPO, make_row, make_snapshot

PR_NUMBER = 518
PR_URL = f"https://github.com/{DEFAULT_REPO}/pull/{PR_NUMBER}"


def _pr_row(*selected_by: str) -> RowView:
    return make_row(
        key=(DEFAULT_REPO, PR_NUMBER),
        kind="pr",
        title="Bump dependency",
        url=PR_URL,
        selected_by=selected_by,
        cells=CellMap({PR_CELL.name: PrCell(number=PR_NUMBER, url=PR_URL)}),
    )


ISSUE_ONLY = [OPEN_ISSUE, REFRESH_ISSUE, HISTORY]


@pytest.mark.parametrize("action", ISSUE_ONLY, ids=lambda a: a.id)
def test_issue_only_action_skips_pr_row(action: Action) -> None:
    row = _pr_row(UNLINKED_PRS)
    snapshot = make_snapshot(rows=[row], issues={})
    assert action.applies(row, None, snapshot) is False


@pytest.mark.parametrize("action", ISSUE_ONLY, ids=lambda a: a.id)
def test_issue_only_action_applies_to_issue_row(action: Action) -> None:
    row = make_row()
    assert action.applies(row, None, make_snapshot(rows=[row])) is True


PR_ONLY = [REFRESH_PR]


@pytest.mark.parametrize("action", PR_ONLY, ids=lambda a: a.id)
def test_pr_only_action_applies_to_pr_row(action: Action) -> None:
    row = _pr_row(UNLINKED_PRS)
    snapshot = make_snapshot(rows=[row], issues={})
    assert action.applies(row, None, snapshot) is True


@pytest.mark.parametrize("action", PR_ONLY, ids=lambda a: a.id)
def test_pr_only_action_skips_issue_row(action: Action) -> None:
    row = make_row()
    assert action.applies(row, None, make_snapshot(rows=[row])) is False


def test_open_pr_applies_to_pr_row() -> None:
    row = _pr_row(UNLINKED_PRS)
    assert OPEN_PR.applies(row, None, make_snapshot(rows=[row], issues={})) is True


def test_add_favourite_applies_to_non_favourite_pr_row() -> None:
    row = _pr_row(UNLINKED_PRS)
    snapshot = make_snapshot(rows=[row], issues={})
    assert ADD_FAVOURITE.applies(row, None, snapshot) is True
    assert REMOVE_FAVOURITE.applies(row, None, snapshot) is False


@pytest.mark.parametrize(
    "selected_by", [(LOCAL_FAVOURITES,), (UNLINKED_PRS, LOCAL_FAVOURITES)]
)
def test_remove_favourite_applies_to_local_favourite_pr_row(
    selected_by: tuple[str, ...],
) -> None:
    row = _pr_row(*selected_by)
    snapshot = make_snapshot(rows=[row], issues={})
    assert ADD_FAVOURITE.applies(row, None, snapshot) is False
    assert REMOVE_FAVOURITE.applies(row, None, snapshot) is True
