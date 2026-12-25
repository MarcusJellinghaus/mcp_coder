"""Tests for the steps of the fix_conflict workflow."""

import logging
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.mcp_workspace_github import GitHubRateLimitError
from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflow_steps.rebase import (
    BRANCH_MOVED_NEXT_STEP,
    BRANCH_MOVED_REASON,
    LlmRebaseStats,
    RebaseOutcome,
)
from mcp_coder.workflow_utils.runtime import RunContext
from mcp_coder.workflows.fix_conflict.definition import FIX_CONFLICT
from mcp_coder.workflows.fix_conflict.steps import (
    end_as_merged,
    find_merged_pr,
    head_sha,
    log_end_line,
    log_second_round,
    merge_verdict,
    verdict_abort,
    verdict_for,
)

STEPS = "mcp_coder.workflows.fix_conflict.steps"
PROJECT_DIR = Path("/fake/project")
BRANCH = "123-fix-something"
SHA = "a" * 40
SHA_B = "b" * 40
SHA_C = "c" * 40
_OK = RebaseOutcome("ok", "main", "abc1234")
_FAILED = RebaseOutcome("push_failed", "main", "abc1234")
_COULD_NOT_RUN = RebaseOutcome(
    "conflict",
    "main",
    "abc1234",
    ("a.py",),
    llm_detail="Verification checks failed to run: timeout; pre-rebase state restored",
    check_problem="could_not_run",
)
_STILL_FAILING = RebaseOutcome(
    "rebase_failed",
    "main",
    "abc1234",
    llm_detail="2 unfixed regression(s); pre-rebase state restored",
    check_problem="still_failing",
)

PhaseLines = Callable[[], list[dict[str, str]]]


def _run(
    *,
    auto_merge: bool = False,
    start_time: float = 1000.0,
    update_issue_labels: bool = True,
) -> RunContext:
    return RunContext(
        project_dir=PROJECT_DIR,
        issue_number=None,
        provider="claude",
        mcp_config=None,
        settings_file=None,
        update_issue_labels=update_issue_labels,
        post_issue_comments=True,
        start_time=start_time,
        definition=FIX_CONFLICT,
        auto_merge=auto_merge,
    )


@pytest.mark.parametrize(
    ("state", "outcome", "expected"),
    [
        ("dirty", _OK, "still conflicting"),
        ("dirty", _FAILED, "still conflicting"),
        ("dirty", _COULD_NOT_RUN, "checks could not run, branch reset"),
        ("dirty", _STILL_FAILING, "checks still fail, branch reset"),
        (None, _OK, "no open PR found for branch"),
        ("unknown", _FAILED, "mergeable state unknown, rebase did not complete"),
        ("unknown", _OK, None),
        ("clean", _OK, None),
        ("clean", _FAILED, None),
        ("blocked", _OK, None),
    ],
)
def test_verdict_for(
    state: str | None, outcome: RebaseOutcome, expected: str | None
) -> None:
    assert verdict_for(state, outcome) == expected


@pytest.mark.parametrize(
    ("outcome", "expected"),
    [
        pytest.param(
            _COULD_NOT_RUN,
            "checks could not run, branch reset FAILED",
            id="could_not_run",
        ),
        pytest.param(
            _STILL_FAILING,
            "checks still fail, branch reset FAILED",
            id="still_failing",
        ),
    ],
)
def test_verdict_for_check_problem_with_failed_restore(
    outcome: RebaseOutcome, expected: str
) -> None:
    detail = (outcome.llm_detail or "").replace(
        "; pre-rebase state restored",
        "; restoring pre-rebase state FAILED (see log)",
    )
    failed_restore = replace(outcome, llm_detail=detail)

    verdict = verdict_for("dirty", failed_restore)

    assert verdict == expected
    assert verdict is not None
    assert not verdict.endswith("branch reset")


@pytest.mark.parametrize(
    ("state", "retry", "verdict", "status"),
    [
        ("dirty", False, "still conflicting", "error"),
        ("dirty", True, "still conflicting", "ok"),
        ("clean", False, None, "ok"),
    ],
)
def test_merge_verdict_phase(
    phase_lines: PhaseLines,
    state: str,
    retry: bool,
    verdict: str | None,
    status: str,
) -> None:
    with (
        patch(f"{STEPS}.poll_mergeable_state", return_value=state) as poll,
        patch(f"{STEPS}.find_merged_pr") as find,
    ):
        assert merge_verdict(_run(), BRANCH, _OK, [SHA], retry=retry) == (
            state,
            verdict,
            None,
        )

    poll.assert_called_once_with(PROJECT_DIR, BRANCH)
    find.assert_not_called()
    selected = [line for line in phase_lines() if line["phase"] == "merge_verdict"]
    assert [line["event"] for line in selected] == ["start", "end"]
    assert selected[1]["status"] == status


@pytest.mark.parametrize(
    ("merged", "expected", "status"),
    [
        (7, (None, None, 7), "ok"),
        (None, (None, "no open PR found for branch", None), "error"),
    ],
)
def test_merge_verdict_no_open_pr_looks_up_merged_pr(
    phase_lines: PhaseLines,
    merged: int | None,
    expected: tuple[str | None, str | None, int | None],
    status: str,
) -> None:
    with (
        patch(f"{STEPS}.poll_mergeable_state", return_value=None),
        patch(f"{STEPS}.find_merged_pr", return_value=merged) as find,
    ):
        assert merge_verdict(_run(), BRANCH, _OK, [SHA, SHA_B]) == expected

    find.assert_called_once_with(PROJECT_DIR, BRANCH, [SHA, SHA_B])
    selected = [line for line in phase_lines() if line["phase"] == "merge_verdict"]
    assert [line["event"] for line in selected] == ["start", "end"]
    assert selected[1]["status"] == status


def _find(
    shas: list[str | None],
    *,
    remote: str | None = None,
    lookups: object = None,
) -> tuple[int | None, MagicMock, MagicMock]:
    """Run find_merged_pr; return its result, the manager class and the lookup."""
    manager = MagicMock()
    if isinstance(lookups, list):
        manager.find_merged_pr_by_head_sha.side_effect = lookups
    else:
        manager.find_merged_pr_by_head_sha.return_value = lookups
    with (
        patch(f"{STEPS}.PullRequestManager", return_value=manager) as cls,
        patch(f"{STEPS}.get_remote_branch_commit_sha", return_value=remote) as rem,
    ):
        result = find_merged_pr(PROJECT_DIR, BRANCH, shas)
    rem.assert_called_once_with(PROJECT_DIR, BRANCH)
    return result, cls, manager.find_merged_pr_by_head_sha


def _looked_up(lookup: MagicMock) -> list[str]:
    return [c.args[0] for c in lookup.call_args_list]


def test_find_merged_pr_deduplicates_and_skips_none() -> None:
    result, cls, lookup = _find([SHA, None, SHA, SHA_B])

    assert result is None
    assert _looked_up(lookup) == [SHA, SHA_B]
    cls.assert_called_with(project_dir=PROJECT_DIR)


def test_find_merged_pr_adds_remote_branch_sha() -> None:
    result, _, lookup = _find([SHA, SHA_B], remote=SHA)
    assert result is None
    assert _looked_up(lookup) == [SHA, SHA_B]

    result, _, lookup = _find([SHA], remote=SHA_C, lookups=[None, 4])
    assert result == 4
    assert _looked_up(lookup) == [SHA, SHA_C]


def test_find_merged_pr_first_hit_wins() -> None:
    result, _, lookup = _find([SHA, SHA_B], remote=SHA_C, lookups=[None, 5, 9])

    assert result == 5
    assert _looked_up(lookup) == [SHA, SHA_B]


def test_find_merged_pr_skips_failed_lookup_with_warning(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.WARNING)

    result, _, lookup = _find([SHA, SHA_B], lookups=[RuntimeError("boom"), 5])

    assert result == 5
    assert _looked_up(lookup) == [SHA, SHA_B]
    assert [(r.levelno, r.getMessage()) for r in caplog.records] == [
        (logging.WARNING, "Merged-PR lookup failed for aaaaaaa: boom")
    ]


def test_find_merged_pr_all_lookups_fail_returns_none() -> None:
    result, _, _ = _find([SHA, SHA_B], lookups=[RuntimeError("a"), RuntimeError("b")])

    assert result is None


def test_find_merged_pr_rate_limit_propagates() -> None:
    with pytest.raises(GitHubRateLimitError):
        _find([SHA, SHA_B], lookups=[GitHubRateLimitError("limited"), 5])


def test_find_merged_pr_without_sha_makes_no_github_call() -> None:
    result, cls, _ = _find([None, None])

    assert result is None
    cls.assert_not_called()


def test_end_as_merged_applies_merged_label(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(OUTPUT)
    with patch(f"{STEPS}.apply_final_label", return_value=1) as label:
        assert end_as_merged(_run(), BRANCH, 42) == 1

    label.assert_called_once_with(PROJECT_DIR, "fixing_merge_conflict", "merged", 123)
    assert "Fix conflict: PR #42 is already merged" in [
        r.getMessage() for r in caplog.records
    ]


def test_end_as_merged_without_issue_number_skips_label(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.WARNING)
    with patch(f"{STEPS}.apply_final_label") as label:
        assert end_as_merged(_run(), "no-number", 42) == 0

    label.assert_not_called()
    assert [(r.levelno, r.getMessage()) for r in caplog.records] == [
        (logging.WARNING, "No issue number in branch no-number - merged label skipped")
    ]


def test_end_as_merged_without_label_updates_skips_label() -> None:
    with patch(f"{STEPS}.apply_final_label") as label:
        assert end_as_merged(_run(update_issue_labels=False), BRANCH, 42) == 0

    label.assert_not_called()


@pytest.mark.parametrize("sha", [SHA, None])
def test_head_sha(sha: str | None) -> None:
    with patch(f"{STEPS}.get_latest_commit_sha", return_value=sha) as latest:
        assert head_sha(_run()) == sha

    latest.assert_called_once_with(PROJECT_DIR)


def test_log_second_round(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(OUTPUT)

    log_second_round(_run())

    assert [(r.levelno, r.getMessage()) for r in caplog.records] == [
        (
            OUTPUT,
            "PR still conflicting after the push; the base branch moved during "
            "the run - starting a second rebase round",
        )
    ]


def test_verdict_abort_ok_outcome() -> None:
    abort = verdict_abort("no open PR found for branch", _OK, BRANCH)

    assert abort.reason == "general"
    assert abort.stage == "Merge-conflict verdict"
    assert abort.message == "no open PR found for branch"
    assert abort.next_step is None
    assert dict(abort.fields) == {
        "Verdict": "no open PR found for branch",
        "Reason": None,
        "Base": "main",
        "Uncommitted files": None,
        "LLM rebase": None,
        "Next step": None,
    }


def test_verdict_abort_conflict_outcome() -> None:
    outcome = RebaseOutcome(
        "conflict", "main", "abc1234", ("a.py", "b.py"), llm_detail="markers remain"
    )

    abort = verdict_abort("still conflicting", outcome, BRANCH)

    assert abort.message == (
        "still conflicting - rebase stopped on conflicts - markers remain"
    )
    assert dict(abort.fields) == {
        "Verdict": "still conflicting",
        "Reason": "rebase stopped on conflicts",
        "Base": "main",
        "Likely conflicting files": "a.py, b.py",
        "LLM rebase": "markers remain",
        "Next step": None,
    }


def test_verdict_abort_could_not_run_outcome() -> None:
    verdict = "checks could not run, branch reset"
    reason = "checks could not run after the LLM rebase"

    abort = verdict_abort(verdict, _COULD_NOT_RUN, BRANCH)

    assert abort.message == f"{verdict} - {reason} - {_COULD_NOT_RUN.llm_detail}"
    assert dict(abort.fields) == {
        "Verdict": verdict,
        "Reason": reason,
        "Base": "main",
        "Likely conflicting files": "a.py",
        "LLM rebase": _COULD_NOT_RUN.llm_detail,
        "Next step": None,
    }
    assert "rebase stopped on conflicts" not in abort.message


def test_verdict_abort_still_failing_outcome() -> None:
    verdict = "checks still fail, branch reset"
    reason = "checks still fail after the LLM's fixes"

    abort = verdict_abort(verdict, _STILL_FAILING, BRANCH)

    assert abort.message == f"{verdict} - {reason} - {_STILL_FAILING.llm_detail}"
    assert dict(abort.fields) == {
        "Verdict": verdict,
        "Reason": reason,
        "Base": "main",
        "Uncommitted files": None,
        "LLM rebase": _STILL_FAILING.llm_detail,
        "Next step": None,
    }
    assert "rebase stopped on conflicts" not in abort.message


def test_verdict_abort_check_problem_without_llm_detail() -> None:
    outcome = RebaseOutcome(
        "rebase_failed", "main", "abc1234", check_problem="still_failing"
    )

    abort = verdict_abort("checks still fail, branch reset", outcome, BRANCH)

    assert abort.message == (
        "checks still fail, branch reset - checks still fail after the LLM's fixes"
    )


def test_verdict_abort_branch_moved_outcome() -> None:
    outcome = RebaseOutcome("branch_moved", "main", "abc1234")

    abort = verdict_abort("still conflicting", outcome, BRANCH)

    assert abort.message == (
        f"still conflicting - origin/{BRANCH} has commits this checkout does not have"
    )
    fields = dict(abort.fields)
    assert fields["Reason"] == BRANCH_MOVED_REASON
    assert fields["Next step"] == BRANCH_MOVED_NEXT_STEP
    assert fields["Uncommitted files"] is None


def _end_line_records(
    caplog: pytest.LogCaptureFixture, outcome: RebaseOutcome, *, auto_merge: bool
) -> list[tuple[int, str]]:
    caplog.set_level(OUTPUT)
    clock = MagicMock()
    clock.time.return_value = 1065.0
    with patch(f"{STEPS}.time", clock):
        log_end_line(_run(auto_merge=auto_merge), outcome, BRANCH)
    return [
        (r.levelno, r.getMessage())
        for r in caplog.records
        if r.getMessage().startswith("Fix conflict:")
    ]


@pytest.mark.parametrize(
    ("auto_merge", "extra"), [(False, ""), (True, ", auto-merge next")]
)
def test_end_line_git_only(
    caplog: pytest.LogCaptureFixture, auto_merge: bool, extra: str
) -> None:
    assert _end_line_records(caplog, _OK, auto_merge=auto_merge) == [
        (OUTPUT, f"Fix conflict: ok - git-only rebase{extra} (1m 5s)")
    ]


@pytest.mark.parametrize(
    ("auto_merge", "extra"), [(False, ""), (True, ", auto-merge next")]
)
def test_end_line_llm(
    caplog: pytest.LogCaptureFixture, auto_merge: bool, extra: str
) -> None:
    outcome = RebaseOutcome(
        "ok", "main", "abc1234", llm_stats=LlmRebaseStats(2, 1, 30.0)
    )
    assert _end_line_records(caplog, outcome, auto_merge=auto_merge) == [
        (
            OUTPUT,
            "Fix conflict: ok - LLM rebase, 2 file(s) resolved, "
            f"1 regression(s) fixed{extra} (1m 5s, checks 30s)",
        )
    ]


@pytest.mark.parametrize(
    ("auto_merge", "extra"), [(False, ""), (True, ", auto-merge next")]
)
def test_end_line_not_ok(
    caplog: pytest.LogCaptureFixture, auto_merge: bool, extra: str
) -> None:
    assert _end_line_records(caplog, _FAILED, auto_merge=auto_merge) == [
        (
            logging.WARNING,
            "Fix conflict: ok - branch not pushed (push failed), "
            f"but GitHub reports no conflict{extra} (1m 5s)",
        )
    ]
