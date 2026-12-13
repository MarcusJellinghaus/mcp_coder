"""Tests for hub.core.groups walks over nested ``GroupNode`` trees."""

from __future__ import annotations

from typing import Any

from mcp_coder.hub.core.groups import (
    FAVOURITES_KEY,
    header_text,
    iter_rows,
    leaf,
    lift_favourites,
    with_header_attention,
)
from mcp_coder.hub.core.model import Attention, GroupNode, IssueKey, RowView
from tests.hub.builders import DEFAULT_REPO, make_row

TOP: IssueKey = (DEFAULT_REPO, 1)
FAV = ("active", "pinned")


def _row(number: int, *, favourite: bool = False, **overrides: Any) -> RowView:
    return make_row(
        key=(DEFAULT_REPO, number),
        title=f"Issue {number}",
        selected_by=FAV if favourite else ("active",),
        **overrides,
    )


def _node(row: RowView, *children: GroupNode) -> GroupNode:
    return GroupNode(
        key=row.key, label=row.title, row=row, children=list(children), summary=None
    )


def _label(key: IssueKey, *children: GroupNode) -> GroupNode:
    return GroupNode(
        key=key, label=f"#{key[1]}", row=None, children=list(children), summary=None
    )


def _numbers(rows: Any) -> list[int]:
    return [row.key[1] for row in rows]


def test_iter_rows_yields_descendants_pre_order_without_own_row() -> None:
    r1, r2, r3, r4, r5 = (_row(n) for n in range(1, 6))
    tree = _node(r1, _node(r2, leaf(r3), _node(r4, leaf(r5))), leaf(_row(6)))
    assert _numbers(iter_rows(tree)) == [2, 3, 4, 5, 6]


def test_iter_rows_skips_label_only_nodes() -> None:
    tree = _label(TOP, _label((DEFAULT_REPO, 2), leaf(_row(3))), leaf(_row(4)))
    assert _numbers(iter_rows(tree)) == [3, 4]


def test_iter_rows_of_leaf_is_empty() -> None:
    assert not list(iter_rows(leaf(_row(1))))


def test_lift_inner_parent_row_leaves_label_only_node_with_subtree() -> None:
    parent = _row(2, favourite=True)
    child_a, child_b = leaf(_row(3)), leaf(_row(4))
    inner = _node(parent, child_a, child_b)
    top = _row(1)
    lifted = lift_favourites([_node(top, inner)], [top, parent])
    assert [n.key for n in lifted] == [FAVOURITES_KEY, TOP]
    assert [c.row for c in lifted[0].children] == [parent]
    kept_inner = lifted[1].children[0]
    assert kept_inner.row is None
    assert kept_inner.key == inner.key
    assert kept_inner.label == inner.label
    assert kept_inner.children[0] is child_a
    assert kept_inner.children[1] is child_b


def test_lift_only_row_of_subtree_drops_emptied_nodes_up_the_chain() -> None:
    fav = _row(4, favourite=True)
    sibling = leaf(_row(5))
    chain = _label((DEFAULT_REPO, 2), _label((DEFAULT_REPO, 3), leaf(fav)))
    tree = _label(TOP, chain, sibling)
    lifted = lift_favourites([tree], [fav])
    assert [n.key for n in lifted] == [FAVOURITES_KEY, TOP]
    assert lifted[1].children == [sibling]
    assert lifted[1].children[0] is sibling


def test_lift_keeps_untouched_nodes_as_same_objects() -> None:
    untouched = _node(_row(2), leaf(_row(3)))
    fav = _row(5, favourite=True)
    touched = _node(_row(4), leaf(fav), leaf(_row(6)))
    tree = _label(TOP, untouched, touched)
    other = _node(_row(7), leaf(_row(8)))
    lifted = lift_favourites([tree, other], [fav])
    assert lifted[2] is other
    assert lifted[1] is not tree
    assert lifted[1].children[0] is untouched
    assert lifted[1].children[1] is not touched


def test_lifted_deep_row_sits_flat_in_pinned_and_starred() -> None:
    deep = _row(4, favourite=True)
    tree = _node(_row(1), _node(_row(2), _node(_row(3), leaf(deep))))
    lifted = lift_favourites([tree], [deep])
    group = lifted[0]
    assert group.key == FAVOURITES_KEY
    assert group.children == [leaf(deep)]
    assert not group.children[0].children


def test_header_attention_inner_nodes_take_all_descendant_rows() -> None:
    red = _row(4, attention=Attention.RED, attention_reasons=("failed",))
    yellow = _row(5, attention=Attention.YELLOW)
    inner = _node(_row(2), _node(_row(3), leaf(red)), leaf(yellow))
    out = with_header_attention([_label(TOP, inner)])
    top = out[0]
    assert top.attention == Attention.RED
    assert top.attention_lines == ("repo#4 Issue 4 — failed",)
    new_inner = top.children[0]
    assert new_inner.attention == Attention.RED
    assert new_inner.attention_lines == ("repo#4 Issue 4 — failed",)
    deepest = new_inner.children[0]
    assert deepest.attention == Attention.RED
    assert new_inner.children[1].attention == Attention.NONE


def test_header_attention_counts_inner_node_rows_for_outer_nodes() -> None:
    red_parent = _row(2, attention=Attention.DARK_RED)
    inner = _node(red_parent, leaf(_row(3)))
    top = with_header_attention([_label(TOP, inner)])[0]
    assert top.attention == Attention.DARK_RED
    assert top.attention_lines == ("repo#2 Issue 2",)
    assert top.children[0].attention == Attention.NONE


def test_header_attention_lines_follow_tree_order() -> None:
    first = _row(3, attention=Attention.RED)
    second = _row(4, attention=Attention.RED)
    third = _row(5, attention=Attention.RED)
    tree = _label(TOP, _node(_row(2), leaf(first), leaf(second)), leaf(third))
    top = with_header_attention([tree])[0]
    assert top.attention_lines == (
        "repo#3 Issue 3",
        "repo#4 Issue 4",
        "repo#5 Issue 5",
    )


def test_header_attention_ignores_context_rows_at_depth() -> None:
    context = _row(3, attention=Attention.DARK_RED, context=True)
    context_parent = _row(2, attention=Attention.RED, context=True)
    tree = _label(TOP, _node(context_parent, leaf(context)))
    top = with_header_attention([tree])[0]
    assert top.attention == Attention.NONE
    assert top.attention_lines == ()
    assert top.children[0].attention == Attention.NONE


def test_header_text_counts_descendant_rows() -> None:
    context = _row(5, context=True)
    tree = _label(
        TOP,
        _node(_row(2), leaf(_row(3)), _node(_row(4), leaf(context))),
        _label((DEFAULT_REPO, 6), leaf(_row(7))),
    )
    assert header_text(tree) == "#1 — 5"
