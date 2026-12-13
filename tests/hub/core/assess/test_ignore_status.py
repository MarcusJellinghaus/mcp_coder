"""Acceptance tests: an ``ignore_status`` label through the real contributors.

Uses the bundled ``labels.json``, where ``Overview`` and ``Epic`` carry
``"ignore_status": true``.
"""

from __future__ import annotations

from collections.abc import Sequence

from mcp_coder.hub.core.assess import CONTRIBUTORS
from mcp_coder.hub.core.assess.base import assess_row
from mcp_coder.hub.core.columns.basic import STATUS_COLUMN
from mcp_coder.hub.core.filters import Filters, apply_filters
from mcp_coder.hub.core.labels import load_label_catalogue
from mcp_coder.hub.core.model import Attention, RowView
from tests.hub.builders import make_context, make_issue, make_row_facts

S10 = "status-10:pr-created"
S04 = "status-04:plan-review"
_NO_POSITION = float("-inf")


def _row(labels: Sequence[str], assignees: Sequence[str] = ()) -> RowView:
    facts = make_row_facts(make_issue(1, labels=labels, assignees=assignees))
    return assess_row(
        facts,
        make_context(labels=load_label_catalogue()),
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
