"""Tests for hub.core.filters: the Show bot / human / unassigned truth table."""

from __future__ import annotations

import dataclasses
import itertools

import pytest

from mcp_coder.hub.core.columns.basic import REPO_COLUMN
from mcp_coder.hub.core.filters import (
    Filters,
    apply_filters,
    count_hidden_by_show,
    distinct_values,
)
from mcp_coder.hub.core.labels import Category, StatusInfo
from mcp_coder.hub.core.model import Assignment, Attention, RepoName
from mcp_coder.hub.core.settings import Settings
from tests.hub.builders import make_catalogue, make_row

CATALOGUE = make_catalogue()
STATUS_01 = CATALOGUE.status("status-01:created")
STATUS_02 = CATALOGUE.status("status-02:awaiting-planning")
STATUS_03 = CATALOGUE.status("status-03:planning")
STATUS_04 = CATALOGUE.status("status-04:plan-review")

BOT = "show_bot"
HUMAN = "show_human"
UNASSIGNED = "show_unassigned"
FAVOURITES = "show_favourites"

# The issue's truth table: (case id, status, category, assignment, filters the
# row needs). A row is shown when every filter it needs is on.
ROWS: list[
    tuple[str, StatusInfo | None, Category | None, Assignment, frozenset[str]]
] = [
    ("bot_pickup_assigned", STATUS_02, "bot_pickup", "me", frozenset({BOT})),
    ("bot_busy_assigned", STATUS_03, "bot_busy", "other", frozenset({BOT})),
    (
        "bot_pickup_unassigned",
        STATUS_02,
        "bot_pickup",
        "none",
        frozenset({BOT, UNASSIGNED}),
    ),
    (
        "bot_busy_unassigned",
        STATUS_03,
        "bot_busy",
        "none",
        frozenset({BOT, UNASSIGNED}),
    ),
    ("human_assigned", STATUS_04, "human_action", "other", frozenset({HUMAN})),
    (
        "human_unassigned",
        STATUS_04,
        "human_action",
        "none",
        frozenset({HUMAN, UNASSIGNED}),
    ),
    ("status_01_unassigned", STATUS_01, "human_action", "none", frozenset({HUMAN})),
    ("status_01_assigned", STATUS_01, "human_action", "me", frozenset({HUMAN})),
    ("no_category", None, None, "none", frozenset()),
    ("no_category_past_01", STATUS_04, None, "none", frozenset()),
]

FLAGS = list(itertools.product([True, False], repeat=3))


@pytest.mark.parametrize(
    ("status", "category", "assignment", "needs", "flags"),
    [(*row[1:], flags) for row in ROWS for flags in FLAGS],
    ids=[
        f"{row[0]}-bot={flags[0]}-human={flags[1]}-unassigned={flags[2]}"
        for row in ROWS
        for flags in FLAGS
    ],
)
def test_truth_table(
    status: StatusInfo | None,
    category: Category | None,
    assignment: Assignment,
    needs: frozenset[str],
    flags: tuple[bool, bool, bool],
) -> None:
    filters = Filters(*flags)
    row = make_row(status=status, category=category, assignment=assignment)
    shown = apply_filters([row], filters) == (row,)
    assert shown is all(filters.to_dict()[name] for name in needs)


@pytest.mark.parametrize(
    ("attention", "filters", "shown"),
    [
        (Attention.NONE, Filters(show_unassigned=False), False),
        (Attention.YELLOW, Filters(show_unassigned=False), False),
        (Attention.RED, Filters(show_unassigned=False), True),
        (Attention.DARK_RED, Filters(show_unassigned=False), True),
        (Attention.RED, Filters(show_human=False, show_unassigned=False), False),
    ],
    ids=["none", "yellow", "red", "dark_red", "red_show_human_off"],
)
def test_show_unassigned_never_hides_red_or_higher(
    attention: Attention, filters: Filters, shown: bool
) -> None:
    row = make_row(
        status=STATUS_04,
        category="human_action",
        assignment="none",
        attention=attention,
    )
    assert (apply_filters([row], filters) == (row,)) is shown


@pytest.mark.parametrize(
    ("status", "category", "assignment", "filters"),
    [
        (STATUS_02, "bot_pickup", "me", Filters(show_bot=False)),
        (STATUS_04, "human_action", "me", Filters(show_human=False)),
        (STATUS_04, "human_action", "none", Filters(show_unassigned=False)),
    ],
    ids=["bot_pickup", "human_action", "unassigned_past_01"],
)
def test_favourites_pass_every_show_toggle(
    status: StatusInfo | None,
    category: Category,
    assignment: Assignment,
    filters: Filters,
) -> None:
    favourite = make_row(
        status=status,
        category=category,
        assignment=assignment,
        selected_by=("active", "pinned"),
    )
    plain = make_row(status=status, category=category, assignment=assignment)
    assert apply_filters([favourite, plain], filters) == (favourite,)


@pytest.mark.parametrize(
    "selected_by",
    [("pinned",), ("starred",), ("pinned", "starred")],
)
def test_show_favourites_off_favourite_only_rows_follow_show_toggles(
    selected_by: tuple[str, ...],
) -> None:
    favourite = make_row(
        status=STATUS_04,
        category="human_action",
        assignment="me",
        selected_by=selected_by,
    )
    assert apply_filters([favourite], Filters(show_favourites=False)) == (favourite,)
    hidden = Filters(show_favourites=False, show_human=False)
    assert apply_filters([favourite], hidden) == ()


@pytest.mark.parametrize("favourite_selector", ["pinned", "starred"])
def test_show_favourites_off_other_favourite_rows_follow_show_toggles(
    favourite_selector: str,
) -> None:
    row = make_row(
        status=STATUS_02,
        category="bot_pickup",
        assignment="me",
        selected_by=("active", favourite_selector),
    )
    assert apply_filters([row], Filters(show_favourites=False)) == (row,)
    hidden = Filters(show_bot=False, show_favourites=False)
    assert apply_filters([row], hidden) == ()


def test_defaults_all_on() -> None:
    assert Filters() == Filters(
        show_bot=True, show_human=True, show_unassigned=True, show_favourites=True
    )
    assert Filters().to_dict() == {
        BOT: True,
        HUMAN: True,
        UNASSIGNED: True,
        FAVOURITES: True,
    }


def test_from_settings_defaults() -> None:
    assert Filters.from_settings(Settings({})) == Filters()


def test_from_settings_saved_values() -> None:
    saved = Settings({"filters": {BOT: False, UNASSIGNED: False, FAVOURITES: False}})
    assert Filters.from_settings(saved) == Filters(
        show_bot=False, show_human=True, show_unassigned=False, show_favourites=False
    )


def test_apply_filters_keeps_order() -> None:
    rows = [
        make_row(key=("owner/repo", 1), status=STATUS_02, category="bot_pickup"),
        make_row(key=("owner/repo", 2), status=STATUS_04, category="human_action"),
        make_row(key=("owner/repo", 3)),
    ]
    result = apply_filters(rows, Filters(show_bot=False))
    assert [row.key[1] for row in result] == [2, 3]
    assert apply_filters([], Filters()) == ()


def test_count_hidden_by_show_counts_human_and_unassigned() -> None:
    rows = [
        make_row(status=STATUS_04, category="human_action", assignment="me"),
        make_row(status=STATUS_02, category="bot_pickup", assignment="none"),
        make_row(
            status=STATUS_02,
            category="bot_pickup",
            assignment="none",
            attention=Attention.RED,
        ),
        make_row(status=STATUS_04, category=None, assignment="none"),
        make_row(status=STATUS_02, category="bot_pickup", assignment="me"),
    ]
    filters = Filters(show_human=False, show_unassigned=False)
    assert count_hidden_by_show(rows, filters) == 2
    assert count_hidden_by_show(rows, Filters()) == 0
    assert count_hidden_by_show([], filters) == 0


def test_count_hidden_by_show_favourite_follows_group_switch() -> None:
    favourite = make_row(
        status=STATUS_04,
        category="human_action",
        assignment="me",
        selected_by=("active", "pinned"),
    )
    hidden = Filters(show_human=False, show_favourites=False)
    assert count_hidden_by_show([favourite], hidden) == 1
    assert count_hidden_by_show([favourite], Filters(show_human=False)) == 0


def test_distinct_values_same_with_and_without_render() -> None:
    rendered = [
        make_row(key=("owner/repo", 1), repo_name=RepoName("a")),
        make_row(key=("owner/repo", 2), repo_name=RepoName("b")),
        make_row(key=("owner/repo", 3), repo_name=RepoName("a")),
    ]
    plain = [dataclasses.replace(row, render={}) for row in rendered]
    assert all(REPO_COLUMN.id in row.render for row in rendered)
    expected = {"a": 2, "b": 1}
    assert distinct_values(rendered, REPO_COLUMN) == expected
    assert distinct_values(plain, REPO_COLUMN) == expected


def test_distinct_values_reads_the_render_values() -> None:
    row = make_row(repo_name=RepoName("a"))
    stored = dataclasses.replace(row.render[REPO_COLUMN.id], filter_values=("x",))
    row = dataclasses.replace(row, render={REPO_COLUMN.id: stored})
    assert distinct_values([row], REPO_COLUMN) == {"x": 1}
