"""Tests for finish_auto_merge and finish_merge_outcome."""

from collections.abc import Iterator
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.workflow_steps.merge import MergeOutcome
from mcp_coder.workflow_steps.merge_finish import (
    finish_auto_merge,
    finish_merge_outcome,
)
from mcp_coder.workflow_utils.failure_handling import WorkflowFailure
from mcp_coder.workflow_utils.github_target import Target

_MOD = "mcp_coder.workflow_steps.merge_finish"
_FIELDS = (("Stage", "Auto-merge"), ("Error", "refused"))


class _Mocks:
    """Patched collaborators of finish_auto_merge, sharing one call-order parent."""

    def __init__(self, parent: MagicMock) -> None:
        self.parent = parent
        self.apply_final_label: MagicMock = parent.apply_final_label
        self.build_failure_comment: MagicMock = parent.build_failure_comment
        self.post_issue_comment: MagicMock = parent.post_issue_comment
        self.log_failure_banner: MagicMock = parent.log_failure_banner


@pytest.fixture()
def mocks() -> Iterator[_Mocks]:
    parent = MagicMock()
    with (
        patch(f"{_MOD}.apply_final_label", parent.apply_final_label),
        patch(f"{_MOD}.build_failure_comment", parent.build_failure_comment),
        patch(f"{_MOD}.post_issue_comment", parent.post_issue_comment),
        patch(f"{_MOD}.log_failure_banner", parent.log_failure_banner),
    ):
        parent.apply_final_label.return_value = 0
        parent.build_failure_comment.return_value = "comment body"
        yield _Mocks(parent)


def _finish(
    outcome: MergeOutcome,
    *,
    issue_number: int | None = 42,
    update_issue_labels: bool = True,
    post_issue_comments: bool = True,
) -> int:
    return finish_auto_merge(
        Path("/fake"),
        outcome,
        from_label_id="fixing_ci",
        issue_number=issue_number,
        update_issue_labels=update_issue_labels,
        post_issue_comments=post_issue_comments,
    )


@pytest.mark.parametrize(
    ("label_id", "expected"),
    [
        ("merged", 0),
        ("pr_created", 0),
        ("failing_ci", 0),
        ("pr_merge_conflict", 1),
        ("merge_failed", 1),
    ],
)
def test_exit_code_by_label(mocks: _Mocks, label_id: str, expected: int) -> None:
    assert _finish(MergeOutcome(label_id)) == expected
    mocks.apply_final_label.assert_called_once_with(
        Path("/fake"), "fixing_ci", label_id, 42
    )


def test_label_write_failure_exits_1_even_when_merged(mocks: _Mocks) -> None:
    mocks.apply_final_label.return_value = 1

    assert _finish(MergeOutcome("merged")) == 1


@pytest.mark.parametrize(("label_id", "expected"), [("merged", 0), ("merge_failed", 1)])
def test_update_labels_false_skips_label(
    mocks: _Mocks, label_id: str, expected: int
) -> None:
    assert _finish(MergeOutcome(label_id), update_issue_labels=False) == expected
    mocks.apply_final_label.assert_not_called()


@pytest.mark.parametrize(("label_id", "expected"), [("merged", 0), ("merge_failed", 1)])
def test_no_issue_number_skips_label_and_comment(
    mocks: _Mocks, label_id: str, expected: int
) -> None:
    outcome = MergeOutcome(label_id, _FIELDS)

    assert _finish(outcome, issue_number=None) == expected
    mocks.apply_final_label.assert_not_called()
    mocks.post_issue_comment.assert_not_called()


def test_comment_posted_when_fields_and_enabled(mocks: _Mocks) -> None:
    _finish(MergeOutcome("merge_failed", _FIELDS))

    mocks.build_failure_comment.assert_called_once_with(
        Path("/fake"), title="Auto-merge", kind="Failed", fields=_FIELDS
    )
    mocks.post_issue_comment.assert_called_once_with(Path("/fake"), 42, "comment body")


def test_no_comment_without_fields(mocks: _Mocks) -> None:
    _finish(MergeOutcome("merged"))

    mocks.post_issue_comment.assert_not_called()


def test_no_comment_when_comments_disabled(mocks: _Mocks) -> None:
    _finish(MergeOutcome("merge_failed", _FIELDS), post_issue_comments=False)

    mocks.post_issue_comment.assert_not_called()


def test_label_applied_before_comment(mocks: _Mocks) -> None:
    _finish(MergeOutcome("pr_merge_conflict", _FIELDS))

    names = [c[0] for c in mocks.parent.mock_calls]
    assert names.index("apply_final_label") < names.index("post_issue_comment")


def test_banner_logged_before_label(mocks: _Mocks) -> None:
    _finish(MergeOutcome("pr_merge_conflict", _FIELDS))

    names = [c[0] for c in mocks.parent.mock_calls]
    assert names.index("log_failure_banner") < names.index("apply_final_label")


@pytest.mark.parametrize(
    ("label_id", "called"),
    [
        ("merged", False),
        ("pr_created", False),
        ("failing_ci", False),
        ("pr_merge_conflict", True),
        ("merge_failed", True),
    ],
)
def test_banner_only_for_exit_1_outcomes(
    mocks: _Mocks, label_id: str, called: bool
) -> None:
    _finish(MergeOutcome(label_id))

    assert mocks.log_failure_banner.call_count == (1 if called else 0)


def _banner_failure(mocks: _Mocks) -> WorkflowFailure:
    mocks.log_failure_banner.assert_called_once()
    failure = mocks.log_failure_banner.call_args.args[0]
    assert isinstance(failure, WorkflowFailure)
    return failure


def test_banner_conflict_uses_stage_and_reason(mocks: _Mocks) -> None:
    outcome = MergeOutcome(
        "pr_merge_conflict",
        (("Stage", "Auto-merge rebase"), ("Reason", "rebase stopped on conflicts")),
    )

    _finish(outcome)

    failure = _banner_failure(mocks)
    assert failure.category == "pr_merge_conflict"
    assert failure.stage == "Auto-merge rebase"
    assert failure.message == "rebase stopped on conflicts"


def test_banner_merge_failed_uses_error_field(mocks: _Mocks) -> None:
    _finish(MergeOutcome("merge_failed", _FIELDS))

    failure = _banner_failure(mocks)
    assert failure.category == "merge_failed"
    assert failure.stage == "Auto-merge"
    assert failure.message == "refused"


def test_banner_without_fields_falls_back(mocks: _Mocks) -> None:
    _finish(MergeOutcome("merge_failed"))

    failure = _banner_failure(mocks)
    assert failure.stage == "Auto-merge"
    assert failure.message == "merge_failed"


def test_banner_fires_without_label_update(mocks: _Mocks) -> None:
    _finish(MergeOutcome("merge_failed", _FIELDS), update_issue_labels=False)

    mocks.log_failure_banner.assert_called_once()


def test_banner_fires_without_issue_number(mocks: _Mocks) -> None:
    _finish(MergeOutcome("merge_failed", _FIELDS), issue_number=None)

    mocks.log_failure_banner.assert_called_once()


def _finish_core(
    outcome: MergeOutcome,
    *,
    target: Target = Path("/fake"),
    issue_number: int | None = 42,
    update_issue_labels: bool = True,
    post_issue_comments: bool = True,
) -> tuple[int, bool]:
    return finish_merge_outcome(
        target,
        outcome,
        from_label_id="fixing_ci",
        issue_number=issue_number,
        update_issue_labels=update_issue_labels,
        post_issue_comments=post_issue_comments,
    )


@pytest.mark.parametrize(
    ("label_id", "write_rc", "expected"),
    [
        ("merged", 0, (0, True)),
        ("merged", 1, (1, False)),
        ("merge_failed", 0, (1, True)),
    ],
)
def test_core_returns_rc_and_label_written(
    mocks: _Mocks, label_id: str, write_rc: int, expected: tuple[int, bool]
) -> None:
    mocks.apply_final_label.return_value = write_rc

    assert _finish_core(MergeOutcome(label_id)) == expected


def test_core_update_labels_false_writes_nothing(mocks: _Mocks) -> None:
    assert _finish_core(MergeOutcome("merged"), update_issue_labels=False) == (
        0,
        False,
    )
    mocks.apply_final_label.assert_not_called()


def test_core_no_issue_number_label_not_written(mocks: _Mocks) -> None:
    rc, written = _finish_core(MergeOutcome("merged"), issue_number=None)

    assert (rc, written) == (0, False)
    mocks.apply_final_label.assert_not_called()


def test_core_url_target_passed_unchanged(mocks: _Mocks) -> None:
    url = "https://github.com/o/r"

    assert _finish_core(MergeOutcome("merge_failed", _FIELDS), target=url) == (
        1,
        True,
    )
    mocks.apply_final_label.assert_called_once_with(
        url, "fixing_ci", "merge_failed", 42
    )
    mocks.build_failure_comment.assert_called_once_with(
        url, title="Auto-merge", kind="Failed", fields=_FIELDS
    )
    mocks.post_issue_comment.assert_called_once_with(url, 42, "comment body")


def test_core_does_not_log_banner(mocks: _Mocks) -> None:
    _finish_core(MergeOutcome("merge_failed", _FIELDS))

    mocks.log_failure_banner.assert_not_called()


def test_finish_auto_merge_returns_int(mocks: _Mocks) -> None:
    result = _finish(MergeOutcome("merged"))

    assert isinstance(result, int)
    assert result == 0
