"""Step 6 — handoff routing tests (``_route_to_human``).

``_route_to_human`` must flush the round log, post a gated structured
``## ❌ <Lane> Handed Off`` comment, transition to the escalate label, and
return ``0``. Rebase hand-offs take their fields from ``_REBASE_HANDOFF``.

The ``_flush_round_log`` helper these exercise is covered on its own in
``test_handoff.py``.
"""

import logging
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from mcp_coder.workflow_steps.rebase import (
    BRANCH_MOVED_NEXT_STEP,
    BRANCH_MOVED_REASON,
    RebaseOutcome,
)
from mcp_coder.workflows.review import handoff
from mcp_coder.workflows.review.config import REVIEW_IMPLEMENTATION, REVIEW_PLAN

# --- _route_to_human -------------------------------------------------------


@pytest.fixture
def routed(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """Patch the externals ``_route_to_human`` touches; expose the mocks."""
    mocks = SimpleNamespace()
    mocks.flush = MagicMock(name="_flush_round_log")
    monkeypatch.setattr(handoff, "_flush_round_log", mocks.flush)
    mocks.issue_manager = MagicMock(name="IssueManager")
    monkeypatch.setattr(handoff, "IssueManager", mocks.issue_manager)
    mocks.apply_final_label = MagicMock(return_value=0)
    monkeypatch.setattr(handoff, "apply_final_label", mocks.apply_final_label)
    return mocks


def test_route_flushes_comments_labels_returns_zero(
    routed: SimpleNamespace, tmp_path: Path
) -> None:
    """The full gated path: flush, post a comment, escalate label, return 0."""
    log_path = tmp_path / "pr_info" / "plan_review_log_1.md"
    result = handoff._route_to_human(
        REVIEW_PLAN,
        tmp_path,
        issue_number=42,
        update_issue_labels=True,
        post_issue_comments=True,
        run_number=1,
        round_number=1,
        start_time=time.time(),
        category="X",
        reason="Y",
        log_path=log_path,
    )

    assert result == 0
    routed.flush.assert_called_once_with(
        tmp_path, "Plan review round 1: add review log", only=log_path
    )
    routed.issue_manager.return_value.add_comment.assert_called_once()
    issue, body = routed.issue_manager.return_value.add_comment.call_args.args
    assert issue == 42
    lines = body.splitlines()
    assert lines[0] == "## ❌ Plan Review Handed Off"
    assert "**Category:** X" in lines
    assert "**Reason:** Y" in lines
    assert "**Stage:** Plan Review, round 1" in lines
    routed.apply_final_label.assert_called_once_with(
        tmp_path, REVIEW_PLAN.busy_label_id, REVIEW_PLAN.escalate_label_id
    )


def test_route_flush_message_names_a_later_run(
    routed: SimpleNamespace, tmp_path: Path
) -> None:
    """Run 2 and later carry the run number in the round-log message."""
    log_path = tmp_path / "pr_info" / "implementation_review_log_2.md"
    handoff._route_to_human(
        REVIEW_IMPLEMENTATION,
        tmp_path,
        issue_number=42,
        update_issue_labels=True,
        post_issue_comments=True,
        run_number=2,
        round_number=3,
        start_time=time.time(),
        category="X",
        reason="Y",
        log_path=log_path,
    )

    routed.flush.assert_called_once_with(
        tmp_path, "Code review 2 round 3: add review log", only=log_path
    )


def test_route_returns_1_when_escalate_label_fails(
    routed: SimpleNamespace, tmp_path: Path
) -> None:
    """A failed escalate label is the hand-off's exit code."""
    routed.apply_final_label.return_value = 1

    result = handoff._route_to_human(
        REVIEW_PLAN,
        tmp_path,
        issue_number=42,
        update_issue_labels=True,
        post_issue_comments=True,
        run_number=1,
        round_number=1,
        start_time=time.time(),
        category="X",
        reason="Y",
        log_path=None,
    )

    assert result == 1


def test_route_flushes_before_posting_the_comment(
    routed: SimpleNamespace, tmp_path: Path
) -> None:
    """The round log lands before the hand-off comment is posted."""
    parent = MagicMock()
    parent.attach_mock(routed.flush, "flush")
    parent.attach_mock(routed.issue_manager.return_value.add_comment, "add_comment")

    handoff._route_to_human(
        REVIEW_PLAN,
        tmp_path,
        issue_number=42,
        update_issue_labels=True,
        post_issue_comments=True,
        log_path=tmp_path / "pr_info" / "plan_review_log_1.md",
        run_number=1,
        round_number=1,
        start_time=time.time(),
        category="X",
        reason="Y",
    )

    names = [c[0] for c in parent.mock_calls]
    assert names.index("flush") < names.index("add_comment")


def test_route_logs_a_handed_off_banner(
    routed: SimpleNamespace, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """A ``REVIEW HANDED OFF`` warning banner names lane, reason, round, label."""
    with caplog.at_level(logging.WARNING, logger=handoff.__name__):
        handoff._route_to_human(
            REVIEW_IMPLEMENTATION,
            tmp_path,
            issue_number=42,
            update_issue_labels=False,
            post_issue_comments=False,
            log_path=None,
            run_number=1,
            round_number=3,
            start_time=time.time(),
            category="X",
            reason="Y",
        )

    messages = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    assert "REVIEW HANDED OFF" in messages
    assert "Lane: Implementation Review" in messages
    assert "Reason: Y" in messages
    assert "Round: 3" in messages
    assert f"Target label: {REVIEW_IMPLEMENTATION.escalate_label_id}" in messages


_FILES = ("src/a.py", "src/b.py")


def _rebase_outcome(reason: str) -> RebaseOutcome:
    """Build the outcome ``_attempt_rebase_and_push`` returns for ``reason``."""
    if reason == "dirty_tree":
        return RebaseOutcome("dirty_tree", files=_FILES)
    if reason == "no_base":
        return RebaseOutcome("no_base")
    if reason == "base_missing":
        return RebaseOutcome("base_missing", "main")
    if reason == "conflict":
        return RebaseOutcome("conflict", "main", "def5678", _FILES)
    if reason == "rebase_failed":
        return RebaseOutcome("rebase_failed", "main", "def5678")
    if reason == "branch_moved":
        return RebaseOutcome("branch_moved", "main", "def5678")
    return RebaseOutcome("push_failed", "main", "def5678")


def _rebase_comment(routed: SimpleNamespace, tmp_path: Path, reason: str) -> str:
    """Route a rebase hand-off for ``reason`` and return the posted comment."""
    handoff._route_to_human(
        REVIEW_IMPLEMENTATION,
        tmp_path,
        issue_number=42,
        update_issue_labels=True,
        post_issue_comments=True,
        log_path=None,
        run_number=1,
        round_number=2,
        start_time=time.time(),
        rebase=_rebase_outcome(reason),
    )
    body: str = routed.issue_manager.return_value.add_comment.call_args.args[1]
    return body


@pytest.mark.parametrize("reason", sorted(handoff._REBASE_HANDOFF))
def test_rebase_handoff_fields_follow_the_table(
    routed: SimpleNamespace, tmp_path: Path, reason: str
) -> None:
    """Category, Reason and Next step come from ``_REBASE_HANDOFF``."""
    category, reason_text, next_step = handoff._REBASE_HANDOFF[reason]

    lines = _rebase_comment(routed, tmp_path, reason).splitlines()

    assert lines[0] == "## ❌ Implementation Review Handed Off"
    assert f"**Category:** {category}" in lines
    assert f"**Reason:** {reason_text}" in lines
    assert f"**Next step:** {next_step}" in lines
    assert "**Stage:** Implementation Review, round 2" in lines
    assert routed.apply_final_label.call_args.args[2] == (
        REVIEW_IMPLEMENTATION.escalate_label_id
    )


@pytest.mark.parametrize(
    ("reason", "expected"),
    [
        (
            "dirty_tree",
            "Rebase not attempted: the working tree has staged or modified "
            "tracked files",
        ),
        ("no_base", "Rebase not attempted: no base branch could be detected"),
        (
            "base_missing",
            "Rebase not attempted: the base branch does not exist on origin",
        ),
        ("conflict", "Rebase onto the base branch stopped on a conflict"),
        (
            "rebase_failed",
            "Rebase onto the base branch failed and was not classified as a conflict",
        ),
        ("push_failed", "Rebase was not pushed"),
        ("branch_moved", BRANCH_MOVED_REASON),
    ],
)
def test_rebase_handoff_reason_line(
    routed: SimpleNamespace, tmp_path: Path, reason: str, expected: str
) -> None:
    """Each reason renders its exact Reason line."""
    lines = _rebase_comment(routed, tmp_path, reason).splitlines()

    assert f"**Reason:** {expected}" in lines


def test_rebase_handoff_branch_moved_uses_rebase_next_step(
    routed: SimpleNamespace, tmp_path: Path
) -> None:
    """``workflow_steps.commit`` has a same-named constant for the CI fix loop."""
    lines = _rebase_comment(routed, tmp_path, "branch_moved").splitlines()

    assert f"**Next step:** {BRANCH_MOVED_NEXT_STEP}" in lines


@pytest.mark.parametrize("reason", ["dirty_tree", "push_failed", "branch_moved"])
def test_rebase_handoff_does_not_suggest_rebase(
    routed: SimpleNamespace, tmp_path: Path, reason: str
) -> None:
    """A dirty tree, a failed push or a moved branch is not fixed by ``/rebase``."""
    assert "/rebase" not in _rebase_comment(routed, tmp_path, reason)


def test_rebase_handoff_push_failed_does_not_suggest_force_push(
    routed: SimpleNamespace, tmp_path: Path
) -> None:
    """A forced push could overwrite the foreign commits ``push_failed`` may hide."""
    assert "--force-with-lease" not in _rebase_comment(routed, tmp_path, "push_failed")


@pytest.mark.parametrize(
    ("reason", "base_line"),
    [
        ("conflict", "**Base:** origin/main @ def5678"),
        ("rebase_failed", "**Base:** origin/main @ def5678"),
        ("push_failed", "**Base:** origin/main @ def5678"),
        ("branch_moved", "**Base:** origin/main @ def5678"),
        ("base_missing", "**Base:** origin/main"),
        ("dirty_tree", None),
        ("no_base", None),
    ],
)
def test_rebase_handoff_base_line(
    routed: SimpleNamespace, tmp_path: Path, reason: str, base_line: str | None
) -> None:
    """Base carries the SHA when known, the branch alone when not, else absent."""
    lines = _rebase_comment(routed, tmp_path, reason).splitlines()

    base_lines = [line for line in lines if line.startswith("**Base:**")]
    assert base_lines == ([base_line] if base_line else [])


@pytest.mark.parametrize("reason", sorted(handoff._REBASE_HANDOFF))
def test_rebase_handoff_files_field(
    routed: SimpleNamespace, tmp_path: Path, reason: str
) -> None:
    """Conflict lists likely conflicting files; dirty tree lists uncommitted ones."""
    body = _rebase_comment(routed, tmp_path, reason)
    files = "`src/a.py`, `src/b.py`"

    conflicting = f"**Likely conflicting files:** {files}" in body.splitlines()
    uncommitted = f"**Uncommitted files:** {files}" in body.splitlines()
    assert conflicting == (reason == "conflict")
    assert uncommitted == (reason == "dirty_tree")
    assert ("**Likely conflicting files:**" in body) == (reason == "conflict")
    assert ("**Uncommitted files:**" in body) == (reason == "dirty_tree")


def test_route_skips_comment_when_gated_off(
    routed: SimpleNamespace, tmp_path: Path
) -> None:
    """With comments gated off, still flush + relabel but post no comment."""
    log_path = tmp_path / "pr_info" / "plan_review_log_1.md"
    result = handoff._route_to_human(
        REVIEW_PLAN,
        tmp_path,
        issue_number=42,
        update_issue_labels=True,
        post_issue_comments=False,
        run_number=1,
        round_number=1,
        start_time=time.time(),
        category="X",
        reason="Y",
        log_path=log_path,
    )

    assert result == 0
    routed.flush.assert_called_once_with(
        tmp_path, "Plan review round 1: add review log", only=log_path
    )
    routed.issue_manager.return_value.add_comment.assert_not_called()
    routed.apply_final_label.assert_called_once()


def test_route_skips_comment_when_no_issue_number(
    routed: SimpleNamespace, tmp_path: Path
) -> None:
    """No issue number means no comment (but flush + relabel still happen)."""
    result = handoff._route_to_human(
        REVIEW_PLAN,
        tmp_path,
        issue_number=None,
        update_issue_labels=True,
        post_issue_comments=True,
        run_number=1,
        round_number=1,
        start_time=time.time(),
        category="X",
        reason="Y",
        log_path=tmp_path / "pr_info" / "plan_review_log_1.md",
    )

    assert result == 0
    routed.issue_manager.return_value.add_comment.assert_not_called()
    routed.apply_final_label.assert_called_once()


def test_route_comment_failure_is_best_effort(
    routed: SimpleNamespace, tmp_path: Path
) -> None:
    """A raising comment does not break the handoff: label still transitions."""
    routed.issue_manager.return_value.add_comment.side_effect = RuntimeError("boom")

    result = handoff._route_to_human(
        REVIEW_PLAN,
        tmp_path,
        issue_number=42,
        update_issue_labels=True,
        post_issue_comments=True,
        run_number=1,
        round_number=1,
        start_time=time.time(),
        category="X",
        reason="Y",
        log_path=tmp_path / "pr_info" / "plan_review_log_1.md",
    )

    assert result == 0
    routed.apply_final_label.assert_called_once()


def test_route_transitions_to_escalate_label_gated(
    routed: SimpleNamespace, tmp_path: Path
) -> None:
    """With label updates gated off, no real label transition is attempted."""
    result = handoff._route_to_human(
        REVIEW_PLAN,
        tmp_path,
        issue_number=42,
        update_issue_labels=False,
        post_issue_comments=True,
        run_number=1,
        round_number=1,
        start_time=time.time(),
        category="X",
        reason="Y",
        log_path=tmp_path / "pr_info" / "plan_review_log_1.md",
    )

    assert result == 0
    routed.apply_final_label.assert_not_called()


def test_route_without_a_round_log_commits_nothing(
    routed: SimpleNamespace, tmp_path: Path
) -> None:
    """``log_path=None`` means no round wrote a log, so nothing is committed."""
    result = handoff._route_to_human(
        REVIEW_PLAN,
        tmp_path,
        issue_number=42,
        update_issue_labels=True,
        post_issue_comments=True,
        run_number=1,
        round_number=1,
        start_time=time.time(),
        category="X",
        reason="Y",
        log_path=None,
    )

    assert result == 0
    routed.flush.assert_not_called()
    routed.apply_final_label.assert_called_once()
