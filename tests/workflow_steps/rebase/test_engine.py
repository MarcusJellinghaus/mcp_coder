"""Fully-mocked tests for the ``run_llm_rebase`` orchestrator.

Python drives every git operation and every check; the LLM is consulted only
for conflict resolution and regression fixes. Every outcome path is
exercised without touching a real repository, network, or LLM: each test
patches the orchestrator's collaborators on ``mcp_coder.workflow_steps.rebase.engine``
(git helpers, check runner, LLM session helper, push) and asserts the outcome
(``reason`` / ``needs_human``) plus the safety-net side effects (force-push,
reset, abort-in-finally) and OUTPUT-level progress logging.

The shared ``patched`` fixture and shim-result constants live in
``tests/rebase_fixtures.py``; the regression-fix loop and the safety net are covered in
``test_engine_regression.py`` and ``test_engine_safety_net.py``.
"""

import logging
import re
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflow_steps.constants import WORKFLOW_PUSH_ATTEMPTS
from mcp_coder.workflow_steps.rebase import engine as rebase_module
from mcp_coder.workflow_steps.rebase import guards as guards_module
from mcp_coder.workflow_steps.rebase.checks import CheckRunError
from mcp_coder.workflow_steps.rebase.engine import run_llm_rebase
from mcp_coder.workflow_steps.rebase.git_only import RebaseOutcome
from tests.rebase_fixtures import (
    _CLEAN_STATUS,
    _COMPLETED,
    _GIT_FAIL,
    _REAL_PR_INFO_GUARD,
    _REAL_PREFLIGHT,
    _REBASE_ERROR,
    _REGRESSION,
    _STOPPED,
    _blob_info,
    _checked,
    _run,
    _start_conflict_loop,
)

_ERROR = ("rebase_failed", False)
_NEEDS_HUMAN = ("rebase_failed", True)


def _verdict(outcome: RebaseOutcome) -> tuple[str, bool]:
    return outcome.reason, outcome.needs_human


# --- Guards (unchanged behavior) ---


def test_preflight_error_returns_rebase_failed_without_llm(
    patched: SimpleNamespace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A failing pre-flight short-circuits to an error and never calls the LLM."""
    monkeypatch.setattr(rebase_module, "_preflight", lambda _pd: "dirty tree")

    assert _verdict(_run(tmp_path)) == _ERROR
    patched.prompt.assert_not_called()


def test_formatter_config_error_returns_rebase_failed_without_llm(
    patched: SimpleNamespace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A formatter config error in the real pre-flight is an error, no LLM."""
    monkeypatch.setattr(rebase_module, "_preflight", _REAL_PREFLIGHT)
    monkeypatch.setattr(guards_module, "get_working_tree_status", patched.status)
    monkeypatch.setattr(guards_module, "is_rebase_in_progress", patched.mid_rebase)
    monkeypatch.setattr(guards_module, "get_current_branch_name", lambda _pd: "feature")
    monkeypatch.setattr(
        guards_module, "get_remote_url", lambda _pd: "https://example.com/r.git"
    )
    monkeypatch.setattr(
        guards_module,
        "check_formatter_config",
        lambda _pd, warn_legacy_key=False: "No formatter declared: ...",
    )

    assert _verdict(_run(tmp_path)) == _ERROR
    patched.prompt.assert_not_called()
    patched.formatters.assert_not_called()


def test_non_standard_base_without_arg_returns_rebase_failed(
    patched: SimpleNamespace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A base-branch guard error is an error and never calls the LLM."""
    monkeypatch.setattr(
        rebase_module,
        "_resolve_base_branch",
        lambda _pd, _arg: (
            None,
            "Base 'develop' was detected from pr, not named in the issue; "
            "add '### Base Branch' to the issue or pass --base-branch",
        ),
    )

    assert _verdict(_run(tmp_path)) == _ERROR
    patched.prompt.assert_not_called()


def test_base_missing_on_origin_returns_rebase_failed(
    patched: SimpleNamespace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A base branch missing on origin is an error before the pr_info/ guard."""
    monkeypatch.setattr(
        rebase_module,
        "check_base_branch_on_origin",
        lambda _pd, _b: "Base branch 'epic/x' does not exist on origin",
    )
    pr_info_guard = MagicMock(return_value=None)
    monkeypatch.setattr(rebase_module, "_check_pr_info_absent_on_base", pr_info_guard)

    assert _verdict(_run(tmp_path)) == _ERROR
    pr_info_guard.assert_not_called()
    patched.prompt.assert_not_called()


def test_no_op_when_not_needed_returns_ok_without_checks(
    patched: SimpleNamespace, tmp_path: Path
) -> None:
    """``needs_rebase`` False (up-to-date) short-circuits to ``ok`` before checks."""
    patched.needs.return_value = (False, "up-to-date")

    assert _run(tmp_path).reason == "ok"
    patched.checks.assert_not_called()
    patched.prompt.assert_not_called()


def test_needs_rebase_error_reason_returns_rebase_failed(
    patched: SimpleNamespace, tmp_path: Path
) -> None:
    """``needs_rebase`` False with an ``error:`` reason is an error, not ``ok``."""
    patched.needs.return_value = (
        False,
        "error: target branch 'origin/main' not found",
    )

    assert _verdict(_run(tmp_path)) == _ERROR
    patched.prompt.assert_not_called()


def test_pr_info_present_on_base_returns_rebase_failed(
    patched: SimpleNamespace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``pr_info/`` present on the base branch is an error before any git write."""
    monkeypatch.setattr(
        rebase_module,
        "_check_pr_info_absent_on_base",
        lambda _pd, _b: "pr_info/ present on origin/main",
    )

    assert _verdict(_run(tmp_path)) == _ERROR
    patched.rebase_start.assert_not_called()


def test_pr_info_listing_failure_returns_rebase_failed(
    patched: SimpleNamespace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A failed ``list_tree`` on ``origin/<base>`` is a guard error."""
    monkeypatch.setattr(
        rebase_module, "_check_pr_info_absent_on_base", _REAL_PR_INFO_GUARD
    )
    monkeypatch.setattr(
        guards_module,
        "list_tree",
        lambda _pd, _ref, _path: {
            "success": False,
            "error": "git ls-tree failed (exit 128)",
            "returncode": 128,
            "stderr": "fatal: Not a valid object name origin/main",
            "entries": [],
        },
    )

    assert _verdict(_run(tmp_path)) == _ERROR
    patched.rebase_start.assert_not_called()
    patched.checks.assert_not_called()


# --- Per-request checks and the on-demand baseline ---


def _resets(ns: SimpleNamespace) -> list[tuple[Path, str]]:
    return [(c.args[0], c.args[1]) for c in ns.reset.call_args_list]


def test_clean_rebase_runs_each_request_once_without_baseline(
    patched: SimpleNamespace, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """Two bound requests without findings → one call each, no reset."""
    patched.binding.return_value = ("check@standard", "test@quick")
    with caplog.at_level(logging.INFO):
        assert _run(tmp_path).reason == "ok"

    assert [c.args for c in patched.checks.call_args_list] == [
        (tmp_path, "check@standard"),
        (tmp_path, "test@quick"),
    ]
    patched.reset.assert_not_called()
    assert "Running baseline checks" not in caplog.text
    patched.binding.assert_called_once_with(tmp_path, "rebase")


def test_check_findings_get_a_fix_turn_before_test_runs(
    patched: SimpleNamespace, tmp_path: Path
) -> None:
    """``check`` regressions are fixed before ``test`` ever runs."""
    patched.binding.return_value = ("check@standard", "test@quick")
    patched.checks.side_effect = [
        _checked("check: E1"),  # verify check
        _checked(),  # check baseline
        _checked(),  # re-check after the fix turn
        _checked(),  # test
    ]

    assert _run(tmp_path).reason == "ok"
    requests = [c.args[1] for c in patched.checks.call_args_list]
    assert requests == ["check@standard"] * 3 + ["test@quick"]
    patched.prompt.assert_called_once()


def test_pre_existing_baseline_failures_do_not_block(
    patched: SimpleNamespace, tmp_path: Path
) -> None:
    """Identical failures before and after the rebase are not regressions."""
    patched.checks.side_effect = [_checked(*_REGRESSION), _checked(*_REGRESSION)]

    assert _run(tmp_path).reason == "ok"
    patched.prompt.assert_not_called()
    patched.push.assert_called_once()
    assert _resets(patched) == [(tmp_path, "presha"), (tmp_path, "rebased")]


def test_baseline_check_run_error_needs_human_without_push(
    patched: SimpleNamespace, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """A baseline that cannot run stops for a human; not a verification error."""
    patched.checks.side_effect = [
        _checked(*_REGRESSION),
        CheckRunError("pytest: failed to run"),
    ]
    with caplog.at_level(logging.INFO):
        result = _run(tmp_path)

    assert _verdict(result) == _NEEDS_HUMAN
    assert result.llm_detail is not None
    assert result.llm_detail.startswith("Baseline checks failed to run")
    assert result.check_problem == "could_not_run"
    assert not any(
        r.levelno == logging.ERROR
        and r.getMessage().startswith("Verification checks failed to run")
        for r in caplog.records
    )
    patched.push.assert_not_called()


def test_dirty_tree_before_baseline_needs_human_and_restores(
    patched: SimpleNamespace, tmp_path: Path
) -> None:
    """A dirty tree before the baseline stops and restores ``pre_sha``."""
    patched.checks.side_effect = [_checked(*_REGRESSION)]
    patched.status.return_value = {**_CLEAN_STATUS, "clean": False}

    result = _run(tmp_path)
    assert _verdict(result) == _NEEDS_HUMAN
    assert result.check_problem is None
    assert _resets(patched) == [(tmp_path, "presha")]
    patched.push.assert_not_called()


def test_failed_baseline_reset_needs_human_without_push(
    patched: SimpleNamespace, tmp_path: Path
) -> None:
    """A reset that fails during the baseline stops for a human."""
    patched.checks.side_effect = [_checked(*_REGRESSION)]
    patched.reset.return_value = _GIT_FAIL

    result = _run(tmp_path)
    assert _verdict(result) == _NEEDS_HUMAN
    assert result.check_problem is None
    patched.push.assert_not_called()


# --- Fast path ---


def test_fast_path_clean_rebase_pushes_without_llm(
    patched: SimpleNamespace, tmp_path: Path
) -> None:
    """Clean rebase + empty regression set → push, ``ok``, zero LLM calls."""
    assert _run(tmp_path).reason == "ok"
    patched.rebase_start.assert_called_once_with(tmp_path, "origin/main")
    patched.push.assert_called_once()
    _args, kwargs = patched.push.call_args
    assert kwargs.get("force_with_lease") is True
    assert kwargs.get("attempts") == WORKFLOW_PUSH_ATTEMPTS
    patched.prompt.assert_not_called()
    patched.reset.assert_not_called()


# --- Conflict loop ---


def test_pr_info_only_conflict_auto_resolved_without_llm(
    patched: SimpleNamespace, tmp_path: Path
) -> None:
    """A ``pr_info/``-only conflict is auto-resolved; the LLM is never called."""
    _start_conflict_loop(patched)
    patched.blob_info.return_value = _blob_info("pr_info/TASK_TRACKER.md")

    assert _run(tmp_path).reason == "ok"
    patched.resolve_theirs.assert_called_once_with(tmp_path, "pr_info/TASK_TRACKER.md")
    patched.prompt.assert_not_called()
    patched.stage_all.assert_called_once_with(tmp_path)
    patched.rebase_continue.assert_called_once_with(tmp_path)


def test_pr_info_resolution_failure_needs_human(
    patched: SimpleNamespace, tmp_path: Path
) -> None:
    """A failed ``pr_info/`` auto-resolution aborts for a human."""
    _start_conflict_loop(patched)
    patched.blob_info.return_value = _blob_info("pr_info/TASK_TRACKER.md")
    patched.resolve_theirs.return_value = _GIT_FAIL

    assert _verdict(_run(tmp_path)) == _NEEDS_HUMAN
    patched.push.assert_not_called()
    patched.abort.assert_called_once()


def test_mixed_conflict_calls_llm_with_non_pr_info_files(
    patched: SimpleNamespace, tmp_path: Path
) -> None:
    """Mixed conflict: ``pr_info/`` auto-resolves, the rest goes to the LLM."""
    _start_conflict_loop(patched)
    patched.blob_info.return_value = _blob_info("pr_info/x.md", "src/a.py")

    assert _run(tmp_path).reason == "ok"
    patched.resolve_theirs.assert_called_once_with(tmp_path, "pr_info/x.md")
    patched.prompt.assert_called_once()
    assert patched.prompt.call_args.args[0] == "CONFLICT:src/a.py"
    patched.push.assert_called_once()


def test_markers_remaining_after_llm_needs_human(
    patched: SimpleNamespace, tmp_path: Path
) -> None:
    """Conflict markers surviving the marker retry abort for a human (rule 3)."""
    _start_conflict_loop(patched)
    patched.blob_info.return_value = _blob_info("src/a.py")
    patched.has_markers.return_value = True

    assert _verdict(_run(tmp_path)) == _NEEDS_HUMAN
    assert patched.prompt.call_count == 2  # conflict prompt + one marker retry
    patched.push.assert_not_called()
    patched.abort.assert_called_once()


def test_binary_conflict_needs_human_without_llm(
    patched: SimpleNamespace, tmp_path: Path
) -> None:
    """A binary conflict aborts for a human before any LLM call (rule 2)."""
    _start_conflict_loop(patched)
    patched.blob_info.return_value = _blob_info(
        "assets/img.png", binary=("assets/img.png",)
    )

    assert _verdict(_run(tmp_path)) == _NEEDS_HUMAN
    patched.prompt.assert_not_called()
    patched.abort.assert_called_once()


def test_conflict_blob_info_failure_needs_human(
    patched: SimpleNamespace, tmp_path: Path
) -> None:
    """Unreadable conflict state fails closed: needs human, no LLM, no continue."""
    _start_conflict_loop(patched)
    patched.blob_info.return_value = {
        "success": False,
        "error": "git ls-files -u failed (exit 128)",
        "returncode": 128,
        "stderr": "fatal",
        "entries": [],
    }

    assert _verdict(_run(tmp_path)) == _NEEDS_HUMAN
    patched.prompt.assert_not_called()
    patched.rebase_continue.assert_not_called()
    patched.abort.assert_called_once()


def test_same_file_three_stops_needs_human(
    patched: SimpleNamespace, tmp_path: Path
) -> None:
    """The same file conflicting at 3 stops aborts for a human (rule 4)."""
    _start_conflict_loop(patched)
    patched.blob_info.return_value = _blob_info("src/a.py")
    patched.rebase_continue.return_value = _STOPPED  # every continue stops again

    assert _verdict(_run(tmp_path)) == _NEEDS_HUMAN
    assert patched.prompt.call_count == 2  # the third stop aborts before the LLM
    patched.push.assert_not_called()


def test_rebase_error_status_needs_human(
    patched: SimpleNamespace, tmp_path: Path
) -> None:
    """A rebase ``error`` status (not left in progress) aborts for a human."""
    patched.rebase_start.return_value = _REBASE_ERROR

    assert _verdict(_run(tmp_path)) == _NEEDS_HUMAN
    patched.blob_info.assert_not_called()
    patched.prompt.assert_not_called()
    patched.push.assert_not_called()


def test_empty_commit_stop_skips_and_succeeds(
    patched: SimpleNamespace, tmp_path: Path
) -> None:
    """A redundant (empty) commit is skipped via ``rebase_skip``."""
    _start_conflict_loop(patched)
    patched.has_staged.return_value = False

    assert _run(tmp_path).reason == "ok"
    patched.rebase_skip.assert_called_once_with(tmp_path)
    patched.prompt.assert_not_called()
    patched.push.assert_called_once()


def test_non_conflict_stop_with_staged_changes_needs_human(
    patched: SimpleNamespace, tmp_path: Path
) -> None:
    """No conflicted files but staged changes aborts (no skip)."""
    _start_conflict_loop(patched)
    patched.has_staged.return_value = True

    assert _verdict(_run(tmp_path)) == _NEEDS_HUMAN
    patched.rebase_skip.assert_not_called()
    patched.push.assert_not_called()


# --- Session threading ---


def test_session_id_threads_between_llm_calls(
    patched: SimpleNamespace, tmp_path: Path
) -> None:
    """The session id from the first LLM response resumes the second call."""
    _start_conflict_loop(patched)
    patched.blob_info.return_value = _blob_info("src/a.py")
    patched.rebase_continue.side_effect = [_STOPPED, _COMPLETED]
    patched.prompt.side_effect = [("r1", "sid-1"), ("r2", "sid-2")]

    assert _run(tmp_path).reason == "ok"
    assert patched.prompt.call_count == 2
    assert patched.prompt.call_args_list[0].args[1] is None
    assert patched.prompt.call_args_list[1].args[1] == "sid-1"
    assert patched.prompt.call_args_list[0].kwargs["step_name"] == "conflict_1"
    assert patched.prompt.call_args_list[1].kwargs["step_name"] == "conflict_2"


# --- OUTPUT logging ---


_STAGE_LINES = (
    "Starting automated rebase...",
    "Verifying no regression...",
)


def _messages_at(caplog: pytest.LogCaptureFixture, level: int) -> list[str]:
    return [
        r.getMessage()
        for r in caplog.records
        if r.levelno == level and r.name == rebase_module.__name__
    ]


def _run_automated(tmp_path: Path) -> RebaseOutcome:
    return run_llm_rebase(tmp_path, provider="claude", automated=True)


def test_output_logging_start_and_result(
    patched: SimpleNamespace, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """Interactive success: stage lines and the force-push text at OUTPUT."""
    with caplog.at_level(logging.INFO, logger="mcp_coder.workflow_steps.rebase.engine"):
        assert _run(tmp_path).reason == "ok"

    messages = _messages_at(caplog, OUTPUT)
    for line in _STAGE_LINES:
        assert line in messages
    assert "Force-pushed feature (with lease)" in messages
    assert not any(m.startswith("Force-pushing") for m in messages)
    assert not any(m.startswith("Rebasing ") for m in messages)
    info = _messages_at(caplog, logging.INFO)
    assert "Force-pushing (with lease)..." in info
    assert "Rebasing feature onto origin/main..." in info


def test_automated_success_logs_stage_lines_at_info(
    patched: SimpleNamespace, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """Automated success: the stage lines are INFO, not OUTPUT."""
    with caplog.at_level(logging.INFO, logger="mcp_coder.workflow_steps.rebase.engine"):
        result = _run_automated(tmp_path)

    assert result.reason == "ok"
    assert result.llm_detail == "Force-pushed feature (with lease)"
    output = _messages_at(caplog, OUTPUT)
    info = _messages_at(caplog, logging.INFO)
    for line in _STAGE_LINES:
        assert line not in output
        assert line in info


def test_automated_needs_human_logs_llm_rebase_failed(
    patched: SimpleNamespace, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """Automated needs-human logs ``LLM rebase failed: <text>``, never ``Aborted:``."""
    patched.success_shape.return_value = False
    with caplog.at_level(OUTPUT, logger="mcp_coder.workflow_steps.rebase.engine"):
        assert _verdict(_run_automated(tmp_path)) == _NEEDS_HUMAN

    output = _messages_at(caplog, OUTPUT)
    assert (
        "LLM rebase failed: git state does not corroborate a successful rebase; "
        "pre-rebase state restored"
    ) in output
    assert not any(m.startswith("Aborted:") for m in output)


def test_automated_guard_failure_logs_output_not_error(
    patched: SimpleNamespace, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """Automated error logs ``LLM rebase failed:`` at OUTPUT and no ERROR."""
    patched.needs.return_value = (False, "error: boom")
    with caplog.at_level(OUTPUT, logger="mcp_coder.workflow_steps.rebase.engine"):
        assert _verdict(_run_automated(tmp_path)) == _ERROR

    output = _messages_at(caplog, OUTPUT)
    assert (
        "LLM rebase failed: Rebase check failed for origin/main: error: boom" in output
    )
    assert not _messages_at(caplog, logging.ERROR)


def test_interactive_guard_failure_logs_error(
    patched: SimpleNamespace, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """Interactive error keeps logging the text at ERROR."""
    patched.needs.return_value = (False, "error: boom")
    with caplog.at_level(OUTPUT, logger="mcp_coder.workflow_steps.rebase.engine"):
        assert _verdict(_run(tmp_path)) == _ERROR

    errors = _messages_at(caplog, logging.ERROR)
    assert "Rebase check failed for origin/main: error: boom" in errors
    assert not any(
        m.startswith("LLM rebase failed") for m in _messages_at(caplog, OUTPUT)
    )


def test_conflict_loop_logs_resolving_line_with_file_names(
    patched: SimpleNamespace, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """The ``Resolving`` line names the conflicted files sent to the LLM."""
    _start_conflict_loop(patched)
    patched.blob_info.return_value = _blob_info("a.py", "b.py")
    with caplog.at_level(OUTPUT, logger="mcp_coder.workflow_steps.rebase.engine"):
        assert _run(tmp_path).reason == "ok"

    assert "Resolving 2 conflicted file(s) via LLM: a.py, b.py" in _messages_at(
        caplog, OUTPUT
    )


def test_no_op_logs_nothing_to_do_at_output(
    patched: SimpleNamespace, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """The up-to-date no-op logs its result at OUTPUT level (user-visible)."""
    patched.needs.return_value = (False, "up-to-date")
    with caplog.at_level(OUTPUT, logger="mcp_coder.workflow_steps.rebase.engine"):
        assert _run(tmp_path).reason == "ok"

    messages = [r.getMessage() for r in caplog.records if r.levelno == OUTPUT]
    assert any("nothing to do" in m for m in messages)


# --- LLM rebase stats and conflict-loop duration ---

_CONFLICTS_RESOLVED = re.compile(r"^Conflicts resolved \(\d+s\)$")


def test_stats_count_distinct_llm_resolved_files_without_pr_info(
    patched: SimpleNamespace, tmp_path: Path
) -> None:
    """Two stops resolving ``a.py`` then ``a.py, b.py`` count two files."""
    _start_conflict_loop(patched)
    patched.blob_info.side_effect = [
        _blob_info("a.py", "pr_info/TASK_TRACKER.md"),
        _blob_info("a.py", "b.py"),
    ]
    patched.rebase_continue.side_effect = [_STOPPED, _COMPLETED]

    result = _run(tmp_path)

    assert result.reason == "ok"
    assert result.llm_stats is not None
    assert result.llm_stats.files_resolved == 2
    assert result.llm_stats.checks_seconds >= 0


def test_no_op_exit_has_no_stats(patched: SimpleNamespace, tmp_path: Path) -> None:
    """The "nothing to do" exit carries no stats."""
    patched.needs.return_value = (False, "up-to-date")

    result = _run(tmp_path)

    assert result.reason == "ok"
    assert result.llm_stats is None


def test_abort_exit_has_no_stats(patched: SimpleNamespace, tmp_path: Path) -> None:
    """An abort exit carries no stats."""
    patched.success_shape.return_value = False

    result = _run(tmp_path)

    assert _verdict(result) == _NEEDS_HUMAN
    assert result.llm_stats is None


def test_conflicts_resolved_line_after_llm_stop(
    patched: SimpleNamespace, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """An LLM conflict stop logs ``Conflicts resolved (<duration>)`` at OUTPUT."""
    _start_conflict_loop(patched)
    patched.blob_info.return_value = _blob_info("a.py")
    with caplog.at_level(OUTPUT, logger="mcp_coder.workflow_steps.rebase.engine"):
        assert _run_automated(tmp_path).reason == "ok"

    output = _messages_at(caplog, OUTPUT)
    assert sum(1 for m in output if _CONFLICTS_RESOLVED.match(m)) == 1


@pytest.mark.parametrize("pr_info_only", [False, True])
def test_no_conflicts_resolved_line_without_llm_stop(
    patched: SimpleNamespace,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    pr_info_only: bool,
) -> None:
    """No LLM stop (clean rebase or ``pr_info/``-only conflict) → no such line."""
    if pr_info_only:
        _start_conflict_loop(patched)
        patched.blob_info.return_value = _blob_info("pr_info/TASK_TRACKER.md")
    with caplog.at_level(OUTPUT, logger="mcp_coder.workflow_steps.rebase.engine"):
        assert _run(tmp_path).reason == "ok"

    output = _messages_at(caplog, OUTPUT)
    assert not any(m.startswith("Conflicts resolved") for m in output)
