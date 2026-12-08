"""Tests for hub.core.footer.filters: the ``filters_active`` segment."""

from __future__ import annotations

from mcp_coder.hub.core.footer.filters import render_filters_active
from mcp_coder.hub.core.model import Attention, FooterItem
from tests.hub.conftest import make_snapshot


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
