"""Tests for hub.core.groups: the flat grouper."""

from __future__ import annotations

from mcp_coder.hub.core.groups import GROUPER, FlatGrouper
from mcp_coder.hub.core.model import LinkIndex
from tests.hub.conftest import make_row


def test_flat_grouper_one_node_per_row_in_order() -> None:
    rows = [
        make_row(key=("owner/repo", 7), title="Seven"),
        make_row(key=("owner/other", 2), title="Two"),
    ]
    nodes = FlatGrouper().group(rows, LinkIndex(), {})
    assert [node.key for node in nodes] == [("owner/repo", 7), ("owner/other", 2)]
    assert [node.label for node in nodes] == ["Seven", "Two"]
    assert [node.row for node in nodes] == rows
    assert all(node.children == [] for node in nodes)
    assert all(node.summary is None for node in nodes)


def test_flat_grouper_empty() -> None:
    assert not FlatGrouper().group([], LinkIndex(), {})


def test_registered_grouper_is_flat() -> None:
    assert isinstance(GROUPER, FlatGrouper)
