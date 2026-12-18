"""Tests for hub.core.assess.pr_cell: flag order, labels and ``shown_flags``."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest

from mcp_coder.hub.core.assess.pr_cell import (
    PrFlag,
    health_flags,
    shown_flags,
)
from mcp_coder.hub.core.columns.pr import PR_COLUMN
from mcp_coder.mcp_workspace_github import ConversationCommentData
from tests.hub.core.assess.pr_cell_rows import (
    ALERT,
    GREEN,
    S99F,
    pr_cell_of,
    pr_row,
)

CI_PASSED = PrFlag("CI passed", "CI runs on the head: success")
APPROVED = PrFlag("approved", "approved by a trusted reviewer")
MERGED = PrFlag("merged", "label status-99:merged")
RUNNING: dict[str, Any] = {"ci_status": "in_progress", "ci_conclusion": None}


def _comment(author: str) -> ConversationCommentData:
    return {
        "author": author,
        "body": "y",
        "id": 1,
        "created_at": "2026-01-01T00:00:00Z",
        "author_association": "NONE",
    }


def test_full_order_worst_first() -> None:
    """Every flag of a health at once, label flags first."""
    health = replace(
        GREEN,
        author_trusted=False,
        untrusted_feedback=(_comment("eve"),),
        mergeable_state="dirty",
        ci_conclusion="failure",
        alerts=(ALERT,),
        trusted_changes_requested=1,
        trusted_threads=1,
        trusted_comments=1,
        approved=True,
    )
    cell = pr_cell_of(pr_row(health, (S99F,)))
    assert cell is not None
    assert [flag.text for flag in cell.flags] == [
        "merge failed",
        "untrusted PR author",
        "untrusted feedback",
        "merge conflict",
        "CI failing",
        "code-scanning alerts",
        "changes requested",
        "unresolved threads",
        "comments",
        "approved",
    ]


@pytest.mark.parametrize(
    ("changes", "texts"),
    [
        (
            {"mergeable_state": "behind", **RUNNING},
            ["behind base", "CI running"],
        ),
        ({"mergeable_state": "blocked"}, ["blocked", "CI passed"]),
        ({"mergeable_state": "unstable"}, ["unstable", "CI passed"]),
        ({"mergeable_state": "blocked", **RUNNING}, ["blocked", "CI running"]),
        (
            {"mergeable_state": "unstable", "ci_conclusion": "failure"},
            ["CI failing", "unstable"],
        ),
        (
            {"mergeable_state": "unknown", "draft": True, **RUNNING},
            ["draft", "CI running", "mergeability pending"],
        ),
        (
            {
                "mergeable_state": "unstable",
                "requested_reviewers": ("alice",),
                "draft": True,
            },
            ["review requested", "draft", "CI passed"],
        ),
        (
            {"mergeable_state": "unstable", "requested_reviewers": ("alice",)},
            ["unstable", "review requested", "CI passed"],
        ),
        (
            {"trusted_comments": 1, "mergeable_state": "behind", "approved": True},
            ["comments", "behind base", "CI passed", "approved"],
        ),
    ],
    ids=[
        "behind, running",
        "blocked",
        "unstable",
        "blocked, running",
        "unstable, failing",
        "draft, running, pending",
        "review requested, draft",
        "unstable, review requested",
        "tail",
    ],
)
def test_order_of_the_later_flags(changes: dict[str, Any], texts: list[str]) -> None:
    assert [flag.text for flag in health_flags(replace(GREEN, **changes))] == texts


@pytest.mark.parametrize(
    ("changes", "text", "label"),
    [
        ({"mergeable_state": "dirty"}, "merge conflict", "conflict"),
        ({"alerts": (ALERT,)}, "code-scanning alerts", "1 alert"),
        ({"alerts": (ALERT, ALERT)}, "code-scanning alerts", "2 alerts"),
        ({"trusted_threads": 1}, "unresolved threads", "1 thread"),
        ({"trusted_threads": 3}, "unresolved threads", "3 threads"),
        ({"trusted_comments": 1}, "comments", "1 comment"),
        ({"trusted_comments": 2}, "comments", "2 comments"),
        ({"trusted_changes_requested": 1}, "changes requested", "1 changes requested"),
        ({"trusted_changes_requested": 2}, "changes requested", "2 changes requested"),
    ],
)
def test_labels(changes: dict[str, Any], text: str, label: str) -> None:
    flag = health_flags(replace(GREEN, **changes))[0]
    assert (flag.text, flag.label, flag.shown) == (text, label, label)


def test_shown_is_the_text_without_a_label() -> None:
    assert CI_PASSED.shown == "CI passed"


def test_shown_flags_keeps_good_news_alone() -> None:
    assert shown_flags((CI_PASSED, APPROVED)) == (CI_PASSED, APPROVED)


@pytest.mark.parametrize(
    "bad",
    [
        PrFlag("behind base", "x"),
        PrFlag("draft", "x"),
        PrFlag("CI running", "x"),
        PrFlag("mergeability pending", "x"),
        PrFlag("unresolved threads", "x", "2 threads"),
    ],
    ids=lambda flag: flag.text,
)
def test_shown_flags_drops_good_news_behind_a_bad_flag(bad: PrFlag) -> None:
    assert shown_flags((bad, CI_PASSED, APPROVED)) == (bad,)


def test_shown_flags_keeps_good_news_next_to_merged() -> None:
    assert shown_flags((MERGED, CI_PASSED)) == (MERGED, CI_PASSED)


def test_cell_text_counts_bad_news_and_hides_ci_passed() -> None:
    health = replace(GREEN, mergeable_state="behind", trusted_threads=2)
    row = pr_row(health)
    assert PR_COLUMN.text(row) == "#518 · 2 threads, behind base"


def test_cell_text_all_green_and_approved() -> None:
    row = pr_row(replace(GREEN, approved=True))
    assert PR_COLUMN.text(row) == "#518 · CI passed, approved"


def test_review_requested_flag_source() -> None:
    health = replace(GREEN, requested_reviewers=("alice", "bob"))
    flag = health_flags(health)[0]
    assert (flag.text, flag.source, flag.shown) == (
        "review requested",
        "waiting for @alice, @bob",
        "review requested",
    )


def test_no_review_requested_flag_without_requests() -> None:
    texts = [flag.text for flag in health_flags(replace(GREEN, requested_reviewers=()))]
    assert "review requested" not in texts


def test_cell_text_review_requested_hides_ci_passed() -> None:
    row = pr_row(replace(GREEN, requested_reviewers=("alice",)))
    assert PR_COLUMN.text(row) == "#518 · review requested"
    tooltip = PR_COLUMN.tooltip(row)
    assert tooltip is not None
    assert "review requested: waiting for @alice" in tooltip.splitlines()


def test_tooltip_and_filter_values_keep_every_flag() -> None:
    row = pr_row(replace(GREEN, mergeable_state="dirty"))
    assert PR_COLUMN.text(row) == "#518 · conflict"
    tooltip = PR_COLUMN.tooltip(row)
    assert tooltip is not None
    assert "CI passed: CI runs on the head: success" in tooltip.splitlines()
    assert "merge conflict: GitHub mergeable_state: dirty" in tooltip.splitlines()
    assert PR_COLUMN.filter_values is not None
    values = PR_COLUMN.filter_values(row)
    assert "CI passed" in values
    assert "merge conflict" in values
