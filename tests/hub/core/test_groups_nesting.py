"""Tests for hub.core.groups walks over nested ``GroupNode`` trees."""

from __future__ import annotations

from typing import Any

from mcp_coder.hub.core.groups import (
    FAVOURITES_KEY,
    WorkGroupGrouper,
    header_text,
    iter_rows,
    leaf,
    lift_favourites,
    lift_label_groups,
    with_header_attention,
)
from mcp_coder.hub.core.model import (
    Attention,
    CellMap,
    GroupNode,
    IssueKey,
    LinkIndex,
    RowView,
    WorkOrder,
)
from mcp_coder.mcp_workspace_github import IssueData
from tests.hub.builders import DEFAULT_REPO, make_issue, make_linked_issue, make_row

TOP: IssueKey = (DEFAULT_REPO, 1)
FAV = ("active", "pinned")


def _row(
    number: int,
    *,
    favourite: bool = False,
    selected_by: tuple[str, ...] | None = None,
    **overrides: Any,
) -> RowView:
    if selected_by is None:
        selected_by = FAV if favourite else ("active",)
    return make_row(
        key=(DEFAULT_REPO, number),
        title=f"Issue {number}",
        selected_by=selected_by,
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


EPIC: IssueKey = (DEFAULT_REPO, 1)
SUB: IssueKey = (DEFAULT_REPO, 2)
BLOCKER: IssueKey = (DEFAULT_REPO, 6)
"""Epic 1 holds sub-epic 2 and task 5; sub-epic 2 holds tasks 3 and 4.

Issue 6 is in the group only through a blocked-by edge.
"""


def _key(number: int) -> IssueKey:
    return (DEFAULT_REPO, number)


def _links(**overrides: Any) -> LinkIndex:
    fields: dict[str, Any] = {
        "components": {_key(n): EPIC for n in range(1, 7)},
        "headers": {EPIC: EPIC},
        "epics": {EPIC: (SUB, _key(5)), SUB: (_key(3), _key(4))},
        "is_parent": frozenset({EPIC, SUB}),
        "progress": {EPIC: (0, 2), SUB: (1, 3)},
    }
    fields.update(overrides)
    return LinkIndex(**fields)


def _issues() -> dict[IssueKey, IssueData]:
    return {_key(n): make_issue(n) for n in range(1, 7)}


def _positions(**by_number: int) -> dict[IssueKey, WorkOrder]:
    return {
        _key(int(name[1:])): WorkOrder(position, 0, False, False)
        for name, position in by_number.items()
    }


def _shape(node: GroupNode) -> Any:
    """Return ``"N"`` for a row, ``"#N"`` label-only; a tuple with children when it has any."""
    name = f"{node.key[1]}" if node.row is not None else f"#{node.key[1]}"
    if not node.children:
        return name
    return (name, [_shape(child) for child in node.children])


def _group(
    rows: list[RowView],
    links: LinkIndex | None = None,
    issues: dict[IssueKey, IssueData] | None = None,
) -> list[GroupNode]:
    return WorkGroupGrouper().group(
        rows, links or _links(), _issues() if issues is None else issues
    )


def test_grouper_epic_sub_epic_tasks_give_three_levels() -> None:
    rows = [_row(n) for n in range(1, 7)]
    nodes = _group(rows)
    assert [_shape(node) for node in nodes] == [("1", [("2", ["3", "4"]), "5", "6"])]
    top = nodes[0]
    assert top.key == EPIC
    assert top.row is rows[0]
    assert top.label == "#1 Issue 1"
    assert top.summary == "(0/2)"
    sub = top.children[0]
    assert sub.key == SUB
    assert sub.row is rows[1]
    assert sub.label == "#2 Issue 2"
    assert sub.summary == "(1/3)"
    assert sub.children == [leaf(rows[2]), leaf(rows[3])]


def test_grouper_blocked_by_member_sits_at_top_level_under_header() -> None:
    rows = [_row(6), _row(1), _row(3)]
    nodes = _group(rows)
    assert [_shape(node) for node in nodes] == [("1", ["6", ("#2", ["3"])])]


def test_grouper_orders_lower_work_order_position_first() -> None:
    rows = [_row(n) for n in range(1, 7)]
    links = _links(work_order=_positions(n3=3, n4=1, n5=2))
    assert [_shape(node) for node in _group(rows, links)] == [
        ("1", [("2", ["4", "3"]), "5", "6"])
    ]


def test_grouper_parent_ranks_by_best_shown_descendant() -> None:
    rows = [_row(n) for n in (1, 5, 2, 3, 4)]
    links = _links(work_order=_positions(n3=1, n5=2))
    assert [_shape(node) for node in _group(rows, links)] == [
        ("1", [("2", ["3", "4"]), "5"])
    ]


def test_grouper_position_counts_only_shown_rows() -> None:
    rows = [_row(n) for n in (1, 2, 4, 5, 6)]
    links = _links(work_order=_positions(n3=1, n5=2))
    assert [_shape(node) for node in _group(rows, links)] == [
        ("1", ["5", ("2", ["4"]), "6"])
    ]


def test_grouper_nodes_without_position_follow_by_priority() -> None:
    rows = [_row(n) for n in (1, 6, 4, 3, 2, 5)]
    links = _links(work_order=_positions(n5=1))
    assert [_shape(node) for node in _group(rows, links)] == [
        ("1", ["5", "6", ("2", ["4", "3"])])
    ]


def test_grouper_parent_not_a_row_gives_label_only_node_in_place() -> None:
    rows = [_row(n) for n in (1, 3, 4, 5)]
    nodes = _group(rows)
    assert [_shape(node) for node in nodes] == [("1", [("#2", ["3", "4"]), "5"])]
    inner = nodes[0].children[0]
    assert inner.row is None
    assert inner.label == "#2 Issue 2"
    assert inner.summary == "(1/3)"


def test_grouper_non_row_parent_without_rows_below_gives_no_node() -> None:
    rows = [_row(1), _row(5)]
    assert [_shape(node) for node in _group(rows)] == [("1", ["5"])]


def test_grouper_parent_in_unshown_repo_leaves_children_at_top_level() -> None:
    hidden: IssueKey = ("owner/hidden", 9)
    first, second = _key(3), _key(4)
    links = LinkIndex(components={first: first, second: first}, headers={first: None})
    issues = {
        first: make_linked_issue(DEFAULT_REPO, 3, parent=hidden)[1],
        second: make_linked_issue(DEFAULT_REPO, 4, parent=hidden)[1],
    }
    rows = [_row(3), _row(4)]
    nodes = WorkGroupGrouper().group(rows, links, issues)
    assert [_shape(node) for node in nodes] == [("#3", ["3", "4"])]
    assert nodes[0].label == "linked issues"


def test_grouper_header_not_a_row_gives_label_only_group_node() -> None:
    rows = [_row(n) for n in range(2, 7)]
    nodes = _group(rows)
    assert [_shape(node) for node in nodes] == [("#1", [("2", ["3", "4"]), "5", "6"])]
    assert nodes[0].label == "#1 Issue 1"
    assert nodes[0].summary == "(0/2)"


def test_grouper_child_under_two_parents_follows_parent_field() -> None:
    task = _key(3)
    links = _links(epics={EPIC: (SUB, _key(5), task), SUB: (task, _key(4))})
    issues = {**_issues(), task: make_linked_issue(DEFAULT_REPO, 3, parent=EPIC)[1]}
    rows = [_row(n) for n in range(1, 7)]
    nodes = WorkGroupGrouper().group(rows, links, issues)
    assert [_shape(node) for node in nodes] == [("1", [("2", ["4"]), "3", "5", "6"])]


def test_grouper_lone_row_stays_a_leaf() -> None:
    outside = _row(99)
    nodes = _group([outside])
    assert nodes == [leaf(outside)]


def test_favourite_lift_of_inner_parent_keeps_label_only_subtree() -> None:
    sub = _row(2, favourite=True)
    rows = [_row(1), sub, *(_row(n) for n in range(3, 7))]
    lifted = lift_favourites(_group(rows), rows)
    assert [_shape(node) for node in lifted] == [
        ("#0", ["2"]),
        ("1", [("#2", ["3", "4"]), "5", "6"]),
    ]
    assert lifted[0].key == FAVOURITES_KEY
    assert lifted[0].children == [leaf(sub)]


def test_label_lift_of_inner_parent_keeps_label_only_subtree() -> None:
    sub = make_row(
        key=SUB,
        title="Issue 2",
        selected_by=("extra_labels",),
        cells=CellMap({"labels": ("bug",)}),
    )
    rows = [_row(1), sub, *(_row(n) for n in range(3, 7))]
    lifted = lift_label_groups(_group(rows), rows, ["bug"], favourites_lifted=True)
    assert [node.key for node in lifted] == [("label:bug", 0), EPIC]
    assert lifted[0].children == [leaf(sub)]
    assert _shape(lifted[1]) == ("1", [("#2", ["3", "4"]), "5", "6"])


def test_header_attention_after_grouper_reaches_inner_label_only_node() -> None:
    red = _row(3, attention=Attention.RED, attention_reasons=("failed",))
    rows = [_row(1), red, _row(4), _row(5)]
    top = with_header_attention(_group(rows))[0]
    inner = top.children[0]
    assert inner.row is None
    assert inner.attention == Attention.RED
    assert inner.attention_lines == ("repo#3 Issue 3 — failed",)
    assert top.attention == Attention.RED


def _kept(number: int) -> RowView:
    """Return the kept merged row of closed issue ``number``."""
    return _row(number, context=True, selected_by=("kept_merged",))


def _with_closed(*numbers: int) -> dict[IssueKey, IssueData]:
    """Return ``_issues()`` plus the closed issues ``numbers``."""
    return {**_issues(), **{_key(n): make_issue(n, state="closed") for n in numbers}}


def test_grouper_closed_row_nests_under_open_parent_last() -> None:
    links = _links(
        epics={EPIC: (SUB, _key(5), _key(7)), SUB: (_key(3), _key(4))},
        closed_groups={_key(7): EPIC},
        work_order=_positions(n5=1),
    )
    rows = [_row(1), _row(5), _kept(7)]
    nodes = _group(rows, links, _with_closed(7))
    assert [_shape(node) for node in nodes] == [("1", ["5", "7"])]


def test_grouper_closed_row_nests_under_open_sub_epic_last() -> None:
    links = _links(
        epics={EPIC: (SUB, _key(5)), SUB: (_key(3), _key(4), _key(7))},
        closed_groups={_key(7): EPIC},
        work_order=_positions(n3=1),
    )
    rows = [_row(1), _row(2), _row(3), _kept(7)]
    nodes = _group(rows, links, _with_closed(7))
    assert [_shape(node) for node in nodes] == [("1", [("2", ["3", "7"])])]


def test_grouper_closed_blocked_by_member_sits_at_top_level() -> None:
    links = _links(closed_groups={_key(8): EPIC})
    rows = [_row(1), _row(5), _kept(8)]
    nodes = _group(rows, links, _with_closed(8))
    assert [_shape(node) for node in nodes] == [("1", ["5", "8"])]


def test_grouper_closed_epic_not_a_row_gives_label_only_group() -> None:
    epic = _key(10)
    links = _links(closed_groups={epic: epic, _key(11): epic, _key(12): epic})
    rows = [_kept(11), _kept(12)]
    nodes = _group(rows, links, _with_closed(10, 11, 12))
    assert [_shape(node) for node in nodes] == [("#10", ["11", "12"])]
    assert nodes[0].key == epic
    assert nodes[0].label == "#10 Issue 10"
    assert nodes[0].summary is None


def test_grouper_closed_epic_row_heads_its_group() -> None:
    epic = _key(10)
    links = _links(closed_groups={epic: epic, _key(11): epic, _key(12): epic})
    rows = [_kept(10), _kept(11), _kept(12)]
    nodes = _group(rows, links, _with_closed(10, 11, 12))
    assert [_shape(node) for node in nodes] == [("10", ["11", "12"])]
    assert nodes[0].key == epic
    assert nodes[0].label == "#10 Issue 10"


def test_grouper_closed_session_row_sits_in_its_group() -> None:
    links = _links(
        epics={EPIC: (SUB, _key(5), _key(7)), SUB: (_key(3), _key(4))},
        closed_groups={_key(7): EPIC},
    )
    session = _row(7, attention=Attention.RED)
    rows = [_row(1), session, _row(5)]
    nodes = _group(rows, links, _with_closed(7))
    assert len(nodes) == 1
    assert nodes[0].key == EPIC
    assert session in [child.row for child in nodes[0].children]


def test_grouper_closed_row_without_link_stays_a_leaf() -> None:
    closed = _kept(13)
    links = _links(closed_groups={_key(13): _key(13)})
    assert _group([closed], links, _with_closed(13)) == [leaf(closed)]
