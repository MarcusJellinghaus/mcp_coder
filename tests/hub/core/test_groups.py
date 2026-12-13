"""Tests for hub.core.groups: the groupers and the Pinned & starred lift."""

from __future__ import annotations

from typing import Any

import pytest

from mcp_coder.hub.core.groups import (
    ATTENTION_LINES_MAX,
    FAVOURITES_KEY,
    FAVOURITES_LABEL,
    GROUPER,
    PR_GROUP_KEY,
    PR_GROUP_LABEL,
    FlatGrouper,
    WorkGroupGrouper,
    append_pr_group,
    attention_lines_text,
    header_text,
    header_tooltip,
    is_pinned_group,
    leaf,
    lift_favourites,
    lift_label_groups,
    with_header_attention,
)
from mcp_coder.hub.core.model import (
    Attention,
    CellMap,
    GroupKey,
    GroupNode,
    IssueKey,
    LinkIndex,
    RowView,
)
from tests.hub.builders import DEFAULT_REPO, make_issue, make_row

EPIC: IssueKey = (DEFAULT_REPO, 10)
CHILD_A: IssueKey = (DEFAULT_REPO, 11)
CHILD_B: IssueKey = (DEFAULT_REPO, 12)


def _row(key: IssueKey) -> RowView:
    return make_row(key=key, title=f"Issue {key[1]}")


def _rows(node: GroupNode) -> list[RowView | None]:
    """Return the rows of ``node``'s children (``None`` for a label-only child)."""
    return [child.row for child in node.children]


def _epic_links() -> LinkIndex:
    """Epic 10 with children 11 and 12, one of three children done."""
    return LinkIndex(
        components={EPIC: EPIC, CHILD_A: EPIC, CHILD_B: EPIC},
        headers={EPIC: EPIC},
        epics={EPIC: (CHILD_A, CHILD_B)},
        is_parent=frozenset({EPIC}),
        progress={EPIC: (1, 3)},
    )


FAV = ("pinned",)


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


def test_registered_grouper_is_work_group() -> None:
    assert isinstance(GROUPER, WorkGroupGrouper)


def test_work_group_epic_row_heads_its_children() -> None:
    rows = [_row(CHILD_B), _row(EPIC), _row(CHILD_A)]
    issues = {EPIC: make_issue(10, title="The epic")}
    nodes = WorkGroupGrouper().group(rows, _epic_links(), issues)
    assert len(nodes) == 1
    node = nodes[0]
    assert node.key == EPIC
    assert node.row is rows[1]
    assert node.label == "#10 The epic"
    assert _rows(node) == [rows[0], rows[2]]
    assert node.summary == "(1/3)"


def test_work_group_header_not_a_row_gives_label_only_node() -> None:
    rows = [_row(CHILD_A), _row(CHILD_B)]
    issues = {EPIC: make_issue(10, title="The epic")}
    nodes = WorkGroupGrouper().group(rows, _epic_links(), issues)
    assert len(nodes) == 1
    node = nodes[0]
    assert node.key == EPIC
    assert node.row is None
    assert node.label == "#10 The epic"
    assert _rows(node) == rows
    assert node.summary == "(1/3)"


def test_work_group_header_not_cached_labels_by_number() -> None:
    rows = [_row(CHILD_A), _row(CHILD_B)]
    nodes = WorkGroupGrouper().group(rows, _epic_links(), {})
    assert nodes[0].label == "#10"
    assert nodes[0].row is None


def test_work_group_no_header_gives_linked_issues_label() -> None:
    first: IssueKey = (DEFAULT_REPO, 3)
    second: IssueKey = (DEFAULT_REPO, 4)
    links = LinkIndex(
        components={first: first, second: first},
        headers={first: None},
    )
    rows = [_row(second), _row(first)]
    nodes = WorkGroupGrouper().group(rows, links, {})
    assert len(nodes) == 1
    node = nodes[0]
    assert node.key == first
    assert node.row is None
    assert node.label == "linked issues"
    assert _rows(node) == rows
    assert node.summary is None


def test_work_group_header_child_keeps_group_key() -> None:
    blocker: IssueKey = (DEFAULT_REPO, 5)
    header: IssueKey = (DEFAULT_REPO, 9)
    group_key: GroupKey = blocker
    links = LinkIndex(
        components={blocker: group_key, header: group_key},
        headers={group_key: header},
    )
    rows = [_row(blocker), _row(header)]
    nodes = WorkGroupGrouper().group(rows, links, {})
    assert len(nodes) == 1
    node = nodes[0]
    assert node.key == group_key
    assert node.row is not None
    assert node.row.key == header
    assert _rows(node) == [rows[0]]


def test_work_group_order_follows_best_member() -> None:
    other: IssueKey = (DEFAULT_REPO, 20)
    other_child: IssueKey = (DEFAULT_REPO, 21)
    links = LinkIndex(
        components={
            EPIC: EPIC,
            CHILD_A: EPIC,
            CHILD_B: EPIC,
            other: other,
            other_child: other,
        },
        headers={EPIC: EPIC, other: other},
    )
    rows = [_row(other_child), _row(CHILD_A), _row(other), _row(EPIC)]
    nodes = WorkGroupGrouper().group(rows, links, {})
    assert [node.key for node in nodes] == [other, EPIC]
    assert nodes[0].row is rows[2]
    assert _rows(nodes[0]) == [rows[0]]
    assert nodes[1].row is rows[3]
    assert _rows(nodes[1]) == [rows[1]]


def test_work_group_standalone_rows_are_plain_nodes() -> None:
    first: IssueKey = (DEFAULT_REPO, 1)
    second: IssueKey = (DEFAULT_REPO, 2)
    outside: IssueKey = (DEFAULT_REPO, 99)
    links = LinkIndex(
        components={first: first, second: second},
        headers={first: first, second: second},
    )
    rows = [_row(second), _row(outside), _row(first)]
    nodes = WorkGroupGrouper().group(rows, links, {})
    assert [node.key for node in nodes] == [second, outside, first]
    assert [node.row for node in nodes] == rows
    assert [node.label for node in nodes] == ["Issue 2", "Issue 99", "Issue 1"]
    assert all(node.children == [] for node in nodes)
    assert all(node.summary is None for node in nodes)


def test_work_group_filtered_member_leaves_the_rest() -> None:
    rows = [_row(EPIC), _row(CHILD_B)]
    nodes = WorkGroupGrouper().group(rows, _epic_links(), {})
    assert len(nodes) == 1
    assert nodes[0].row is rows[0]
    assert _rows(nodes[0]) == [rows[1]]


def test_work_group_all_members_filtered_gives_no_node() -> None:
    standalone: IssueKey = (DEFAULT_REPO, 1)
    links = LinkIndex(
        components={**_epic_links().components, standalone: standalone},
        headers={EPIC: EPIC, standalone: standalone},
    )
    rows = [_row(standalone)]
    nodes = WorkGroupGrouper().group(rows, links, {})
    assert [node.key for node in nodes] == [standalone]


def test_work_group_lone_epic_keeps_its_summary() -> None:
    rows = [_row(EPIC)]
    nodes = WorkGroupGrouper().group(rows, _epic_links(), {})
    assert len(nodes) == 1
    assert nodes[0].row is rows[0]
    assert nodes[0].children == []
    assert nodes[0].summary == "(1/3)"


def test_work_group_empty() -> None:
    assert not WorkGroupGrouper().group([], LinkIndex(), {})


def _lift_row(number: int, *, favourite: bool = False, **overrides: Any) -> RowView:
    selected_by = ("active", "pinned") if favourite else ("active",)
    return make_row(
        key=("owner/repo", number),
        title=f"Issue {number}",
        selected_by=selected_by,
        **overrides,
    )


def _node(row: RowView, *children: RowView) -> GroupNode:
    return GroupNode(
        key=row.key,
        label=row.title,
        row=row,
        children=[leaf(child) for child in children],
        summary=None,
    )


def test_lift_without_favourite_returns_nodes_unchanged() -> None:
    rows = [_lift_row(1), _lift_row(2)]
    nodes = FlatGrouper().group(rows, LinkIndex(), {})
    lifted = lift_favourites(nodes, rows)
    assert all(a is b for a, b in zip(lifted, nodes, strict=True))


def test_lift_flat_grouper_moves_favourite_into_first_group() -> None:
    fav = make_row(key=("owner/repo", 2), title="Issue 2", selected_by=FAV)
    rows = [_lift_row(1), fav, _lift_row(3)]
    lifted = lift_favourites(FlatGrouper().group(rows, LinkIndex(), {}), rows)
    assert [node.key for node in lifted] == [
        FAVOURITES_KEY,
        ("owner/repo", 1),
        ("owner/repo", 3),
    ]
    group = lifted[0]
    assert group.label == FAVOURITES_LABEL == "Pinned & starred"
    assert group.row is None
    assert _rows(group) == [fav]
    assert group.summary is None


def test_lift_favourite_header_with_other_child_keeps_label_only_header() -> None:
    header = _lift_row(1, favourite=True)
    child = _lift_row(2)
    rows = [header, child]
    node = _node(header, child)
    lifted = lift_favourites([node], rows)
    assert [n.key for n in lifted] == [FAVOURITES_KEY, header.key]
    assert _rows(lifted[0]) == [header]
    kept = lifted[1]
    assert kept.row is None
    assert kept.key == node.key
    assert kept.label == node.label
    assert _rows(kept) == [child]


def test_lift_favourite_epic_head_leaves_header_with_its_counter() -> None:
    epic = make_row(key=EPIC, title="Issue 10", selected_by=FAV)
    child_a, child_b = _row(CHILD_A), _row(CHILD_B)
    rows = [epic, child_a, child_b]
    issues = {EPIC: make_issue(10)}
    nodes = WorkGroupGrouper().group(rows, _epic_links(), issues)
    lifted = lift_favourites(nodes, rows)
    assert [n.key for n in lifted] == [FAVOURITES_KEY, EPIC]
    kept = lifted[1]
    assert kept.row is None
    assert _rows(kept) == [child_a, child_b]
    assert kept.summary == "(1/3)"
    assert header_text(kept).startswith("#10 Issue 10 (1/3)")


def test_lift_drops_node_whose_header_and_children_are_all_favourites() -> None:
    header = _lift_row(1, favourite=True)
    child = _lift_row(2, favourite=True)
    rows = [header, child]
    lifted = lift_favourites([_node(header, child)], rows)
    assert [n.key for n in lifted] == [FAVOURITES_KEY]
    assert _rows(lifted[0]) == [header, child]


def test_lift_moves_favourite_child_out_of_group() -> None:
    header = _lift_row(1)
    fav = _lift_row(2, favourite=True)
    other = _lift_row(3)
    rows = [header, fav, other]
    lifted = lift_favourites([_node(header, fav, other)], rows)
    assert [n.key for n in lifted] == [FAVOURITES_KEY, header.key]
    assert _rows(lifted[0]) == [fav]
    assert lifted[1].row == header
    assert _rows(lifted[1]) == [other]


def test_lift_favourites_follow_rows_order() -> None:
    first = _lift_row(5, favourite=True)
    second = _lift_row(3, favourite=True)
    third = _lift_row(9, favourite=True)
    rows = [first, second, third]
    nodes = [_node(third), _node(second), _node(first)]
    lifted = lift_favourites(nodes, rows)
    assert [n.key for n in lifted] == [FAVOURITES_KEY]
    assert _rows(lifted[0]) == [first, second, third]


def test_lift_keeps_untouched_empty_node() -> None:
    fav = _lift_row(1, favourite=True)
    empty = GroupNode(
        key=("owner/repo", 50), label="Epic", row=None, children=[], summary="0/0"
    )
    lifted = lift_favourites([empty, _node(fav)], [fav])
    assert [n.key for n in lifted] == [FAVOURITES_KEY, empty.key]
    assert lifted[1] is empty


def test_append_pr_group_adds_label_only_group_last() -> None:
    issue = _row(CHILD_A)
    pr_8 = make_row(key=(DEFAULT_REPO, 8), title="PR 8", kind="pr")
    pr_3 = make_row(key=(DEFAULT_REPO, 3), title="PR 3", kind="pr")
    nodes = FlatGrouper().group([issue], LinkIndex(), {})
    out = append_pr_group(nodes, [issue, pr_8, pr_3])
    assert [node.key for node in out] == [CHILD_A, PR_GROUP_KEY]
    group = out[-1]
    assert group.label == PR_GROUP_LABEL
    assert group.row is None
    assert group.summary is None
    assert _rows(group) == [pr_8, pr_3]


def test_append_pr_group_without_pr_rows_is_unchanged() -> None:
    issue = _row(CHILD_A)
    nodes = FlatGrouper().group([issue], LinkIndex(), {})
    assert append_pr_group(nodes, [issue]) == nodes


def test_lift_favourites_drops_emptied_pr_group() -> None:
    pr_row = make_row(key=(DEFAULT_REPO, 8), title="PR 8", kind="pr", selected_by=FAV)
    out = lift_favourites(append_pr_group([], [pr_row]), [pr_row])
    assert [node.key for node in out] == [FAVOURITES_KEY]


LABEL_ONLY = ("extra_labels",)


def _labelled_row(
    number: int, labels: tuple[str, ...], selected_by: tuple[str, ...] = LABEL_ONLY
) -> RowView:
    return make_row(
        key=("owner/repo", number),
        title=f"Issue {number}",
        selected_by=selected_by,
        cells=CellMap({"labels": labels}),
    )


def _group_summary(nodes: list[GroupNode]) -> list[tuple[GroupKey, list[IssueKey]]]:
    return [(node.key, [child.key for child in node.children]) for node in nodes]


def test_lift_labels_without_labels_returns_nodes_unchanged() -> None:
    rows = [_labelled_row(1, ("bug",))]
    nodes = FlatGrouper().group(rows, LinkIndex(), {})
    lifted = lift_label_groups(nodes, rows, [], favourites_lifted=True)
    assert all(a is b for a, b in zip(lifted, nodes, strict=True))


def test_lift_labels_without_label_only_rows_returns_nodes_unchanged() -> None:
    rows = [_labelled_row(1, ("bug",), ("active",))]
    nodes = FlatGrouper().group(rows, LinkIndex(), {})
    lifted = lift_label_groups(nodes, rows, ["bug"], favourites_lifted=True)
    assert all(a is b for a, b in zip(lifted, nodes, strict=True))


def test_lift_labels_moves_label_only_header_out_of_work_group() -> None:
    header = _labelled_row(1, ("bug",))
    child = _lift_row(2)
    rows = [header, child]
    node = _node(header, child)
    lifted = lift_label_groups([node], rows, ["bug"], favourites_lifted=True)
    assert [n.key for n in lifted] == [("label:bug", 0), header.key]
    group = lifted[0]
    assert group.label == "Label: bug"
    assert group.row is None
    assert group.summary is None
    assert _rows(group) == [header]
    kept = lifted[1]
    assert kept.row is None
    assert kept.label == node.label
    assert _rows(kept) == [child]


def test_lift_labels_drops_emptied_node() -> None:
    row = _labelled_row(1, ("bug",))
    other = _lift_row(2)
    rows = [row, other]
    lifted = lift_label_groups(
        [_node(row), _node(other)], rows, ["bug"], favourites_lifted=True
    )
    assert _group_summary(lifted) == [(("label:bug", 0), [row.key]), (other.key, [])]


@pytest.mark.parametrize("favourites_lifted", [True, False])
def test_lift_labels_keeps_row_another_selector_picked(
    favourites_lifted: bool,
) -> None:
    row = _labelled_row(1, ("bug",), ("active", "extra_labels"))
    nodes = [_node(row)]
    lifted = lift_label_groups(
        nodes, [row], ["bug"], favourites_lifted=favourites_lifted
    )
    assert lifted == nodes


def test_lift_labels_moves_favourite_when_favourites_not_lifted() -> None:
    row = _labelled_row(1, ("bug",), ("pinned", "extra_labels"))
    lifted = lift_label_groups([_node(row)], [row], ["bug"], favourites_lifted=False)
    assert _group_summary(lifted) == [(("label:bug", 0), [row.key])]


def test_lift_labels_keeps_favourite_when_favourites_lifted() -> None:
    row = _labelled_row(1, ("bug",), ("pinned", "extra_labels"))
    nodes = [_node(row)]
    lifted = lift_label_groups(nodes, [row], ["bug"], favourites_lifted=True)
    assert lifted == nodes


def test_lift_labels_first_chosen_label_wins_and_groups_follow_labels_order() -> None:
    both = _labelled_row(1, ("docs", "Bug"))
    docs = _labelled_row(2, ("docs",))
    rows = [both, docs]
    nodes = [_node(both), _node(docs)]
    lifted = lift_label_groups(nodes, rows, ["bug", "docs"], favourites_lifted=True)
    assert _group_summary(lifted) == [
        (("label:bug", 0), [both.key]),
        (("label:docs", 0), [docs.key]),
    ]
    assert [n.label for n in lifted] == ["Label: bug", "Label: docs"]


def test_lift_labels_skips_row_without_chosen_label() -> None:
    row = _labelled_row(1, ("docs",))
    nodes = [_node(row)]
    assert lift_label_groups(nodes, [row], ["bug"], favourites_lifted=True) == nodes


def test_lift_labels_children_follow_rows_order() -> None:
    first = _labelled_row(5, ("bug",))
    second = _labelled_row(3, ("bug",))
    rows = [first, second]
    lifted = lift_label_groups(
        [_node(second), _node(first)], rows, ["bug"], favourites_lifted=True
    )
    assert _group_summary(lifted) == [(("label:bug", 0), [first.key, second.key])]


def test_lift_labels_placed_after_leading_favourites() -> None:
    fav = make_row(key=("owner/repo", 9), title="Fav", selected_by=FAV)
    row = _labelled_row(1, ("bug",))
    other = _lift_row(2)
    rows = [fav, row, other]
    nodes = lift_favourites([_node(row), _node(other), _node(fav)], rows)
    lifted = lift_label_groups(nodes, rows, ["bug"], favourites_lifted=True)
    assert [n.key for n in lifted] == [FAVOURITES_KEY, ("label:bug", 0), other.key]


def test_lift_labels_placed_first_without_favourites() -> None:
    other = _lift_row(2)
    row = _labelled_row(1, ("bug",))
    rows = [other, row]
    lifted = lift_label_groups(
        [_node(other), _node(row)], rows, ["bug"], favourites_lifted=True
    )
    assert [n.key for n in lifted] == [("label:bug", 0), other.key]


def test_is_pinned_group() -> None:
    assert is_pinned_group(FAVOURITES_KEY)
    assert is_pinned_group(("label:bug", 0))
    assert not is_pinned_group(EPIC)
    assert not is_pinned_group(PR_GROUP_KEY)


def _label_node(*children: RowView, summary: str | None = None) -> GroupNode:
    return GroupNode(
        key=EPIC,
        label="#10 Epic",
        row=None,
        children=[leaf(child) for child in children],
        summary=summary,
    )


def _single_with_attention(node: GroupNode) -> GroupNode:
    out = with_header_attention([node])
    assert len(out) == 1
    return out[0]


def test_header_attention_dark_red_child_sets_level_and_line() -> None:
    red = make_row(
        key=("owner/repo", 5),
        title="Broken",
        attention=Attention.DARK_RED,
        attention_reasons=("untrusted PR author @eve",),
    )
    plain = make_row(key=("owner/repo", 6), title="Fine")
    node = _single_with_attention(_label_node(plain, red))
    assert node.attention == Attention.DARK_RED
    assert node.attention_lines == ("repo#5 Broken — untrusted PR author @eve",)


def test_header_attention_line_without_reasons_has_no_dash() -> None:
    red = make_row(key=("owner/repo", 5), title="Broken", attention=Attention.RED)
    node = _single_with_attention(_label_node(red))
    assert node.attention_lines == ("repo#5 Broken",)


def test_header_attention_joins_several_reasons() -> None:
    red = make_row(
        key=("owner/repo", 5),
        title="Broken",
        attention=Attention.RED,
        attention_reasons=("a", "b"),
    )
    node = _single_with_attention(_label_node(red))
    assert node.attention_lines == ("repo#5 Broken — a; b",)


def test_header_attention_ignores_red_context_child() -> None:
    context = make_row(
        key=("owner/repo", 5), title="Ctx", attention=Attention.RED, context=True
    )
    yellow = make_row(key=("owner/repo", 6), title="Y", attention=Attention.YELLOW)
    node = _single_with_attention(_label_node(context, yellow))
    assert node.attention == Attention.YELLOW
    assert node.attention_lines == ()


def test_header_attention_yellow_children_give_level_without_lines() -> None:
    yellow = make_row(key=("owner/repo", 6), title="Y", attention=Attention.YELLOW)
    node = _single_with_attention(_label_node(yellow))
    assert node.attention == Attention.YELLOW
    assert node.attention_lines == ()


def test_header_attention_ignores_the_header_row() -> None:
    header = make_row(key=EPIC, title="Epic", attention=Attention.DARK_RED)
    child = make_row(key=CHILD_A, title="Child")
    node = _single_with_attention(_node(header, child))
    assert node.attention == Attention.NONE
    assert node.attention_lines == ()


def test_header_attention_keeps_node_without_children() -> None:
    row = make_row(key=EPIC, title="Epic", attention=Attention.DARK_RED)
    plain = _node(row)
    node = _single_with_attention(plain)
    assert node is plain
    assert node.attention == Attention.NONE


def test_header_attention_is_value_equal_across_calls() -> None:
    red = make_row(key=("owner/repo", 5), title="Broken", attention=Attention.RED)
    nodes = [_label_node(red, _row(CHILD_A))]
    assert with_header_attention(nodes) == with_header_attention(nodes)


def test_header_text_without_summary_or_attention() -> None:
    node = GroupNode(PR_GROUP_KEY, PR_GROUP_LABEL, None, [leaf(_row(CHILD_A))], None)
    assert header_text(node) == "Pull requests without issue — 1"


def test_header_text_with_summary() -> None:
    node = _label_node(_row(CHILD_A), _row(CHILD_B), summary="(3/5)")
    assert header_text(node) == "#10 Epic (3/5) — 2"


def test_header_text_with_attention_count() -> None:
    reds = [
        make_row(key=("owner/repo", n), title=f"PR {n}", attention=Attention.RED)
        for n in (1, 2)
    ]
    node = _single_with_attention(_label_node(*reds, _row(CHILD_A)))
    assert header_text(node) == "#10 Epic — 3 · 2 need attention"


def test_header_tooltip_summary_first() -> None:
    node = GroupNode(EPIC, "#10 Epic", None, [], "(1/3)", Attention.RED, ("x", "y"))
    assert header_tooltip(node) == "(1/3)\nx\ny"


def test_header_tooltip_summary_alone() -> None:
    assert header_tooltip(_label_node(_row(CHILD_A), summary="(1/3)")) == "(1/3)"


def test_header_tooltip_none_without_summary_and_lines() -> None:
    assert header_tooltip(_label_node(_row(CHILD_A))) is None


def test_header_tooltip_caps_the_lines() -> None:
    lines = tuple(f"line {n}" for n in range(ATTENTION_LINES_MAX + 2))
    node = GroupNode(EPIC, "#10 Epic", None, [], None, Attention.RED, lines)
    tip = header_tooltip(node)
    assert tip is not None
    assert tip.splitlines() == [*lines[:ATTENTION_LINES_MAX], "…and 2 more"]


def test_attention_lines_text_none_without_lines() -> None:
    node = GroupNode(EPIC, "#10 Epic", None, [], "(1/3)")
    assert attention_lines_text(node) is None


def test_attention_lines_text_joins_the_lines_without_summary() -> None:
    node = GroupNode(EPIC, "#10 Epic", None, [], "(1/3)", Attention.RED, ("x", "y"))
    assert attention_lines_text(node) == "x\ny"


def test_attention_lines_text_caps_the_lines() -> None:
    lines = tuple(f"line {n}" for n in range(ATTENTION_LINES_MAX + 2))
    node = GroupNode(EPIC, "#10 Epic", None, [], None, Attention.RED, lines)
    text = attention_lines_text(node)
    assert text is not None
    assert text.splitlines() == [*lines[:ATTENTION_LINES_MAX], "…and 2 more"]
    assert text.endswith("…and 2 more")
