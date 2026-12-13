"""Tests for hub.core.footer.filters: ``filters_active`` and ``hidden_by_show``."""

from __future__ import annotations

from mcp_coder.hub.core.footer.filters import (
    render_filters_active,
    render_hidden_by_show,
)
from mcp_coder.hub.core.model import Attention, FooterItem
from tests.hub.builders import make_snapshot


def test_no_filters_is_hidden() -> None:
    assert render_filters_active(make_snapshot()) is None
    assert render_filters_active(make_snapshot(column_filters={})) is None


def test_one_filter_is_singular() -> None:
    snapshot = make_snapshot(column_filters={"status": ("closed",)})
    assert render_filters_active(snapshot) == FooterItem(
        "1 filter active", "Filtered columns: status", Attention.NONE
    )


def test_two_filters_list_sorted_ids() -> None:
    snapshot = make_snapshot(column_filters={"repo": ("a",), "pr": ("", "draft")})
    assert render_filters_active(snapshot) == FooterItem(
        "2 filters active", "Filtered columns: pr, repo", Attention.NONE
    )


HIDDEN_TIP = (
    "Rows hidden by the Show buttons (Bot, Human, Unassigned); "
    "column filters not counted"
)


def test_nothing_hidden_by_show_is_hidden() -> None:
    assert render_hidden_by_show(make_snapshot()) is None
    assert render_hidden_by_show(make_snapshot(hidden_by_show=0)) is None


def test_one_row_hidden_by_show_is_singular() -> None:
    assert render_hidden_by_show(make_snapshot(hidden_by_show=1)) == FooterItem(
        "1 row hidden by Show", HIDDEN_TIP, Attention.NONE
    )


def test_two_rows_hidden_by_show_is_plural() -> None:
    assert render_hidden_by_show(make_snapshot(hidden_by_show=2)) == FooterItem(
        "2 rows hidden by Show", HIDDEN_TIP, Attention.NONE
    )
