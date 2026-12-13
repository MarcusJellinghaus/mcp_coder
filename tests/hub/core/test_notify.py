"""Tests for the pure notification rules: diff, count, worst level, gate, text."""

from __future__ import annotations

from datetime import timedelta

import pytest

from mcp_coder.hub.core.assess.unowned import UNOWNED_REASON
from mcp_coder.hub.core.model import Attention, RowView, SourceState
from mcp_coder.hub.core.notify import (
    GATE_TIMEOUT,
    Notification,
    attention_counts,
    compared_rows,
    diff,
    format_notification,
    gate_open,
    top_reasons,
    worst_level,
)
from tests.hub.builders import DEFAULT_REPO, NOW, make_row, make_snapshot

KEY = ("owner/repo", 1)


def _pair(before: Attention, after: Attention) -> list[Notification]:
    prev = make_snapshot(rows=[make_row(attention=before)])
    new = make_snapshot(
        rows=[make_row(attention=after, attention_reasons=("CI failed", "other"))]
    )
    return diff(prev, new)


@pytest.mark.parametrize(
    ("before", "after"),
    [
        (Attention.NONE, Attention.RED),
        (Attention.YELLOW, Attention.RED),
        (Attention.NONE, Attention.DARK_RED),
        (Attention.YELLOW, Attention.DARK_RED),
        (Attention.RED, Attention.DARK_RED),
    ],
)
def test_diff_notifies_rise_to_red_or_dark_red(
    before: Attention, after: Attention
) -> None:
    assert _pair(before, after) == [Notification(KEY, after, "CI failed; other")]


def test_diff_reason_names_the_red_cause_after_a_yellow_reason() -> None:
    prev = make_snapshot(
        rows=[make_row(attention=Attention.YELLOW, attention_reasons=("stale PR",))]
    )
    new = make_snapshot(
        rows=[
            make_row(
                attention=Attention.RED,
                attention_reasons=("stale PR", "branch not found"),
            )
        ]
    )

    notes = diff(prev, new)
    assert len(notes) == 1
    note = notes[0]
    assert "branch not found" in note.reason
    assert "branch not found" in format_notification(note)


@pytest.mark.parametrize(
    ("before", "after"),
    [
        (Attention.DARK_RED, Attention.RED),
        (Attention.RED, Attention.RED),
        (Attention.DARK_RED, Attention.DARK_RED),
        (Attention.NONE, Attention.YELLOW),
        (Attention.RED, Attention.NONE),
    ],
)
def test_diff_ignores_other_transitions(before: Attention, after: Attention) -> None:
    assert not _pair(before, after)


def test_diff_ignores_added_and_removed_rows() -> None:
    red = make_row(key=("owner/repo", 2), attention=Attention.RED)
    removed = make_row(key=("owner/repo", 3), attention=Attention.NONE)

    assert not diff(make_snapshot(rows=[removed]), make_snapshot(rows=[red]))
    assert not diff(make_snapshot(rows=[red]), make_snapshot(rows=[]))


def test_diff_ignores_context_rows() -> None:
    prev = make_snapshot(rows=[make_row(context=True)])
    new = make_snapshot(rows=[make_row(context=True, attention=Attention.RED)])

    assert not diff(prev, new)


def test_diff_ignores_row_that_was_context_before() -> None:
    prev = make_snapshot(rows=[make_row(context=True)])
    new = make_snapshot(rows=[make_row(attention=Attention.RED)])

    assert not diff(prev, new)


def test_diff_empty_reasons_give_empty_reason() -> None:
    prev = make_snapshot(rows=[make_row()])
    new = make_snapshot(rows=[make_row(attention=Attention.RED)])

    assert diff(prev, new) == [Notification(KEY, Attention.RED, "")]


def test_diff_keeps_new_rows_order() -> None:
    first = ("owner/repo", 5)
    second = ("owner/repo", 2)
    prev = make_snapshot(rows=[make_row(key=second), make_row(key=first)])
    new = make_snapshot(
        rows=[
            make_row(key=first, attention=Attention.RED),
            make_row(key=second, attention=Attention.DARK_RED),
        ]
    )

    assert [note.issue for note in diff(prev, new)] == [first, second]


def test_compared_rows_skips_context_rows() -> None:
    plain = make_row(key=("owner/repo", 1))
    context = make_row(key=("owner/repo", 2), context=True)

    assert compared_rows(make_snapshot(rows=[plain, context])) == {plain.key: plain}


def test_attention_counts_count_red_and_dark_red_non_context() -> None:
    rows = [
        make_row(key=("owner/repo", 1), attention=Attention.NONE),
        make_row(key=("owner/repo", 2), attention=Attention.YELLOW),
        make_row(key=("owner/repo", 3), attention=Attention.RED),
        make_row(key=("owner/repo", 4), attention=Attention.DARK_RED),
        make_row(key=("owner/repo", 5), attention=Attention.RED, context=True),
    ]

    assert attention_counts(make_snapshot(rows=rows)) == (2, 0)


def test_attention_counts_split_issues_and_prs() -> None:
    rows = [
        make_row(key=("owner/repo", 1), attention=Attention.RED),
        make_row(key=("owner/repo", 2), attention=Attention.RED, kind="pr"),
        make_row(key=("owner/repo", 3), attention=Attention.DARK_RED, kind="pr"),
        make_row(key=("owner/repo", 4), attention=Attention.YELLOW, kind="pr"),
        make_row(
            key=("owner/repo", 5), attention=Attention.RED, kind="pr", context=True
        ),
    ]

    assert attention_counts(make_snapshot(rows=rows)) == (1, 2)


def test_row_only_in_scope_rows_is_not_counted_nor_notified() -> None:
    shown = make_row(key=("owner/repo", 1))
    hidden_before = make_row(key=("owner/repo", 2))
    hidden_after = make_row(
        key=("owner/repo", 2), attention=Attention.RED, attention_reasons=("CI",)
    )
    prev = make_snapshot(rows=[shown], scope_rows=(shown, hidden_before))
    new = make_snapshot(rows=[shown], scope_rows=(shown, hidden_after))

    assert attention_counts(new) == (0, 0)
    assert worst_level(new) is Attention.NONE
    assert top_reasons(new) == ()
    assert not diff(prev, new)


def test_top_reasons_deduplicate_in_rows_order() -> None:
    rows = [
        make_row(
            key=("owner/repo", 1),
            attention=Attention.RED,
            attention_reasons=("CI failed", "stale PR"),
        ),
        make_row(
            key=("owner/repo", 2),
            attention=Attention.YELLOW,
            attention_reasons=("not red",),
        ),
        make_row(
            key=("owner/repo", 3),
            attention=Attention.DARK_RED,
            attention_reasons=("branch not found", "CI failed"),
        ),
        make_row(
            key=("owner/repo", 4),
            attention=Attention.RED,
            attention_reasons=("context",),
            context=True,
        ),
    ]

    assert top_reasons(make_snapshot(rows=rows)) == (
        "CI failed",
        "stale PR",
        "branch not found",
    )


def test_worst_level_is_max_over_non_context_rows() -> None:
    rows = [
        make_row(key=("owner/repo", 1), attention=Attention.YELLOW),
        make_row(key=("owner/repo", 2), attention=Attention.RED),
        make_row(key=("owner/repo", 3), attention=Attention.DARK_RED, context=True),
    ]

    assert worst_level(make_snapshot(rows=rows)) is Attention.RED


def _unowned_row(attention: Attention) -> RowView:
    return make_row(
        key=(DEFAULT_REPO, 1),
        assignment="none",
        attention=attention,
        attention_reasons=(UNOWNED_REASON,) if attention is not Attention.NONE else (),
    )


@pytest.mark.parametrize(
    ("with_red", "level", "count"),
    [(False, Attention.YELLOW, 0), (True, Attention.RED, 1)],
    ids=["unowned_only", "with_a_red_row"],
)
def test_unowned_row_tints_only_and_never_notifies(
    with_red: bool, level: Attention, count: int
) -> None:
    red = [make_row(key=(DEFAULT_REPO, 2), attention=Attention.RED)]
    others = red if with_red else []
    prev = make_snapshot(rows=[_unowned_row(Attention.NONE), *others])
    new = make_snapshot(rows=[_unowned_row(Attention.YELLOW), *others])

    assert worst_level(new) is level
    assert attention_counts(new) == (count, 0)
    assert not diff(prev, new)


def test_worst_level_without_rows_is_none() -> None:
    assert worst_level(make_snapshot(rows=[])) is Attention.NONE


def test_gate_closed_while_a_source_has_not_run() -> None:
    snapshot = make_snapshot(
        sources={"a": SourceState(last_ok=NOW), "b": SourceState()}
    )

    assert not gate_open(snapshot, NOW)


def test_gate_open_when_every_source_ran() -> None:
    snapshot = make_snapshot(
        sources={"a": SourceState(last_ok=NOW), "b": SourceState(last_error="boom")}
    )

    assert gate_open(snapshot, NOW)


def test_gate_open_without_sources() -> None:
    assert gate_open(make_snapshot(sources={}), NOW)


def test_gate_opens_after_timeout() -> None:
    snapshot = make_snapshot(sources={"a": SourceState()}, taken_at=NOW)

    assert timedelta(minutes=10) == GATE_TIMEOUT
    assert gate_open(snapshot, NOW - timedelta(minutes=10))
    assert not gate_open(snapshot, NOW - timedelta(minutes=9))


@pytest.mark.parametrize(
    ("note", "text"),
    [
        (
            Notification(("owner/repo", 7), Attention.RED, "CI failed"),
            "repo#7 red: CI failed",
        ),
        (
            Notification(("owner/other", 12), Attention.DARK_RED, "PR blocked"),
            "other#12 dark red: PR blocked",
        ),
        (Notification(("owner/repo", 3), Attention.RED, ""), "repo#3 red"),
    ],
)
def test_format_notification(note: Notification, text: str) -> None:
    assert format_notification(note) == text
