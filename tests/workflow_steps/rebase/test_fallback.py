"""Tests for ``rebase_with_llm_fallback`` (git-only rebase, then the LLM rebase)."""

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest
from git import Repo

from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflow_steps.rebase import (
    LlmRebaseStats,
    RebaseOutcome,
    RebaseReason,
)
from mcp_coder.workflow_steps.rebase import check_loop as check_loop_module
from mcp_coder.workflow_steps.rebase import engine as rebase_module
from mcp_coder.workflow_steps.rebase import fallback as module
from mcp_coder.workflow_steps.rebase import git_only as rebase_step_module
from mcp_coder.workflow_steps.rebase.fallback import (
    _mcp_coder_dir_problem,
    rebase_with_llm_fallback,
)
from mcp_coder.workflow_steps.rebase.git_only import CheckProblem
from tests.conftest import BareRemote

from .conftest import setup_git_config

_CONFLICT = RebaseOutcome("conflict", "main", "abc1234", ("a.py", "b.py"))


def _engine(
    reason: RebaseReason,
    text: str,
    *,
    needs_human: bool = False,
    stats: LlmRebaseStats | None = None,
    check_problem: CheckProblem | None = None,
) -> RebaseOutcome:
    """Build an outcome shaped like the one ``run_llm_rebase`` returns."""
    return RebaseOutcome(
        reason,
        llm_detail=text,
        needs_human=needs_human,
        llm_stats=stats,
        check_problem=check_problem,
    )


@pytest.fixture
def mocks(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """Patch every collaborator to the happy LLM path from a git-only conflict."""
    attempt = MagicMock(return_value=_CONFLICT)
    ignore = MagicMock(return_value=".mcp-coder/rebase_sessions/probe")
    seen_settings: list[str | None] = []

    def _run(*args: Any, **kwargs: Any) -> RebaseOutcome:
        settings = args[4] if len(args) > 4 else kwargs.get("settings_file")
        seen_settings.append(settings)
        if settings is not None:
            assert Path(settings).exists()
        return _engine("ok", "Rebased onto main")

    run = MagicMock(side_effect=_run)
    push = MagicMock(return_value=True)
    monkeypatch.setattr(module, "attempt_rebase_and_push", attempt)
    monkeypatch.setattr(module, "git_check_ignore", ignore)
    monkeypatch.setattr(module, "run_llm_rebase", run)
    monkeypatch.setattr(module, "push_changes", push)
    return SimpleNamespace(
        attempt=attempt, ignore=ignore, run=run, push=push, settings=seen_settings
    )


def _call(tmp_path: Path, settings_override: str | None = None) -> RebaseOutcome:
    return rebase_with_llm_fallback(
        tmp_path, "claude", ".mcp.json", settings_override=settings_override
    )


@pytest.mark.parametrize(
    "outcome",
    [
        RebaseOutcome("ok", "main", "abc1234"),
        RebaseOutcome("dirty_tree", files=("x.py",)),
        RebaseOutcome("no_base"),
        RebaseOutcome("base_missing", "main"),
        RebaseOutcome("push_failed", "main", "abc1234"),
    ],
)
def test_non_trigger_outcome_returned_unchanged(
    tmp_path: Path,
    mocks: SimpleNamespace,
    caplog: pytest.LogCaptureFixture,
    outcome: RebaseOutcome,
) -> None:
    mocks.attempt.return_value = outcome
    caplog.set_level(OUTPUT)

    assert _call(tmp_path) is outcome
    mocks.run.assert_not_called()
    mocks.ignore.assert_not_called()
    assert _output_lines(caplog) == []


@pytest.mark.parametrize("reason", ["conflict", "rebase_failed"])
def test_trigger_reasons_run_llm(
    tmp_path: Path, mocks: SimpleNamespace, reason: RebaseReason
) -> None:
    mocks.attempt.return_value = RebaseOutcome(reason, "develop", "abc1234")

    result = _call(tmp_path)

    assert result.reason == "ok"
    mocks.run.assert_called_once()
    args, kwargs = mocks.run.call_args
    assert args[0] == tmp_path
    assert args[1] == "claude"
    assert args[2] == "develop"
    assert args[3] == ".mcp.json"
    assert kwargs["automated"] is True
    # Default settings: a temp file that existed during the call, gone afterwards.
    assert mocks.settings[0] is not None
    assert not Path(mocks.settings[0]).exists()


def test_settings_override_passed_through(
    tmp_path: Path, mocks: SimpleNamespace
) -> None:
    override = str(tmp_path / "custom_settings.json")
    Path(override).write_text("{}", encoding="utf-8")

    _call(tmp_path, settings_override=override)

    assert mocks.settings == [override]
    assert Path(override).exists()


def test_llm_success_and_push_ok(tmp_path: Path, mocks: SimpleNamespace) -> None:
    result = _call(tmp_path)

    assert result.reason == "ok"
    assert result.ok
    assert result.files == ()
    assert result.base_branch == "main"
    assert result.llm_detail == "Rebased onto main"
    mocks.push.assert_called_once_with(tmp_path)


def _output_lines(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.levelno == OUTPUT]


def test_llm_fallback_line_at_output(
    tmp_path: Path, mocks: SimpleNamespace, caplog: pytest.LogCaptureFixture
) -> None:
    """A git-only conflict logs the stop line, then the ``Rebase 2/2`` line."""
    caplog.set_level(OUTPUT)

    _call(tmp_path)

    assert mocks.run.called
    assert _output_lines(caplog) == [
        "Git-only rebase stopped on conflicts (likely in 2 file(s): a.py, b.py)",
        "Rebase 2/2: LLM rebase onto origin/main",
    ]


def test_attempt_called_with_rebase_1_of_2_start_line(
    tmp_path: Path, mocks: SimpleNamespace
) -> None:
    _call(tmp_path)

    mocks.attempt.assert_called_once_with(
        tmp_path,
        start_level=OUTPUT,
        start_message="Rebase 1/2: git-only rebase onto origin/%s",
    )


@pytest.mark.parametrize(
    ("outcome", "expected"),
    [
        (
            RebaseOutcome("conflict", "main", "abc1234", ("a.py",), None, True),
            "Git-only rebase stopped on conflicts (likely in 1 file(s): a.py)"
            " - aborted, branch unchanged",
        ),
        (
            RebaseOutcome("conflict", "main", "abc1234"),
            "Git-only rebase stopped on conflicts",
        ),
        (RebaseOutcome("rebase_failed", "main", "abc1234"), "Git-only rebase failed"),
        (
            RebaseOutcome("rebase_failed", "main", "abc1234", branch_unchanged=True),
            "Git-only rebase failed - aborted, branch unchanged",
        ),
    ],
)
def test_git_only_stop_line(
    tmp_path: Path,
    mocks: SimpleNamespace,
    caplog: pytest.LogCaptureFixture,
    outcome: RebaseOutcome,
    expected: str,
) -> None:
    """The first OUTPUT line is ``rebase_outcome_line`` with the ``Git-only `` prefix."""
    mocks.attempt.return_value = outcome
    caplog.set_level(OUTPUT)

    _call(tmp_path)

    assert _output_lines(caplog)[0] == expected


def test_guard_problem_logs_stop_line_without_rebase_2_of_2(
    tmp_path: Path, mocks: SimpleNamespace, caplog: pytest.LogCaptureFixture
) -> None:
    mocks.ignore.return_value = "No paths are ignored."
    caplog.set_level(OUTPUT)

    _call(tmp_path)

    assert _output_lines(caplog) == [
        "Git-only rebase stopped on conflicts (likely in 2 file(s): a.py, b.py)"
    ]


def test_llm_success_copies_stats(tmp_path: Path, mocks: SimpleNamespace) -> None:
    mocks.run.side_effect = None
    mocks.run.return_value = _engine(
        "ok",
        "Force-pushed feature (with lease)",
        stats=LlmRebaseStats(2, 0, 5.0),
    )

    result = _call(tmp_path)

    assert result.reason == "ok"
    assert result.llm_stats == LlmRebaseStats(2, 0, 5.0)


def test_llm_noop_success_gets_zero_stats(
    tmp_path: Path, mocks: SimpleNamespace
) -> None:
    mocks.run.side_effect = None
    mocks.run.return_value = _engine(
        "ok", "Already current with origin/main; nothing to do"
    )

    result = _call(tmp_path)

    assert result.reason == "ok"
    assert result.llm_stats == LlmRebaseStats(0, 0, 0.0)


def test_llm_failure_has_no_stats(tmp_path: Path, mocks: SimpleNamespace) -> None:
    mocks.run.side_effect = None
    mocks.run.return_value = _engine(
        "rebase_failed", "Same file conflicted 3 times", needs_human=True
    )

    result = _call(tmp_path)

    assert result.reason == "conflict"
    assert result.llm_stats is None


def test_llm_success_and_push_rejected(tmp_path: Path, mocks: SimpleNamespace) -> None:
    mocks.push.return_value = False

    result = _call(tmp_path)

    assert result.reason == "push_failed"
    assert result.files == ()
    assert result.llm_detail is not None
    assert "push was rejected" in result.llm_detail


def test_llm_push_rejected_flag(tmp_path: Path, mocks: SimpleNamespace) -> None:
    mocks.run.side_effect = None
    mocks.run.return_value = _engine("push_failed", "Force-push rejected")

    result = _call(tmp_path)

    assert result.reason == "push_failed"
    assert result.files == ()
    assert result.llm_detail == "Force-push rejected"
    mocks.push.assert_not_called()


@pytest.mark.parametrize("reason", ["branch_moved", "push_failed"])
def test_llm_branch_check_stop(
    tmp_path: Path,
    mocks: SimpleNamespace,
    reason: RebaseReason,
) -> None:
    mocks.run.side_effect = None
    mocks.run.return_value = _engine(reason, "Branch check failed")

    result = _call(tmp_path)

    assert result.reason == reason
    assert result.files == ()
    assert result.llm_detail == "Branch check failed"
    mocks.push.assert_not_called()


@pytest.mark.parametrize(
    ("run_result", "push_ok", "reason"),
    [
        (_engine("ok", "Force-pushed feature (with lease)"), True, "ok"),
        (_engine("ok", "Force-pushed feature (with lease)"), False, "push_failed"),
        (_engine("push_failed", "rejected"), True, "push_failed"),
        (_engine("branch_moved", "moved"), True, "branch_moved"),
    ],
)
def test_llm_outcome_clears_branch_unchanged(
    tmp_path: Path,
    mocks: SimpleNamespace,
    run_result: RebaseOutcome,
    push_ok: bool,
    reason: RebaseReason,
) -> None:
    """``branch_unchanged`` from the git-only stop never leaks into an LLM outcome."""
    mocks.attempt.return_value = RebaseOutcome(
        "conflict", "main", "abc1234", ("a.py",), branch_unchanged=True
    )
    mocks.run.side_effect = None
    mocks.run.return_value = run_result
    mocks.push.return_value = push_ok

    result = _call(tmp_path)

    assert result.reason == reason
    assert result.branch_unchanged is False


@pytest.mark.parametrize(
    "run_result",
    [
        _engine("rebase_failed", "Same file conflicted 3 times", needs_human=True),
        _engine("rebase_failed", "Pre-flight failed: dirty tree"),
    ],
)
def test_llm_failure_keeps_git_only_reason(
    tmp_path: Path, mocks: SimpleNamespace, run_result: RebaseOutcome
) -> None:
    mocks.run.side_effect = None
    mocks.run.return_value = run_result

    result = _call(tmp_path)

    assert result.reason == "conflict"
    assert result.files == ("a.py", "b.py")
    assert result.llm_detail == run_result.llm_detail
    mocks.push.assert_not_called()


def test_llm_needs_human_only_adds_llm_detail(
    tmp_path: Path, mocks: SimpleNamespace
) -> None:
    """An engine needs-human stop keeps the git-only outcome; only the detail is new."""
    git_only = RebaseOutcome(
        "rebase_failed", "main", "abc1234", ("a.py",), branch_unchanged=True
    )
    mocks.attempt.return_value = git_only
    mocks.run.side_effect = None
    mocks.run.return_value = _engine(
        "rebase_failed", "binary conflict in img.png", needs_human=True
    )

    result = _call(tmp_path)

    assert result == replace(git_only, llm_detail="binary conflict in img.png")
    assert result.check_problem is None
    mocks.push.assert_not_called()


@pytest.mark.parametrize(
    ("git_only_reason", "check_problem"),
    [
        ("conflict", "could_not_run"),
        ("conflict", "still_failing"),
        ("rebase_failed", "could_not_run"),
        ("rebase_failed", "still_failing"),
    ],
)
def test_llm_check_problem_carried_with_git_only_reason(
    tmp_path: Path,
    mocks: SimpleNamespace,
    git_only_reason: RebaseReason,
    check_problem: CheckProblem,
) -> None:
    """A check stop of the LLM rebase keeps the git-only reason and its check problem."""
    git_only = RebaseOutcome(git_only_reason, "main", "abc1234", ("a.py",))
    mocks.attempt.return_value = git_only
    mocks.run.side_effect = None
    mocks.run.return_value = _engine(
        "rebase_failed",
        "1 unfixed regression(s); pre-rebase state restored",
        needs_human=True,
        check_problem=check_problem,
    )

    result = _call(tmp_path)

    assert result.reason == git_only_reason
    assert result.files == ("a.py",)
    assert result.check_problem == check_problem
    assert result.llm_detail == "1 unfixed regression(s); pre-rebase state restored"
    mocks.push.assert_not_called()


def test_llm_crash_keeps_git_only_reason(
    tmp_path: Path, mocks: SimpleNamespace
) -> None:
    mocks.run.side_effect = RuntimeError("session exploded")

    result = _call(tmp_path)

    assert result.reason == "conflict"
    assert result.llm_detail is not None
    assert result.llm_detail.startswith("LLM rebase crashed:")
    assert "session exploded" in result.llm_detail
    mocks.push.assert_not_called()


def test_guard_not_ignored_skips_llm(tmp_path: Path, mocks: SimpleNamespace) -> None:
    mocks.ignore.return_value = "No paths are ignored."

    result = _call(tmp_path)

    assert result.reason == "conflict"
    assert result.llm_detail is not None
    assert ".mcp-coder/" in result.llm_detail
    mocks.run.assert_not_called()


def test_guard_check_raises_skips_llm(tmp_path: Path, mocks: SimpleNamespace) -> None:
    mocks.ignore.side_effect = RuntimeError("git broke")

    result = _call(tmp_path)

    assert result.reason == "conflict"
    assert result.llm_detail is not None
    assert "git broke" in result.llm_detail
    mocks.run.assert_not_called()


# --- real git repo: the .mcp-coder/ ignore guard ---


def _init_repo(tmp_path: Path, gitignore: str | None) -> Path:
    project_dir = tmp_path / "repo"
    project_dir.mkdir()
    repo = Repo.init(project_dir)
    setup_git_config(repo)
    if gitignore is not None:
        (project_dir / ".gitignore").write_text(gitignore, encoding="utf-8")
    return project_dir


@pytest.mark.git_integration
@pytest.mark.parametrize("rule", ["/.mcp-coder/*\n", ".mcp-coder/\n"])
def test_guard_ignored_rules(tmp_path: Path, rule: str) -> None:
    project_dir = _init_repo(tmp_path, rule)
    assert not (project_dir / ".mcp-coder").exists()

    assert _mcp_coder_dir_problem(project_dir) is None


@pytest.mark.git_integration
def test_guard_no_rule(tmp_path: Path) -> None:
    project_dir = _init_repo(tmp_path, None)

    problem = _mcp_coder_dir_problem(project_dir)

    assert problem is not None
    assert ".mcp-coder/" in problem


@pytest.fixture
def real_git(bare_remote: BareRemote, monkeypatch: pytest.MonkeyPatch) -> BareRemote:
    """Stub base detection, preflight, checks and LLM setup; the rest is real git."""
    exclude = bare_remote.local_dir / ".git" / "info" / "exclude"
    exclude.write_text(".mcp-coder/\n", encoding="utf-8")
    monkeypatch.setattr(rebase_step_module, "detect_base_branch", lambda _pd: "main")
    monkeypatch.setattr(rebase_module, "_preflight", lambda _pd: None)
    monkeypatch.setattr(rebase_module, "prepare_llm_environment", lambda _pd: {})
    monkeypatch.setattr(rebase_module, "get_binding", lambda _pd, _e: ("test@quick",))
    monkeypatch.setattr(check_loop_module, "_run_check", lambda _pd, _r: (set(), ""))
    return bare_remote


def _commit_conflict_with_base(remote: BareRemote) -> str:
    """Add ``x.txt`` differently in ``local`` and on ``main``; return local HEAD."""
    (remote.local_dir / "x.txt").write_text("local\n", encoding="utf-8")
    remote.local.git.add("x.txt")
    remote.local.git.commit("-m", "local x")
    remote.move_base("x")
    return remote.local.head.commit.hexsha


def _stub_llm(
    remote: BareRemote,
    monkeypatch: pytest.MonkeyPatch,
    during: Callable[[], None] = lambda: None,
) -> MagicMock:
    """Make the LLM session resolve ``x.txt``, running ``during`` inside it."""

    def resolve(*_args: Any, **_kwargs: Any) -> tuple[str, str]:
        (remote.local_dir / "x.txt").write_text("merged\n", encoding="utf-8")
        during()
        return "", "session"

    llm = MagicMock(side_effect=resolve)
    monkeypatch.setattr(rebase_module, "_prompt_in_session", llm)
    return llm


@pytest.mark.git_integration
class TestBranchMovedRealGit:
    """A branch-check stop surfaces as ``branch_moved``, never as ``conflict``."""

    def test_foreign_commit_before_the_conflict(
        self, real_git: BareRemote, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        pre_sha = _commit_conflict_with_base(real_git)
        foreign_sha = real_git.push_foreign("foreign1")
        llm = _stub_llm(real_git, monkeypatch)

        outcome = rebase_with_llm_fallback(real_git.local_dir, "claude", None)

        # One comparison, so that a failure shows all three together.
        assert (
            outcome.reason,
            real_git.remote_sha(),
            real_git.local.head.commit.hexsha,
        ) == ("branch_moved", foreign_sha, pre_sha)
        llm.assert_not_called()

    def test_foreign_commit_fetched_during_the_llm_session(
        self, real_git: BareRemote, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        pre_sha = _commit_conflict_with_base(real_git)
        pushed: list[str] = []

        def foreign_push_and_fetch() -> None:
            pushed.append(real_git.push_foreign("foreign1"))
            real_git.local.git.fetch("origin")

        llm = _stub_llm(real_git, monkeypatch, foreign_push_and_fetch)

        outcome = rebase_with_llm_fallback(real_git.local_dir, "claude", None)

        llm.assert_called()
        assert (
            outcome.reason,
            real_git.remote_sha(),
            real_git.local.head.commit.hexsha,
        ) == ("branch_moved", pushed[0], pre_sha)
