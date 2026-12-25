"""Tests for the fix_conflict workflow ending a merged PR as merged."""

import logging
from typing import Any
from unittest.mock import patch

import pytest

from mcp_coder.workflow_steps.rebase import RebaseOutcome
from mcp_coder.workflows.fix_conflict.core import run_fix_conflict_workflow
from tests.workflows.fix_conflict._core_helpers import (
    _NO_PR,
    _OK_OUTCOME,
    _SHA_POST,
    _SHA_POST2,
    _SHA_PRE,
    _SHA_REMOTE,
    BRANCH_NAME,
    MERGE_FINISH,
    PROJECT_DIR,
    PROVIDER,
    _Mocks,
    _patched,
)


def _hit_on(*hits: str) -> Any:
    """Merged-PR lookup side effect: PR #42 for ``hits``, else nothing."""
    return lambda sha: 42 if sha in hits else None


def _assert_ended_as_merged(mocks: _Mocks, result: int) -> None:
    assert result == 0
    mocks.merged_label.assert_called_once_with(
        PROJECT_DIR, "fixing_merge_conflict", "merged", 123
    )
    mocks.handle.assert_not_called()
    mocks.label.assert_not_called()


@pytest.mark.parametrize(
    "outcome",
    [
        pytest.param(_OK_OUTCOME, id="ok"),
        pytest.param(RebaseOutcome("push_failed", "main", "abc1234"), id="push_failed"),
    ],
)
def test_no_open_pr_but_merged_pr_ends_as_merged(outcome: RebaseOutcome) -> None:
    with (
        _patched(_NO_PR, outcome) as mocks,
        patch(f"{MERGE_FINISH}.resolve_merge_issue_number") as mock_resolve,
        patch(f"{MERGE_FINISH}.run_auto_merge") as mock_merge,
    ):
        mocks.lookup.side_effect = _hit_on(_SHA_POST)
        result = run_fix_conflict_workflow(PROJECT_DIR, PROVIDER, auto_merge=True)

    _assert_ended_as_merged(mocks, result)
    mock_resolve.assert_not_called()
    mock_merge.assert_not_called()


def test_merged_pr_found_by_remote_branch_sha() -> None:
    with _patched(_NO_PR) as mocks:
        mocks.remote.return_value = _SHA_REMOTE
        mocks.lookup.side_effect = _hit_on(_SHA_REMOTE)
        result = run_fix_conflict_workflow(PROJECT_DIR, PROVIDER)

    _assert_ended_as_merged(mocks, result)
    mocks.remote.assert_called_once_with(PROJECT_DIR, BRANCH_NAME)
    assert [c.args[0] for c in mocks.lookup.call_args_list] == [
        _SHA_PRE,
        _SHA_POST,
        _SHA_REMOTE,
    ]


def test_merged_pr_found_by_pre_rebase_sha() -> None:
    with _patched(_NO_PR) as mocks:
        mocks.lookup.side_effect = _hit_on(_SHA_PRE)
        result = run_fix_conflict_workflow(PROJECT_DIR, PROVIDER)

    _assert_ended_as_merged(mocks, result)
    assert [c.args[0] for c in mocks.lookup.call_args_list] == [_SHA_PRE]


def test_dirty_then_no_open_pr_finds_merged_pr_by_second_round_head() -> None:
    with _patched(
        [[{"mergeable_state": "dirty"}], *_NO_PR],
        heads=[_SHA_PRE, _SHA_POST, _SHA_POST2],
    ) as mocks:
        mocks.lookup.side_effect = _hit_on(_SHA_POST2)
        result = run_fix_conflict_workflow(PROJECT_DIR, PROVIDER)

    _assert_ended_as_merged(mocks, result)
    assert mocks.rebase.call_count == 2
    assert [c.args[0] for c in mocks.lookup.call_args_list] == [
        _SHA_PRE,
        _SHA_POST,
        _SHA_POST2,
    ]


def test_merged_pr_on_branch_without_issue_number_skips_label(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with _patched(_NO_PR, branch="no-number") as mocks:
        mocks.lookup.side_effect = _hit_on(_SHA_POST)
        result = run_fix_conflict_workflow(PROJECT_DIR, PROVIDER)

    assert result == 0
    mocks.merged_label.assert_not_called()
    mocks.label.assert_not_called()
    mocks.handle.assert_not_called()
    assert "No issue number in branch no-number - merged label skipped" in [
        r.getMessage() for r in caplog.records if r.levelno == logging.WARNING
    ]


def test_failed_lookup_for_one_sha_another_finds_merged_pr() -> None:
    def lookup(sha: str) -> int | None:
        if sha == _SHA_PRE:
            raise RuntimeError("boom")
        return 42

    with _patched(_NO_PR) as mocks:
        mocks.lookup.side_effect = lookup
        result = run_fix_conflict_workflow(PROJECT_DIR, PROVIDER)

    _assert_ended_as_merged(mocks, result)


@pytest.mark.parametrize(
    "lookup",
    [
        pytest.param(RuntimeError("boom"), id="all_fail"),
        pytest.param(None, id="none_found"),
    ],
)
def test_no_merged_pr_found_goes_to_pr_merge_conflict(lookup: Any) -> None:
    with _patched(_NO_PR) as mocks:
        mocks.remote.return_value = _SHA_REMOTE
        mocks.lookup.side_effect = lookup
        result = run_fix_conflict_workflow(PROJECT_DIR, PROVIDER)

    assert result == 1
    assert mocks.lookup.call_count == 3
    mocks.handle.assert_called_once()
    failure = mocks.handle.call_args[0][0]
    assert failure.category == "pr_merge_conflict"
    assert failure.message == "no open PR found for branch"
    mocks.merged_label.assert_not_called()


def test_no_sha_available_skips_lookup() -> None:
    with _patched(_NO_PR, heads=[]) as mocks:
        result = run_fix_conflict_workflow(PROJECT_DIR, PROVIDER)

    assert result == 1
    mocks.merged_cls.assert_not_called()
    mocks.lookup.assert_not_called()
    assert mocks.handle.call_args[0][0].message == "no open PR found for branch"


def test_merged_label_failure_returns_1() -> None:
    with _patched(_NO_PR) as mocks:
        mocks.lookup.side_effect = _hit_on(_SHA_POST)
        mocks.merged_label.return_value = 1
        result = run_fix_conflict_workflow(PROJECT_DIR, PROVIDER)

    assert result == 1
    mocks.merged_label.assert_called_once()
    mocks.handle.assert_not_called()
    mocks.label.assert_not_called()
