"""Plain-words text for rebase outcomes: reasons, log-line fragments, comment fields."""

from typing import get_args

import pytest

from mcp_coder.workflow_steps.rebase import (
    BRANCH_MOVED_REASON,
    WARN_REASONS,
    RebaseOutcome,
    RebaseReason,
    comment_reason,
    plain_reason,
    rebase_outcome_line,
)

_BRANCH = "123-fix-something"
_FAILURE_REASONS = [r for r in get_args(RebaseReason) if r != "ok"]


@pytest.mark.parametrize("reason", _FAILURE_REASONS)
def test_plain_reason_rewords_every_failure_reason(reason: RebaseReason) -> None:
    """Every not-ok reason has plain words, never the raw identifier."""
    text = plain_reason(RebaseOutcome(reason), _BRANCH)
    assert text
    assert text != reason
    assert "{branch}" not in text


def test_plain_reason_appends_llm_detail() -> None:
    """``llm_detail`` follows the plain reason."""
    outcome = RebaseOutcome("conflict", llm_detail="binary conflict in x.png")
    assert (
        plain_reason(outcome, _BRANCH)
        == "rebase stopped on conflicts - binary conflict in x.png"
    )


def test_plain_reason_fills_branch() -> None:
    """``branch_moved`` names the branch, or a placeholder when it is unknown."""
    assert "origin/<branch>" in plain_reason(RebaseOutcome("branch_moved"), None)
    assert "origin/feat" in plain_reason(RebaseOutcome("branch_moved"), "feat")


@pytest.mark.parametrize(
    ("outcome", "branch", "prefix", "expected"),
    [
        (
            RebaseOutcome("conflict", files=("a.py", "b.py"), branch_unchanged=True),
            None,
            "Auto-merge: ",
            "Auto-merge: rebase stopped on conflicts (likely in 2 file(s): a.py, b.py)"
            " - aborted, branch unchanged",
        ),
        (RebaseOutcome("conflict"), None, "X: ", "X: rebase stopped on conflicts"),
        (RebaseOutcome("rebase_failed"), None, "Git-only ", "Git-only rebase failed"),
        (
            RebaseOutcome("push_failed"),
            "feat",
            "X: ",
            "X: push failed - check origin/feat before re-running",
        ),
        (
            RebaseOutcome("push_failed"),
            None,
            "X: ",
            "X: push failed - check origin/<branch> before re-running",
        ),
    ],
)
def test_rebase_outcome_line(
    outcome: RebaseOutcome, branch: str | None, prefix: str, expected: str
) -> None:
    assert rebase_outcome_line(outcome, branch, prefix) == expected


def test_rebase_outcome_line_leaves_out_llm_detail() -> None:
    outcome = RebaseOutcome("conflict", llm_detail="binary conflict in x.png")
    assert "binary conflict" not in rebase_outcome_line(outcome, None, "X: ")


@pytest.mark.parametrize(
    ("outcome", "expected"),
    [
        (
            RebaseOutcome("conflict", files=("a.py",), llm_detail="detail"),
            "rebase stopped on conflicts",
        ),
        (RebaseOutcome("branch_moved"), BRANCH_MOVED_REASON),
        (
            RebaseOutcome("dirty_tree", files=("a.py",)),
            "uncommitted changes in the working tree",
        ),
    ],
)
def test_comment_reason(outcome: RebaseOutcome, expected: str) -> None:
    assert comment_reason(outcome) == expected


@pytest.mark.parametrize("reason", _FAILURE_REASONS)
def test_comment_reason_never_raw(reason: RebaseReason) -> None:
    assert comment_reason(RebaseOutcome(reason)) != reason


def test_warn_reasons_are_failure_reasons() -> None:
    expected = {"dirty_tree", "base_missing", "branch_moved", "push_failed"}
    assert expected == WARN_REASONS
    assert set(_FAILURE_REASONS) >= WARN_REASONS
