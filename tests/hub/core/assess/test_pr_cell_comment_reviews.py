"""Tests for hub.core.assess.pr_cell: "Comment" reviews in the ``comments`` flag."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from mcp_coder.hub.core.assess.pr_cell import (
    PrFlag,
    health_flags,
    shown_flags,
)
from tests.hub.core.assess.pr_cell_rows import GREEN, pr_cell_of, pr_row

NEWER = "trusted, newer than the last review round"
HANDLED = "trusted, newer than marked handled"
WATERMARK = "2024-06-01T00:00:00+00:00"


def _comment_flags(**changes: Any) -> list[PrFlag]:
    """Return the ``comments`` flags of ``GREEN`` with ``changes`` applied."""
    health = replace(GREEN, trusted_feedback=True, **changes)
    return [flag for flag in health_flags(health) if flag.text == "comments"]


def test_conversation_comments_only_unchanged() -> None:
    flags = _comment_flags(
        trusted_comments=2, trusted_comment_reviews=0, review_watermark=WATERMARK
    )
    assert flags == [PrFlag("comments", f"2 {NEWER}", "2 comments")]


def test_comments_and_comment_reviews_are_summed() -> None:
    flags = _comment_flags(
        trusted_comments=2, trusted_comment_reviews=1, review_watermark=WATERMARK
    )
    assert flags == [
        PrFlag("comments", f"3 {NEWER} (2 comments, 1 review comment)", "3 comments")
    ]


def test_comment_review_only() -> None:
    flags = _comment_flags(trusted_comments=0, trusted_comment_reviews=1)
    assert flags == [PrFlag("comments", "1 trusted (1 review comment)", "1 comment")]


def test_plural_review_comments_without_conversation_comments() -> None:
    flags = _comment_flags(trusted_comments=None, trusted_comment_reviews=2)
    assert flags == [PrFlag("comments", "2 trusted (2 review comments)", "2 comments")]


def test_pr_row_comment_reviews_say_newer_than_marked_handled() -> None:
    flags = _comment_flags(
        issue_number=None,
        trusted_comments=1,
        trusted_comment_reviews=1,
        review_watermark=WATERMARK,
    )
    assert flags == [
        PrFlag("comments", f"2 {HANDLED} (1 comment, 1 review comment)", "2 comments")
    ]


def test_no_flag_without_counts() -> None:
    assert not _comment_flags(trusted_comments=None, trusted_comment_reviews=None)
    assert not _comment_flags(trusted_comments=0, trusted_comment_reviews=0)


def test_not_merge_ready_with_comment_review_only() -> None:
    health = replace(
        GREEN, trusted_feedback=True, trusted_comments=0, trusted_comment_reviews=1
    )
    cell = pr_cell_of(pr_row(health))
    assert cell is not None
    assert cell.merge_ready is False
    assert [flag.shown for flag in shown_flags(cell.flags)] == ["1 comment"]
