"""OUTPUT / WARNING end lines of the fix-conflict workflow, per verdict path.

The rebase is mocked below ``rebase_with_llm_fallback`` (git shim calls and
the ``run_rebase_workflow`` collaborators), so the lines of the git-only and
the LLM rebase are pinned together with fix-conflict's own end line.
"""

import logging
import re
from collections.abc import Iterator
from contextlib import contextmanager, nullcontext
from pathlib import Path
from types import SimpleNamespace
from typing import Any, get_args
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.config.label_config import (
    build_label_lookups,
    get_labels_config_path,
    load_labels_config,
)
from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflow_steps.rebase import (
    LlmRebaseStats,
    RebaseOutcome,
    RebaseReason,
)
from mcp_coder.workflows import rebase as rebase_module
from mcp_coder.workflows.fix_conflict.core import (
    _plain_reason,
    run_fix_conflict_workflow,
)
from tests.section_pattern import SECTION_PATTERN
from tests.workflows.rebase.conftest import (  # noqa: F401
    _REGRESSION,
    _STOPPED,
    _blob_info,
    _checked,
    patched,
)

_MODULE = "mcp_coder.workflows.fix_conflict.core"
_LABELS = "mcp_coder.workflow_utils.label_transitions"
_FAILURE = "mcp_coder.workflow_utils.failure_handling"
_STEP = "mcp_coder.workflow_steps.rebase"
_AUTOMATED = "mcp_coder.workflows.rebase_automated"
_PROJECT_DIR = Path("/fake/project")
_ISSUE = 123
_BRANCH = f"{_ISSUE}-fix-something"
_DURATION = re.compile(r"(\d+h )?(\d+m )?\d+s")
_GIT_ONLY_START = "Rebase 1/2: git-only rebase onto origin/main"
_CLEAN_STATUS: dict[str, Any] = {
    "staged": [],
    "modified": [],
    "untracked": [],
}


def _normalised(message: str) -> str:
    return _DURATION.sub("<t>", message)


def _output(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [_normalised(r.getMessage()) for r in caplog.records if r.levelno == OUTPUT]


def _warnings(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [
        _normalised(r.getMessage())
        for r in caplog.records
        if r.levelno == logging.WARNING
    ]


def _problems(caplog: pytest.LogCaptureFixture) -> list[str]:
    """WARNING / ERROR records logged by mcp-coder code."""
    return [
        r.getMessage()
        for r in caplog.records
        if r.levelno >= logging.WARNING and r.name.startswith("mcp_coder")
    ]


def _end_lines(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [
        _normalised(r.getMessage())
        for r in caplog.records
        if r.getMessage().startswith("Fix conflict:")
    ]


def _label_name(label_id: str) -> str:
    lookups = build_label_lookups(load_labels_config(get_labels_config_path()))
    name: str = lookups["id_to_name"][label_id]
    return name


def _label_line(to_label_id: str = "pr_created") -> str:
    return (
        f"Successfully updated issue #{_ISSUE} label: "
        f"{_label_name('fixing_merge_conflict')} → {_label_name(to_label_id)}"
    )


@contextmanager
def _verdict_patches(state: str) -> Iterator[None]:
    """``state`` after the poll; real labels and failure banner with GitHub mocked."""
    issue_manager_cls = MagicMock()
    issue_manager_cls.return_value.transition_issue_label.return_value = True
    with (
        patch(f"{_MODULE}.get_current_branch_name", return_value=_BRANCH),
        patch(f"{_MODULE}._poll_mergeable_state", return_value=state),
        patch(f"{_LABELS}.IssueManager", issue_manager_cls),
        patch(f"{_LABELS}.IssueBranchManager"),
        patch(f"{_LABELS}.get_current_branch_name", return_value=_BRANCH),
        patch(f"{_LABELS}.is_branch_linked_to_issue", return_value=True),
        patch(f"{_FAILURE}.IssueManager", issue_manager_cls),
        patch(f"{_FAILURE}.get_current_branch_name", return_value=_BRANCH),
        patch(f"{_FAILURE}._branch_head", return_value=(_BRANCH, "abc1234")),
    ):
        yield


@contextmanager
def _outcome_patches(state: str, outcome: RebaseOutcome) -> Iterator[None]:
    """``rebase_with_llm_fallback`` returns ``outcome``; ``state`` after the poll."""
    with (
        _verdict_patches(state),
        patch(f"{_MODULE}.rebase_with_llm_fallback", return_value=outcome),
    ):
        yield


@contextmanager
def _git_only_patches(*, rebased: bool) -> Iterator[None]:
    """Real ``_attempt_rebase_and_push`` with its git shim calls mocked.

    ``rebased=False`` stops the git-only rebase on conflicts in ``a.py`` and
    ``b.py`` with a verified clean abort.
    """
    with (
        patch(f"{_STEP}.get_full_status", return_value=_CLEAN_STATUS),
        patch(f"{_STEP}.detect_base_branch", return_value="main"),
        patch(f"{_STEP}.check_base_branch_on_origin", return_value=None),
        patch(f"{_STEP}.get_latest_commit_sha", return_value="presha"),
        patch(f"{_STEP}.rebase_onto_branch", return_value=rebased),
        patch(
            f"{_STEP}.probe_rebase_conflicts",
            return_value={"status": "conflict", "files": ["a.py", "b.py"]},
        ),
        patch(f"{_STEP}.is_rebase_in_progress", return_value=False),
        patch(f"{_STEP}.get_remote_branch_commit_sha", return_value="remotesha"),
        patch(f"{_STEP}.get_current_branch_name", return_value="feature"),
        patch(f"{_STEP}.git_merge_base", return_value="true"),
        patch(f"{_STEP}.push_changes", return_value=True),
    ):
        yield


@contextmanager
def _llm_patches(patched_ns: SimpleNamespace) -> Iterator[None]:
    """Conflict in the git-only rebase, then the LLM rebase resolves a.py, b.py."""
    patched_ns.rebase_start.return_value = _STOPPED
    patched_ns.blob_info.return_value = _blob_info("a.py", "b.py")
    with (
        _git_only_patches(rebased=False),
        patch(f"{_AUTOMATED}._mcp_coder_dir_problem", return_value=None),
        patch(
            f"{_AUTOMATED}.rebase_settings_file",
            side_effect=lambda *_a, **_k: nullcontext(None),
        ),
        patch(f"{_AUTOMATED}.push_changes", return_value=True),
    ):
        yield


def test_git_only_ok_line_set(caplog: pytest.LogCaptureFixture) -> None:
    """Git-only rebase ok, state clean → start line, end line, label line."""
    caplog.set_level(OUTPUT)
    with _git_only_patches(rebased=True), _verdict_patches("clean"):
        assert run_fix_conflict_workflow(_PROJECT_DIR, "claude") == 0

    lines = _output(caplog)
    assert lines == [
        _GIT_ONLY_START,
        "Fix conflict: ok - git-only rebase (<t>)",
        _label_line(),
    ]
    assert not [m for m in lines if SECTION_PATTERN.search(m)]
    assert not _problems(caplog)


def test_conflict_then_llm_ok_line_set(
    patched: SimpleNamespace,  # noqa: F811
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Conflict → LLM rebase ok → the summary's line set, no WARNING / ERROR."""
    caplog.set_level(OUTPUT)
    with _llm_patches(patched), _verdict_patches("clean"):
        assert run_fix_conflict_workflow(tmp_path, "claude") == 0

    assert _output(caplog) == [
        _GIT_ONLY_START,
        "Git-only rebase stopped on conflicts (likely in 2 file(s): a.py, b.py)"
        " - aborted, branch unchanged",
        "Rebase 2/2: LLM rebase onto origin/main",
        "Resolving 2 conflicted file(s) via LLM: a.py, b.py",
        "Conflicts resolved (<t>)",
        "Force-pushed feature (with lease)",
        "Fix conflict: ok - LLM rebase, 2 file(s) resolved, no regressions"
        " (<t>, checks <t>)",
        _label_line(),
    ]
    assert not [m for m in _output(caplog) if SECTION_PATTERN.search(m)]
    assert not _problems(caplog)


def test_conflict_then_llm_failed_line_set(
    patched: SimpleNamespace,  # noqa: F811
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Conflict → LLM rebase fails on a regression, state dirty → banner, no end line."""
    caplog.set_level(OUTPUT)
    patched.all_checks.side_effect = [
        _checked(),
        _checked(*_REGRESSION),
        _checked(*_REGRESSION),
    ]
    monkeypatch.setattr(
        rebase_module, "_marker_filter_text", MagicMock(return_value="FILTER")
    )
    with _llm_patches(patched), _verdict_patches("dirty"):
        assert run_fix_conflict_workflow(tmp_path, "claude") == 1

    lines = _output(caplog)
    assert lines[:7] == [
        _GIT_ONLY_START,
        "Git-only rebase stopped on conflicts (likely in 2 file(s): a.py, b.py)"
        " - aborted, branch unchanged",
        "Rebase 2/2: LLM rebase onto origin/main",
        "Resolving 2 conflicted file(s) via LLM: a.py, b.py",
        "Conflicts resolved (<t>)",
        "Fixing 1 regression(s) (attempt 1/2)...",
        "LLM rebase failed: 1 unfixed regression(s); pre-rebase state restored",
    ]
    errors = [r.getMessage() for r in caplog.records if r.levelno == logging.ERROR]
    assert "WORKFLOW FAILED" in errors
    assert (
        "Error: still conflicting - rebase stopped on conflicts - "
        "1 unfixed regression(s); pre-rebase state restored"
    ) in errors
    assert not [m for m in errors if m.startswith("Fix conflict failed")]
    assert not _end_lines(caplog)
    assert "Rebase result:" not in " ".join(lines)


@pytest.mark.parametrize(
    ("outcome", "expected"),
    [
        (
            RebaseOutcome("dirty_tree", files=("x.py",)),
            "Fix conflict: ok - rebase did not complete (uncommitted changes in "
            "the working tree), but GitHub reports no conflict (<t>)",
        ),
        (
            RebaseOutcome("push_failed", "main", "abc1234"),
            "Fix conflict: ok - branch not pushed (push failed), "
            "but GitHub reports no conflict (<t>)",
        ),
        (
            RebaseOutcome(
                "push_failed",
                "main",
                "abc1234",
                llm_detail="LLM rebase succeeded, but the plain push was rejected",
            ),
            "Fix conflict: ok - branch not pushed (push failed - LLM rebase "
            "succeeded, but the plain push was rejected), "
            "but GitHub reports no conflict (<t>)",
        ),
    ],
)
def test_not_ok_outcome_but_clean_warns(
    caplog: pytest.LogCaptureFixture, outcome: RebaseOutcome, expected: str
) -> None:
    """Not-ok outcome, PR clean → one WARNING end line, then the label."""
    caplog.set_level(OUTPUT)
    with _outcome_patches("clean", outcome):
        assert run_fix_conflict_workflow(_PROJECT_DIR, "claude") == 0

    assert _warnings(caplog) == [expected]
    assert _output(caplog) == [_label_line()]


def test_branch_moved_warning_names_the_real_branch(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """``branch_moved`` → the WARNING end line names ``origin/<real branch>``."""
    caplog.set_level(OUTPUT)
    outcome = RebaseOutcome("branch_moved", "main", "abc1234")
    with (
        _outcome_patches("clean", outcome),
        patch(f"{_MODULE}.post_issue_comment"),
    ):
        assert run_fix_conflict_workflow(_PROJECT_DIR, "claude") == 0

    end_lines = _end_lines(caplog)
    assert len(end_lines) == 1
    assert f"origin/{_BRANCH} has commits this checkout does not have" in end_lines[0]
    assert "<branch>" not in end_lines[0]
    assert end_lines[0] in _warnings(caplog)


def test_llm_no_op_reports_llm_rebase(
    patched: SimpleNamespace,  # noqa: F811
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """LLM rebase exits 0 as a no-op → end line reports an LLM rebase with zero stats."""
    caplog.set_level(OUTPUT)
    patched.needs.return_value = (False, "up to date")
    with _llm_patches(patched), _verdict_patches("clean"):
        assert run_fix_conflict_workflow(tmp_path, "claude") == 0

    end_lines = _end_lines(caplog)
    assert end_lines == [
        "Fix conflict: ok - LLM rebase, 0 file(s) resolved, no regressions"
        " (<t>, checks <t>)"
    ]
    assert "git-only rebase" not in end_lines[0]


def test_unknown_state_after_ok_rebase_line_set(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Rebase ok, state still unknown → reworded line, then the end line."""
    caplog.set_level(OUTPUT)
    with _outcome_patches("unknown", RebaseOutcome("ok", "main", "abc1234")):
        assert run_fix_conflict_workflow(_PROJECT_DIR, "claude") == 0

    lines = _output(caplog)
    assert lines == [
        "GitHub has not computed the merge state yet; the rebase completed, "
        "so this is not a conflict",
        "Fix conflict: ok - git-only rebase (<t>)",
        _label_line(),
    ]
    assert not [m for m in lines if SECTION_PATTERN.search(m)]


@pytest.mark.parametrize("fixed", [1, 3])
def test_llm_ok_with_fixed_regressions_end_line(
    caplog: pytest.LogCaptureFixture, fixed: int
) -> None:
    """LLM rebase ok after the fix loop → end line reports ``N regression(s) fixed``."""
    caplog.set_level(OUTPUT)
    outcome = RebaseOutcome(
        "ok", "main", "abc1234", llm_stats=LlmRebaseStats(2, fixed, 90.0)
    )
    with _outcome_patches("clean", outcome):
        assert run_fix_conflict_workflow(_PROJECT_DIR, "claude") == 0

    assert _end_lines(caplog) == [
        f"Fix conflict: ok - LLM rebase, 2 file(s) resolved, {fixed} regression(s)"
        " fixed (<t>, checks <t>)"
    ]
    assert not _problems(caplog)


def test_auto_merge_end_line_precedes_auto_merge(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """``auto_merge=True`` → end line says ``auto-merge next`` before the merge runs."""
    caplog.set_level(OUTPUT)
    end_lines_at_merge: list[list[str]] = []

    def merge(*_args: Any) -> MagicMock:
        end_lines_at_merge.append(_end_lines(caplog))
        return MagicMock()

    with (
        _outcome_patches("clean", RebaseOutcome("ok", "main", "abc1234")),
        patch(f"{_MODULE}.resolve_merge_issue_number", return_value=_ISSUE),
        patch(f"{_MODULE}.run_auto_merge", side_effect=merge),
        patch(f"{_MODULE}.finish_auto_merge", return_value=0),
    ):
        assert run_fix_conflict_workflow(_PROJECT_DIR, "claude", auto_merge=True) == 0

    assert end_lines_at_merge == [
        ["Fix conflict: ok - git-only rebase, auto-merge next (<t>)"]
    ]


@pytest.mark.parametrize("reason", [r for r in get_args(RebaseReason) if r != "ok"])
def test_plain_reason_rewords_every_failure_reason(reason: RebaseReason) -> None:
    """Every not-ok reason has plain words, never the raw identifier."""
    text = _plain_reason(RebaseOutcome(reason), _BRANCH)
    assert text
    assert text != reason
    assert "{branch}" not in text


def test_plain_reason_appends_llm_detail() -> None:
    """``llm_detail`` follows the plain reason."""
    outcome = RebaseOutcome("conflict", llm_detail="binary conflict in x.png")
    assert (
        _plain_reason(outcome, _BRANCH)
        == "rebase stopped on conflicts - binary conflict in x.png"
    )
