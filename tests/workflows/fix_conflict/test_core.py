"""Tests for the fix_conflict workflow (rebase + poll + label transition)."""

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflow_steps.rebase import (
    BRANCH_MOVED_NEXT_STEP,
    BRANCH_MOVED_REASON,
    RebaseOutcome,
)
from mcp_coder.workflows.fix_conflict.core import run_fix_conflict_workflow

STEPS = "mcp_coder.workflows.fix_conflict.steps"
BRANCH_LOOKUP = "mcp_coder.workflow_steps.branch.get_current_branch_name"
POST_COMMENT = "mcp_coder.workflow_steps.notices.post_issue_comment"
APPLY_FINAL_LABEL = "mcp_coder.workflow_utils.runtime.apply_final_label"
MERGE_FINISH = "mcp_coder.workflow_steps.merge_finish"
_REBASE_MODULE = "mcp_coder.workflow_steps.rebase.git_only"
_HANDLE_FAILURE = "mcp_coder.workflow_utils.failure_handling.handle_workflow_failure"
_BRANCH_HEAD = "mcp_coder.workflow_utils.failure_handling._branch_head"
PROJECT_DIR = Path("/fake/project")
BRANCH_NAME = "123-fix-something"
PROVIDER = "claude"
_OK_OUTCOME = RebaseOutcome("ok", "main", "abc1234")
_BRANCH_MOVED_OUTCOME = RebaseOutcome("branch_moved", "main", "abc1234")
_SHA_PRE = "a" * 40
_SHA_POST = "b" * 40
_SHA_POST2 = "c" * 40
_SHA_REMOTE = "d" * 40
_NO_PR: list[list[dict[str, Any]]] = [[]] * 6
_SECOND_ROUND = (
    "PR still conflicting after the push; the base branch moved during the run "
    "- starting a second rebase round"
)


@dataclass
class _Mocks:
    rebase: MagicMock
    handle: MagicMock
    label: MagicMock
    sleep: MagicMock
    post: MagicMock
    merged_cls: MagicMock
    lookup: MagicMock
    merged_label: MagicMock
    remote: MagicMock


@contextmanager
def _patched(
    mergeable_states: list[list[dict[str, Any]]],
    outcome: RebaseOutcome = _OK_OUTCOME,
    branch: str | None = BRANCH_NAME,
    outcomes: list[RebaseOutcome] | None = None,
    heads: list[str | None] | None = None,
) -> Iterator[_Mocks]:
    """Patch every external dependency used by run_fix_conflict_workflow.

    ``mergeable_states`` is the sequence of ``find_pull_request_by_head``
    return values, one per poll attempt. ``outcome`` is every rebase round's
    return value; ``outcomes``, when given, is one value per round instead.
    ``heads`` is the sequence of HEAD SHAs ``head_sha`` reads (default:
    ``_SHA_PRE`` then ``_SHA_POST`` on every later read).
    ``handle`` receives both deliberate failures (category
    ``pr_merge_conflict``) and crashes (``merge_conflict_failed``).
    ``lookup`` is the merged-PR lookup (finds nothing by default),
    ``merged_label`` the ``merged`` label write, ``remote`` the
    ``origin/<branch>`` SHA read (None by default).
    """
    pr_manager = MagicMock()
    pr_manager.find_pull_request_by_head.side_effect = mergeable_states
    merged_manager = MagicMock()
    merged_manager.find_merged_pr_by_head_sha.return_value = None
    rebase_kwargs: dict[str, Any] = (
        {"side_effect": outcomes} if outcomes is not None else {"return_value": outcome}
    )
    head_values = iter(heads if heads is not None else [_SHA_PRE])
    with (
        patch(BRANCH_LOOKUP, return_value=branch),
        patch(f"{STEPS}.rebase_with_llm_fallback", **rebase_kwargs) as rebase,
        patch(f"{_REBASE_MODULE}.PullRequestManager", return_value=pr_manager),
        patch(f"{STEPS}.PullRequestManager", return_value=merged_manager) as merged,
        patch(f"{STEPS}.get_remote_branch_commit_sha", return_value=None) as remote,
        patch(f"{STEPS}.apply_final_label", return_value=0) as merged_label,
        patch(
            f"{STEPS}.get_latest_commit_sha",
            side_effect=lambda _dir: next(
                head_values, None if heads is not None else _SHA_POST
            ),
        ),
        patch(_HANDLE_FAILURE) as handle,
        patch(APPLY_FINAL_LABEL, return_value=0) as label,
        patch(f"{_REBASE_MODULE}.time.sleep") as sleep,
        patch(_BRANCH_HEAD, return_value=(BRANCH_NAME, "abc1234")),
        patch(POST_COMMENT) as post,
    ):
        yield _Mocks(
            rebase=rebase,
            handle=handle,
            label=label,
            sleep=sleep,
            post=post,
            merged_cls=merged,
            lookup=merged_manager.find_merged_pr_by_head_sha,
            merged_label=merged_label,
            remote=remote,
        )


@pytest.mark.parametrize(
    (
        "states",
        "outcome",
        "verdict",
        "message",
        "present",
        "absent",
        "expected_sleeps",
    ),
    [
        pytest.param(
            [[{"mergeable_state": "dirty"}]],
            RebaseOutcome("conflict", "main", "abc1234", ("a.py", "b.py")),
            "still conflicting",
            "still conflicting - rebase stopped on conflicts",
            [
                "**Reason:** rebase stopped on conflicts",
                "**Base:** main",
                "**Likely conflicting files:** a.py, b.py",
            ],
            [],
            0,
            id="dirty",
        ),
        pytest.param(
            [[]] * 6,
            RebaseOutcome("ok", "main", "abc1234"),
            "no open PR found for branch",
            "no open PR found for branch",
            [],
            ["**Reason:**"],
            5,
            id="no_pr",
        ),
        pytest.param(
            [[{"mergeable_state": "unknown"}]] * 6,
            RebaseOutcome("push_failed", "main", "abc1234"),
            "mergeable state unknown, rebase did not complete",
            "mergeable state unknown, rebase did not complete - push failed",
            ["**Reason:** push failed"],
            [],
            5,
            id="unknown_failed_rebase",
        ),
        pytest.param(
            [[{"mergeable_state": "dirty"}]],
            RebaseOutcome("dirty_tree", files=("uv.lock",)),
            "still conflicting",
            "still conflicting - uncommitted changes in the working tree",
            [
                "**Reason:** uncommitted changes in the working tree",
                "**Uncommitted files:** uv.lock",
            ],
            ["**Base:**", "**Likely conflicting files:**"],
            0,
            id="dirty_tree",
        ),
        pytest.param(
            [[{"mergeable_state": "dirty"}]],
            RebaseOutcome(
                "conflict",
                "main",
                "abc1234",
                ("a.py",),
                llm_detail="markers remain in a.py",
            ),
            "still conflicting",
            "still conflicting - rebase stopped on conflicts - markers remain in a.py",
            [
                "**Reason:** rebase stopped on conflicts",
                "**LLM rebase:** markers remain in a.py",
            ],
            ["**Reason:** rebase stopped on conflicts - "],
            0,
            id="llm_detail",
        ),
        pytest.param(
            [[{"mergeable_state": "dirty"}]],
            _BRANCH_MOVED_OUTCOME,
            "still conflicting",
            "still conflicting - origin/123-fix-something has commits "
            "this checkout does not have",
            [
                f"**Reason:** {BRANCH_MOVED_REASON}",
                f"**Next step:** {BRANCH_MOVED_NEXT_STEP}",
            ],
            [],
            0,
            id="branch_moved",
        ),
    ],
)
def test_unresolved_outcomes_go_to_pr_merge_conflict(
    states: list[list[dict[str, Any]]],
    outcome: RebaseOutcome,
    verdict: str,
    message: str,
    present: list[str],
    absent: list[str],
    expected_sleeps: int,
) -> None:
    with _patched(states, outcome) as mocks:
        result = run_fix_conflict_workflow(PROJECT_DIR, PROVIDER)

    assert result == 1
    mocks.handle.assert_called_once()
    failure = mocks.handle.call_args[0][0]
    assert failure.category == "pr_merge_conflict"
    assert failure.stage == "Merge-conflict verdict"
    assert failure.message == message
    comment = mocks.handle.call_args[0][1]
    assert comment.splitlines()[0] == "## ❌ Fix Conflict Failed"
    assert f"**Verdict:** {verdict}\n" in comment + "\n"
    assert "**Stage:**" not in comment
    assert "**Error:**" not in comment
    assert any(line.startswith("**Elapsed:** ") for line in comment.splitlines())
    for text in present:
        assert text in comment
    for text in absent:
        assert text not in comment
    kwargs = mocks.handle.call_args.kwargs
    assert kwargs["from_label_id"] == "fixing_merge_conflict"
    assert kwargs["update_issue_labels"] is True
    assert kwargs["post_issue_comments"] is True
    mocks.label.assert_not_called()
    assert mocks.sleep.call_count == expected_sleeps


@pytest.mark.parametrize(
    ("outcome", "verdict", "reason"),
    [
        pytest.param(
            RebaseOutcome(
                "conflict",
                "main",
                "abc1234",
                ("a.py",),
                llm_detail="Verification checks failed to run: timeout; "
                "pre-rebase state restored",
                check_problem="could_not_run",
            ),
            "checks could not run, branch reset",
            "checks could not run after the LLM rebase",
            id="verification_could_not_run",
        ),
        pytest.param(
            RebaseOutcome(
                "conflict",
                "main",
                "abc1234",
                ("a.py",),
                llm_detail="Baseline checks failed to run: pytest crashed",
                check_problem="could_not_run",
            ),
            "checks could not run, branch reset",
            "checks could not run after the LLM rebase",
            id="baseline_could_not_run",
        ),
        pytest.param(
            RebaseOutcome(
                "rebase_failed",
                "main",
                "abc1234",
                llm_detail="2 unfixed regression(s); pre-rebase state restored",
                check_problem="still_failing",
            ),
            "checks still fail, branch reset",
            "checks still fail after the LLM's fixes",
            id="still_failing",
        ),
    ],
)
def test_check_problem_outcomes_name_the_check_problem(
    outcome: RebaseOutcome, verdict: str, reason: str
) -> None:
    with _patched([[{"mergeable_state": "dirty"}]], outcome) as mocks:
        result = run_fix_conflict_workflow(PROJECT_DIR, PROVIDER)

    assert result == 1
    mocks.handle.assert_called_once()
    failure = mocks.handle.call_args[0][0]
    assert failure.category == "pr_merge_conflict"
    assert failure.message.startswith(verdict)
    assert reason in failure.message
    comment = mocks.handle.call_args[0][1]
    assert f"**Verdict:** {verdict}\n" in comment + "\n"
    assert f"**Reason:** {reason}\n" in comment + "\n"
    verdict_lines = [
        line
        for line in comment.splitlines()
        if line.startswith(("**Verdict:**", "**Reason:**"))
    ]
    for text in ("still conflicting", "rebase stopped on conflicts"):
        assert text not in failure.message
        assert all(text not in line for line in verdict_lines)
    mocks.label.assert_not_called()


@pytest.mark.parametrize(
    ("states", "expected_sleeps"),
    [
        pytest.param([[{"mergeable_state": "clean"}]], 0, id="clean"),
        pytest.param([[{"mergeable_state": "unknown"}]] * 6, 5, id="unknown_ok"),
    ],
)
def test_settled_or_self_healing_outcomes_go_to_pr_created(
    states: list[list[dict[str, Any]]], expected_sleeps: int
) -> None:
    with _patched(states) as mocks:
        result = run_fix_conflict_workflow(PROJECT_DIR, PROVIDER)

    assert result == 0
    mocks.label.assert_called_once_with(
        PROJECT_DIR, "fixing_merge_conflict", "pr_created"
    )
    mocks.handle.assert_not_called()
    assert mocks.sleep.call_count == expected_sleeps


def _second_round_lines(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.getMessage() == _SECOND_ROUND]


def test_dirty_after_ok_rebase_retries_once_and_resolves(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(OUTPUT)
    second = RebaseOutcome("ok", "main", "def5678")
    with _patched(
        [[{"mergeable_state": "dirty"}], [{"mergeable_state": "clean"}]],
        outcomes=[_OK_OUTCOME, second],
    ) as mocks:
        result = run_fix_conflict_workflow(PROJECT_DIR, PROVIDER)

    assert result == 0
    assert mocks.rebase.call_count == 2
    mocks.label.assert_called_once_with(
        PROJECT_DIR, "fixing_merge_conflict", "pr_created"
    )
    mocks.handle.assert_not_called()
    assert _second_round_lines(caplog) == [_SECOND_ROUND]


def test_dirty_after_both_rounds_goes_to_pr_merge_conflict(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(OUTPUT)
    with _patched([[{"mergeable_state": "dirty"}]] * 3) as mocks:
        result = run_fix_conflict_workflow(PROJECT_DIR, PROVIDER)

    assert result == 1
    assert mocks.rebase.call_count == 2
    mocks.handle.assert_called_once()
    failure = mocks.handle.call_args[0][0]
    assert failure.category == "pr_merge_conflict"
    assert failure.message == "still conflicting"
    mocks.label.assert_not_called()
    assert _second_round_lines(caplog) == [_SECOND_ROUND]


def test_clean_after_ok_rebase_has_no_second_round(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(OUTPUT)
    with _patched([[{"mergeable_state": "clean"}]]) as mocks:
        result = run_fix_conflict_workflow(PROJECT_DIR, PROVIDER)

    assert result == 0
    mocks.rebase.assert_called_once()
    assert not _second_round_lines(caplog)


def test_dirty_after_not_ok_rebase_has_no_second_round(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(OUTPUT)
    with _patched(
        [[{"mergeable_state": "dirty"}]],
        RebaseOutcome("conflict", "main", "abc1234", ("a.py",)),
    ) as mocks:
        result = run_fix_conflict_workflow(PROJECT_DIR, PROVIDER)

    assert result == 1
    mocks.rebase.assert_called_once()
    assert not _second_round_lines(caplog)


def test_auto_merge_after_successful_retry_runs_once() -> None:
    with (
        _patched(
            [[{"mergeable_state": "dirty"}], [{"mergeable_state": "clean"}]]
        ) as mocks,
        patch(f"{MERGE_FINISH}.resolve_merge_issue_number", return_value=123),
        patch(f"{MERGE_FINISH}.run_auto_merge") as mock_merge,
        patch(f"{MERGE_FINISH}.finish_auto_merge", return_value=0) as mock_finish,
    ):
        result = run_fix_conflict_workflow(PROJECT_DIR, PROVIDER, auto_merge=True)

    assert result == 0
    assert mocks.rebase.call_count == 2
    mock_merge.assert_called_once_with(PROJECT_DIR, BRANCH_NAME)
    mock_finish.assert_called_once()
    mocks.label.assert_not_called()
    mocks.handle.assert_not_called()


@pytest.mark.parametrize("finish_code", [0, 1])
def test_auto_merge_success_path_runs_helper_chain(finish_code: int) -> None:
    calls = MagicMock()
    with (
        _patched([[{"mergeable_state": "clean"}]]) as mocks,
        patch(
            f"{MERGE_FINISH}.resolve_merge_issue_number", return_value=123
        ) as mock_resolve,
        patch(f"{MERGE_FINISH}.run_auto_merge") as mock_merge,
        patch(
            f"{MERGE_FINISH}.finish_auto_merge", return_value=finish_code
        ) as mock_finish,
    ):
        calls.attach_mock(mock_resolve, "resolve")
        calls.attach_mock(mock_merge, "merge")
        result = run_fix_conflict_workflow(PROJECT_DIR, PROVIDER, auto_merge=True)

    assert result == finish_code
    assert [c[0] for c in calls.mock_calls] == ["resolve", "merge"]
    mock_resolve.assert_called_once_with(PROJECT_DIR, BRANCH_NAME)
    mock_merge.assert_called_once_with(PROJECT_DIR, BRANCH_NAME)
    mock_finish.assert_called_once_with(
        PROJECT_DIR,
        mock_merge.return_value,
        from_label_id="fixing_merge_conflict",
        issue_number=123,
        update_issue_labels=True,
        post_issue_comments=True,
    )
    mocks.label.assert_not_called()
    mocks.handle.assert_not_called()


def test_auto_merge_verdict_path_skips_helper() -> None:
    with (
        _patched(
            [[{"mergeable_state": "dirty"}]],
            RebaseOutcome("conflict", "main", "abc1234", ("a.py",)),
        ) as mocks,
        patch(f"{MERGE_FINISH}.resolve_merge_issue_number") as mock_resolve,
        patch(f"{MERGE_FINISH}.run_auto_merge") as mock_merge,
        patch(f"{MERGE_FINISH}.finish_auto_merge") as mock_finish,
    ):
        result = run_fix_conflict_workflow(PROJECT_DIR, PROVIDER, auto_merge=True)

    assert result == 1
    mocks.handle.assert_called_once()
    assert mocks.handle.call_args[0][0].category == "pr_merge_conflict"
    mocks.label.assert_not_called()
    mock_resolve.assert_not_called()
    mock_merge.assert_not_called()
    mock_finish.assert_not_called()


def test_auto_merge_off_does_not_call_helper() -> None:
    with (
        _patched([[{"mergeable_state": "clean"}]]) as mocks,
        patch(f"{MERGE_FINISH}.run_auto_merge") as mock_merge,
        patch(f"{MERGE_FINISH}.finish_auto_merge") as mock_finish,
    ):
        result = run_fix_conflict_workflow(PROJECT_DIR, PROVIDER, auto_merge=False)

    assert result == 0
    mocks.label.assert_called_once_with(
        PROJECT_DIR, "fixing_merge_conflict", "pr_created"
    )
    mock_merge.assert_not_called()
    mock_finish.assert_not_called()


def test_passes_llm_args_to_fallback_helper() -> None:
    with _patched([[{"mergeable_state": "clean"}]]) as mocks:
        result = run_fix_conflict_workflow(
            PROJECT_DIR, PROVIDER, "mcp.json", "settings.json"
        )

    assert result == 0
    mocks.rebase.assert_called_once_with(
        PROJECT_DIR, PROVIDER, "mcp.json", "settings.json"
    )


def test_final_label_failure_returns_1_without_net() -> None:
    with _patched([[{"mergeable_state": "clean"}]]) as mocks:
        mocks.label.return_value = 1
        result = run_fix_conflict_workflow(PROJECT_DIR, PROVIDER)

    assert result == 1
    mocks.label.assert_called_once()
    mocks.handle.assert_not_called()


def test_branch_moved_verdict_adds_next_step_without_second_comment() -> None:
    with _patched([[{"mergeable_state": "dirty"}]], _BRANCH_MOVED_OUTCOME) as mocks:
        result = run_fix_conflict_workflow(PROJECT_DIR, PROVIDER)

    assert result == 1
    mocks.handle.assert_called_once()
    assert mocks.handle.call_args[0][0].message == (
        f"still conflicting - origin/{BRANCH_NAME} has commits this checkout "
        "does not have"
    )
    assert f"**Next step:** {BRANCH_MOVED_NEXT_STEP}" in mocks.handle.call_args[0][1]
    mocks.post.assert_not_called()


def test_other_reason_verdict_has_no_next_step() -> None:
    with _patched(
        [[{"mergeable_state": "dirty"}]],
        RebaseOutcome("conflict", "main", "abc1234", ("a.py",)),
    ) as mocks:
        result = run_fix_conflict_workflow(PROJECT_DIR, PROVIDER)

    assert result == 1
    assert "**Next step:**" not in mocks.handle.call_args[0][1]
    mocks.post.assert_not_called()


def test_branch_moved_without_verdict_comments_and_goes_to_pr_created() -> None:
    llm_detail = "Branch check failed; nothing pushed; pre-rebase state restored"
    with _patched(
        [[{"mergeable_state": "clean"}]],
        RebaseOutcome("branch_moved", "main", "abc1234", llm_detail=llm_detail),
    ) as mocks:
        result = run_fix_conflict_workflow(PROJECT_DIR, PROVIDER)

    assert result == 0
    mocks.post.assert_called_once()
    project_dir, issue_number, comment = mocks.post.call_args[0]
    assert project_dir == PROJECT_DIR
    assert issue_number == 123
    assert comment.splitlines()[0] == "## ❌ Fix Conflict Failed"
    assert "**Stage:** Rebase" in comment
    assert f"**Reason:** {BRANCH_MOVED_REASON}" in comment
    assert f"**LLM rebase:** {llm_detail}" in comment
    assert f"**Next step:** {BRANCH_MOVED_NEXT_STEP}" in comment
    mocks.label.assert_called_once_with(
        PROJECT_DIR, "fixing_merge_conflict", "pr_created"
    )
    mocks.handle.assert_not_called()


def test_branch_moved_without_verdict_comments_before_auto_merge() -> None:
    calls = MagicMock()
    with (
        _patched([[{"mergeable_state": "clean"}]], _BRANCH_MOVED_OUTCOME) as mocks,
        patch(f"{MERGE_FINISH}.resolve_merge_issue_number", return_value=123),
        patch(f"{MERGE_FINISH}.run_auto_merge") as mock_merge,
        patch(f"{MERGE_FINISH}.finish_auto_merge", return_value=0),
    ):
        calls.attach_mock(mocks.post, "comment")
        calls.attach_mock(mock_merge, "merge")
        result = run_fix_conflict_workflow(PROJECT_DIR, PROVIDER, auto_merge=True)

    assert result == 0
    assert [c[0] for c in calls.mock_calls] == ["comment", "merge"]


def test_branch_moved_on_branch_without_issue_number_skips_comment() -> None:
    with _patched(
        [[{"mergeable_state": "clean"}]], _BRANCH_MOVED_OUTCOME, branch="no-number"
    ) as mocks:
        result = run_fix_conflict_workflow(PROJECT_DIR, PROVIDER)

    assert result == 0
    mocks.post.assert_not_called()
    mocks.label.assert_called_once_with(
        PROJECT_DIR, "fixing_merge_conflict", "pr_created"
    )


def test_settled_ok_rebase_posts_no_comment() -> None:
    with _patched([[{"mergeable_state": "clean"}]]) as mocks:
        result = run_fix_conflict_workflow(PROJECT_DIR, PROVIDER)

    assert result == 0
    mocks.post.assert_not_called()


def test_no_current_branch_returns_1_without_rebase() -> None:
    with _patched([[{"mergeable_state": "clean"}]], branch=None) as mocks:
        result = run_fix_conflict_workflow(PROJECT_DIR, PROVIDER)

    assert result == 1
    mocks.rebase.assert_not_called()
    mocks.handle.assert_not_called()
    mocks.label.assert_not_called()


def test_unexpected_exception_is_caught_and_returns_1() -> None:
    with (
        patch(BRANCH_LOOKUP, side_effect=RuntimeError("boom")),
        patch(_HANDLE_FAILURE) as mock_shared,
        patch(_BRANCH_HEAD, return_value=("feat", "abc1234")),
    ):
        result = run_fix_conflict_workflow(PROJECT_DIR, PROVIDER)

    assert result == 1
    mock_shared.assert_called_once()
    netted_failure = mock_shared.call_args[0][0]
    assert netted_failure.category == "merge_conflict_failed"
    comment = mock_shared.call_args[0][1]
    assert comment.splitlines()[0] == "## ❌ Fix Conflict Crashed"


def test_system_exit_is_netted_and_reraised() -> None:
    with (
        patch(BRANCH_LOOKUP, side_effect=SystemExit(1)),
        patch(_HANDLE_FAILURE) as mock_shared,
    ):
        with pytest.raises(SystemExit):
            run_fix_conflict_workflow(PROJECT_DIR, PROVIDER)

    mock_shared.assert_called_once()
    netted_failure = mock_shared.call_args[0][0]
    assert netted_failure.category == "merge_conflict_failed"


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
