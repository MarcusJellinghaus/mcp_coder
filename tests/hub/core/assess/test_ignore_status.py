"""Acceptance tests: an ``ignore_status`` label through the real contributors.

Uses the bundled ``labels.json``, where ``Overview`` and ``Epic`` carry
``"ignore_status": true``.
"""

from __future__ import annotations

from collections.abc import Sequence

from mcp_coder.hub.core.assess import CONTRIBUTORS
from mcp_coder.hub.core.assess.base import assess_row
from mcp_coder.hub.core.columns.basic import STATUS_COLUMN, TITLE_COLUMN
from mcp_coder.hub.core.filters import Filters, apply_filters
from mcp_coder.hub.core.labels import load_label_catalogue
from mcp_coder.hub.core.model import Attention, LinkIndex, RowView
from tests.hub.builders import DEFAULT_REPO, make_context, make_issue, make_row_facts

KEY = (DEFAULT_REPO, 1)
S01 = "status-01:created"
S10 = "status-10:pr-created"
S04 = "status-04:plan-review"
_NO_POSITION = float("-inf")


def _row(
    labels: Sequence[str],
    assignees: Sequence[str] = (),
    links: LinkIndex | None = None,
) -> RowView:
    facts = make_row_facts(make_issue(1, labels=labels, assignees=assignees))
    return assess_row(
        facts,
        make_context(labels=load_label_catalogue(), links=links or LinkIndex()),
        CONTRIBUTORS,
        selected_by=("active",),
        stale=frozenset(),
    )


def test_epic_status_label_is_ignored() -> None:
    row = _row(["Epic", S10])
    assert row.status is None
    assert row.category is None
    assert STATUS_COLUMN.text(row) == "Epic"
    assert STATUS_COLUMN.sort_key(row) == (0, 0, "", _NO_POSITION)
    assert STATUS_COLUMN.filter_values is not None
    assert tuple(STATUS_COLUMN.filter_values(row)) == ("Epic",)


def test_epic_survives_every_show_toggle_off() -> None:
    row = _row(["Epic", S10])
    filters = Filters(show_bot=False, show_human=False, show_unassigned=False)
    assert apply_filters([row], filters) == (row,)


def test_epic_with_two_status_labels_is_not_dark_red() -> None:
    row = _row(["Epic", S04, S10])
    assert row.attention < Attention.DARK_RED
    assert not any("status label" in reason for reason in row.attention_reasons)
    assert row.next_action != "fix status labels"


def test_first_ignore_status_label_in_labels_json_order() -> None:
    row = _row(["Epic", "Overview", S10])
    assert STATUS_COLUMN.text(row) == "Overview"


def test_epic_parent_with_open_sub_issues_has_no_action() -> None:
    links = LinkIndex(is_parent=frozenset({KEY}), progress={KEY: (2, 5)})
    row = _row(["Epic", S01], ["me"], links)
    assert STATUS_COLUMN.text(row) == "Epic"
    assert row.next_action == "—"
    assert row.priority[0] != 1
    assert row.attention is Attention.NONE
    assert TITLE_COLUMN.text(row).endswith("(2/5)")


def test_epic_parent_with_all_sub_issues_closed_says_close_the_epic() -> None:
    links = LinkIndex(is_parent=frozenset({KEY}), progress={KEY: (5, 5)})
    row = _row(["Epic", S01], ["me"], links)
    assert row.next_action == "close the epic"
    assert row.attention is Attention.YELLOW
    assert TITLE_COLUMN.text(row).endswith("(5/5)")


def test_non_epic_parent_keeps_its_status_and_shows_the_counter() -> None:
    links = LinkIndex(is_parent=frozenset({KEY}), progress={KEY: (1, 3)})
    row = _row([S04], ["me"], links)
    assert STATUS_COLUMN.text(row) == "04:plan-review"
    assert TITLE_COLUMN.text(row).endswith("(1/3)")


def test_parent_without_progress_shows_no_counter() -> None:
    links = LinkIndex(is_parent=frozenset({KEY}))
    row = _row(["Epic", S01], ["me"], links)
    assert TITLE_COLUMN.text(row) == row.title
