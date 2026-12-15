"""OUTPUT lines of the implement workflow: start lines, outcomes, end line."""

import logging
import re
from contextlib import ExitStack
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.config.label_config import (
    build_label_lookups,
    get_labels_config_path,
    load_labels_config,
)
from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.utils.toolkit import ActionResult, Finding
from mcp_coder.workflow_steps.ci_polling import _short_sha
from mcp_coder.workflow_steps.rebase import RebaseOutcome, RebaseReason
from mcp_coder.workflow_utils.task_tracker import TASK_TRACKER_TEMPLATE
from mcp_coder.workflows.implement.check_loop import CheckOutcome
from mcp_coder.workflows.implement.constants import implement_label
from mcp_coder.workflows.implement.core import run_implement_workflow
from mcp_coder.workflows.implement.finalisation import run_finalisation
from mcp_coder.workflows.implement.task_processing import (
    TaskOutcome,
    process_single_task,
    process_task_with_retry,
)
from mcp_coder.workflows.implement.task_tracker_prep import (
    log_progress_summary,
    log_tracker_overview,
    prepare_task_tracker,
)
from tests.section_pattern import SECTION_PATTERN

_TP = "mcp_coder.workflows.implement.task_processing"
_PREP = "mcp_coder.workflows.implement.task_tracker_prep"
_FIN = "mcp_coder.workflows.implement.finalisation"
_CORE = "mcp_coder.workflows.implement.core"
_STEPS = "mcp_coder.workflows.implement.steps"
_DEF = "mcp_coder.workflows.implement.definition"
_RT = "mcp_coder.workflow_utils.runtime"
_FORMATTER_CONFIG = "mcp_coder.workflow_steps.commit.check_formatter_config"
_HANDLER = "mcp_coder.workflow_utils.failure_handling.handle_workflow_failure"

ONE_OF_THREE_DONE = (
    "# Task Status Tracker\n\n"
    "## Tasks\n\n"
    "### Step 1: Setup\n"
    "- [x] Implementation\n"
    "- [x] Quality checks\n\n"
    "### Step 2: Parser\n"
    "- [ ] Implementation\n"
    "- [ ] Quality checks\n\n"
    "### Step 3: Docs\n"
    "- [ ] Implementation\n\n"
    "## Pull Request\n"
    "- [ ] PR review\n"
)

POPULATED = (
    "# Task Status Tracker\n\n"
    "## Tasks\n\n"
    "### Step 1: Setup\n"
    "- [ ] Implementation\n"
    "- [ ] Quality checks\n\n"
    "## Pull Request\n"
    "- [ ] PR review\n"
)


def _llm_response(text: str = "LLM response") -> dict[str, Any]:
    return {
        "version": "1.0",
        "timestamp": "2025-10-01T10:30:00",
        "text": text,
        "session_id": "test-session-id",
        "provider": "claude",
        "raw_response": {},
    }


def _output_lines(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.levelno == OUTPUT]


def _info_lines(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.levelno == logging.INFO]


class TestImplementLabel:
    """implement_label names the stage like its commit."""

    def test_step_form(self) -> None:
        assert implement_label((3, 15)) == "Implement step 3/15"

    def test_plain_form(self) -> None:
        assert implement_label() == "Implement"
        assert implement_label(None) == "Implement"


def _run_task(
    step: tuple[int, int, str] | None,
    status: list[dict[str, list[str]]],
    *,
    attempts: bool = False,
) -> tuple[TaskOutcome, MagicMock]:
    """Run process_single_task (or the retry loop) with mocked collaborators."""
    with (
        patch(
            f"{_TP}.get_incomplete_tasks_and_step",
            return_value=(["Step 2: Implementation", "Step 2: Quality"], step),
        ),
        patch(f"{_TP}._count_incomplete_tasks", return_value=1),
        patch(f"{_TP}.get_prompt", return_value="Template"),
        patch(f"{_TP}.prompt_llm", return_value=_llm_response()),
        patch(f"{_TP}.store_session"),
        patch(f"{_TP}.get_full_status", side_effect=status),
        patch(f"{_TP}.run_formatters", return_value=True),
        patch(f"{_TP}.commit_changes", return_value=True) as mock_commit,
        patch(f"{_TP}.push_changes", return_value=True),
    ):
        if attempts:
            outcome = process_task_with_retry(Path("/test/project"), "claude")
        else:
            outcome = process_single_task(Path("/test/project"), "claude")
    return outcome, mock_commit


_CHANGED = {"staged": [], "modified": ["src/x.py"], "untracked": []}
_UNCHANGED: dict[str, list[str]] = {"staged": [], "modified": [], "untracked": []}


class TestTaskStartLine:
    """process_single_task opens each task with one start line."""

    def test_step_start_line(self, caplog: pytest.LogCaptureFixture) -> None:
        caplog.set_level(OUTPUT)

        outcome, mock_commit = _run_task((2, 15, "Title"), [_CHANGED])

        assert outcome.success is True
        lines = _output_lines(caplog)
        assert lines == ["Implement step 2/15: Title"]
        assert SECTION_PATTERN.search(lines[0])
        assert mock_commit.call_args.kwargs["label"] == "Implement step 2/15"

    def test_step_start_line_keeps_found_next_task_at_info(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        caplog.set_level(logging.INFO)

        _run_task((2, 15, "Title"), [_CHANGED])

        assert "Found next task: Step 2: Implementation" in _info_lines(caplog)

    def test_no_step_names_the_task(self, caplog: pytest.LogCaptureFixture) -> None:
        caplog.set_level(logging.INFO)

        _, mock_commit = _run_task(None, [_CHANGED])

        lines = _output_lines(caplog)
        assert lines == ["Implement: Step 2: Implementation"]
        assert SECTION_PATTERN.search(lines[0])
        assert not any(m.startswith("Found next task") for m in _info_lines(caplog))
        assert mock_commit.call_args.kwargs["label"] == "Implement"

    def test_retries_log_the_start_line_once(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        caplog.set_level(logging.INFO)

        outcome, _ = _run_task(
            (2, 15, "Title"), [_UNCHANGED, _UNCHANGED, _CHANGED], attempts=True
        )

        assert outcome.success is True
        assert _output_lines(caplog) == ["Implement step 2/15: Title"]

    def test_commit_line_is_no_section_start(self) -> None:
        line = (
            "Changes committed successfully: abc1234 - Implement step 2/15: "
            "add the parser"
        )
        assert not SECTION_PATTERN.search(line)


class TestTrackerPreparationStartLine:
    """prepare_task_tracker logs a start line only when it does work."""

    @staticmethod
    def _prepare(tmp_path: Path, content: str) -> MagicMock:
        (tmp_path / "pr_info" / "steps").mkdir(parents=True, exist_ok=True)
        tracker = tmp_path / "pr_info" / "TASK_TRACKER.md"
        tracker.write_text(content, encoding="utf-8")

        def populate(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
            tracker.write_text(POPULATED, encoding="utf-8")
            return _llm_response()

        with (
            patch(f"{_PREP}.prepare_llm_environment", return_value={}),
            patch(f"{_PREP}.get_prompt", return_value="prompt"),
            patch(f"{_PREP}.get_branch_name_for_logging", return_value="branch"),
            patch(f"{_PREP}.prompt_llm", side_effect=populate),
            patch(f"{_PREP}.store_session"),
            patch(
                f"{_PREP}.get_full_status",
                return_value={
                    "staged": [],
                    "modified": ["pr_info/TASK_TRACKER.md"],
                    "untracked": [],
                },
            ),
            patch(
                f"{_PREP}.commit_paths",
                return_value={"success": True, "commit_hash": "abc123"},
            ) as commit,
        ):
            prepare_task_tracker(tmp_path, "claude")
        return commit

    def test_populate_path_logs_start_line(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        caplog.set_level(OUTPUT)

        commit = self._prepare(tmp_path, TASK_TRACKER_TEMPLATE)

        lines = _output_lines(caplog)
        assert lines == ["Implement: task tracker preparation"]
        assert SECTION_PATTERN.search(lines[0])
        assert commit.call_args.args[0] == "Implement: add steps to task tracker"

    def test_populated_tracker_logs_nothing(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        caplog.set_level(OUTPUT)

        commit = self._prepare(tmp_path, POPULATED)

        assert not _output_lines(caplog)
        commit.assert_not_called()


class TestFinalisationStartLine:
    """run_finalisation logs a start line only with open tasks."""

    def test_open_tasks_log_start_line(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        caplog.set_level(OUTPUT)
        with (
            patch(f"{_FIN}.has_incomplete_work", return_value=True),
            patch(f"{_FIN}.prepare_llm_environment", return_value={}),
            patch(f"{_FIN}.prompt_llm", return_value=_llm_response()),
            patch(f"{_FIN}.store_session"),
            patch(f"{_FIN}.get_full_status", return_value=_UNCHANGED),
        ):
            assert run_finalisation(tmp_path, "claude") is True

        lines = _output_lines(caplog)
        assert lines == ["Implement: finalisation"]
        assert SECTION_PATTERN.search(lines[0])

    def test_no_open_tasks_log_nothing(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        caplog.set_level(OUTPUT)
        with patch(f"{_FIN}.has_incomplete_work", return_value=False):
            assert run_finalisation(tmp_path, "claude") is True

        assert not _output_lines(caplog)


def _write_tracker(project_dir: Path, content: str) -> None:
    (project_dir / "pr_info").mkdir(parents=True, exist_ok=True)
    (project_dir / "pr_info" / "TASK_TRACKER.md").write_text(content, encoding="utf-8")


class TestTrackerOverview:
    """log_tracker_overview logs the counts and the steps already done."""

    def test_counts_and_earlier_steps(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        caplog.set_level(OUTPUT)
        _write_tracker(tmp_path, ONE_OF_THREE_DONE)

        log_tracker_overview(tmp_path)

        lines = _output_lines(caplog)
        assert lines == [
            "Tracker: 3 steps, 1 done, 2 open",
            "Implement step 1/3: done in an earlier run",
        ]
        assert not SECTION_PATTERN.search(lines[0])
        assert SECTION_PATTERN.search(lines[1])

    def test_missing_tracker_logs_nothing(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        caplog.set_level(OUTPUT)

        log_tracker_overview(tmp_path)

        assert not _output_lines(caplog)


class TestProgressSummaryLevels:
    """The progress table is INFO at the start only, DEBUG afterwards."""

    def test_failure_line_at_given_level(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        caplog.set_level(logging.DEBUG)

        log_progress_summary(tmp_path, logging.DEBUG)

        levels = [
            r.levelno
            for r in caplog.records
            if "Could not generate progress summary" in r.getMessage()
        ]
        assert levels == [logging.DEBUG]
        assert not [r for r in caplog.records if r.levelno >= logging.WARNING]

    def test_workflow_logs_the_table_once_at_info(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        caplog.set_level(logging.DEBUG)
        _write_tracker(tmp_path, ONE_OF_THREE_DONE)

        with (
            patch(f"{_STEPS}.check_git_clean", return_value=True),
            patch(f"{_STEPS}.check_main_branch", return_value=True),
            patch(f"{_STEPS}.check_prerequisites", return_value=True),
            patch(
                f"{_STEPS}._attempt_rebase_and_push", return_value=RebaseOutcome("ok")
            ),
            patch(_FORMATTER_CONFIG, return_value=None),
            patch(f"{_STEPS}.prepare_task_tracker"),
            patch(
                f"{_STEPS}.process_task_with_retry",
                side_effect=[
                    TaskOutcome(True, "completed"),
                    TaskOutcome(False, "no_tasks"),
                ],
            ),
            patch(f"{_STEPS}.prepare_llm_environment", return_value={}),
            patch(f"{_STEPS}.check_and_fix", return_value=CheckOutcome("clean")),
            patch(f"{_STEPS}.run_formatters", return_value=True),
            patch(f"{_STEPS}.get_full_status", return_value=_UNCHANGED),
            patch(f"{_STEPS}.run_finalisation", return_value=True),
            patch(f"{_STEPS}.get_current_branch_name", return_value="feat"),
            patch(f"{_STEPS}.get_latest_commit_sha", return_value="abc1234"),
            patch(f"{_STEPS}.check_and_fix_ci", return_value=True),
            patch(_HANDLER) as fail,
        ):
            assert run_implement_workflow(tmp_path, "claude") == 0

        fail.assert_not_called()
        summary = [
            r.levelno
            for r in caplog.records
            if r.getMessage() == "TASK TRACKER PROGRESS SUMMARY"
        ]
        assert summary.count(logging.INFO) == 1
        assert not [level for level in summary if level >= OUTPUT]
        assert summary.count(logging.DEBUG) == 2
        assert not any("Final Progress:" in r.getMessage() for r in caplog.records)


_START, _END = 1000.0, 1065.0  # elapsed 65 s -> "1m 5s"
_REBASE_OK = RebaseOutcome("ok")


def _run_workflow(
    project_dir: Path,
    outcomes: list[TaskOutcome],
    *,
    final_label_rc: int | None = None,
    rebase: RebaseOutcome = _REBASE_OK,
) -> int:
    """Run run_implement_workflow with every step of the script mocked."""
    with ExitStack() as stack:
        for name, value in {
            "check_git_clean": True,
            "check_main_branch": True,
            "check_prerequisites": True,
            "_attempt_rebase_and_push": rebase,
            "prepare_task_tracker": None,
            "prepare_llm_environment": {},
            "check_and_fix": CheckOutcome("clean"),
            "run_formatters": True,
            "get_full_status": _UNCHANGED,
            "run_finalisation": True,
            "get_current_branch_name": "feat",
            "get_latest_commit_sha": "abc1234",
            "check_and_fix_ci": True,
        }.items():
            stack.enter_context(patch(f"{_STEPS}.{name}", return_value=value))
        stack.enter_context(patch(_FORMATTER_CONFIG, return_value=None))
        stack.enter_context(patch(f"{_DEF}.get_repo_flag", return_value=False))
        stack.enter_context(patch(_HANDLER))
        stack.enter_context(
            patch(f"{_STEPS}.process_task_with_retry", side_effect=outcomes)
        )
        stack.enter_context(patch(f"{_CORE}.time")).time.return_value = _START
        stack.enter_context(patch(f"{_RT}.time")).time.return_value = _END
        if final_label_rc is not None:
            stack.enter_context(
                patch(f"{_RT}.apply_final_label", return_value=final_label_rc)
            )
        return run_implement_workflow(
            project_dir, "claude", update_issue_labels=final_label_rc is not None
        )


class TestRebaseOutcomeLine:
    """A not-ok git-only rebase logs one plain line; the run continues."""

    def test_conflict_logs_plain_line_at_output(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        caplog.set_level(logging.DEBUG)
        outcome = RebaseOutcome(
            "conflict", "main", "abc1234", ("a.py", "b.py"), branch_unchanged=True
        )

        rc = _run_workflow(tmp_path, [TaskOutcome(False, "no_tasks")], rebase=outcome)

        assert rc == 0
        line = (
            "Before implementing: rebase stopped on conflicts (likely in 2 file(s):"
            " a.py, b.py) - aborted, branch unchanged; continuing without rebase"
        )
        assert _output_lines(caplog)[0] == line
        assert not SECTION_PATTERN.search(line)
        assert not [
            r
            for r in caplog.records
            if r.levelno >= logging.WARNING and r.name.startswith("mcp_coder")
        ]

    @pytest.mark.parametrize(
        ("reason", "level", "line"),
        [
            (
                "push_failed",
                logging.WARNING,
                "Before implementing: push failed - check origin/<branch> before"
                " re-running; continuing",
            ),
            (
                "no_base",
                OUTPUT,
                "Before implementing: no base branch detected;"
                " continuing without rebase",
            ),
        ],
    )
    def test_level_and_tail_per_reason(
        self,
        tmp_path: Path,
        caplog: pytest.LogCaptureFixture,
        reason: RebaseReason,
        level: int,
        line: str,
    ) -> None:
        caplog.set_level(logging.DEBUG)

        _run_workflow(
            tmp_path, [TaskOutcome(False, "no_tasks")], rebase=RebaseOutcome(reason)
        )

        records = [
            r.levelno
            for r in caplog.records
            if r.getMessage().startswith("Before implementing: ")
        ]
        assert records == [level]
        assert line in [r.getMessage() for r in caplog.records]

    def test_ok_logs_no_line(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        caplog.set_level(logging.DEBUG)

        _run_workflow(tmp_path, [TaskOutcome(False, "no_tasks")])

        assert not any(
            "Before implementing" in r.getMessage() or "Rebase result" in r.getMessage()
            for r in caplog.records
        )


class TestEndLine:
    """The end line names the total duration, only after a successful label."""

    def test_success_with_one_task(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        caplog.set_level(OUTPUT)

        rc = _run_workflow(
            tmp_path, [TaskOutcome(True, "completed"), TaskOutcome(False, "no_tasks")]
        )

        assert rc == 0
        end = _output_lines(caplog)[-1]
        assert end == (
            "Implement workflow completed successfully! Processed 1 task(s) in 1m 5s."
        )
        assert re.search(r" in \d+m \d+s\.$", end)
        assert not SECTION_PATTERN.search(end)

    def test_no_tasks(self, tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
        caplog.set_level(OUTPUT)

        rc = _run_workflow(tmp_path, [TaskOutcome(False, "no_tasks")])

        assert rc == 0
        end = _output_lines(caplog)[-1]
        assert end == (
            "No incomplete implementation tasks found - workflow complete in 1m 5s."
        )
        assert not SECTION_PATTERN.search(end)

    def test_failed_final_label_logs_no_end_line(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        caplog.set_level(logging.DEBUG)

        rc = _run_workflow(
            tmp_path,
            [TaskOutcome(True, "completed"), TaskOutcome(False, "no_tasks")],
            final_label_rc=1,
        )

        assert rc == 1
        messages = [r.getMessage() for r in caplog.records]
        assert not any("workflow completed successfully" in m for m in messages)
        assert not any("workflow complete in" in m for m in messages)


_TWO_STEPS = (
    "# Task Status Tracker\n\n"
    "## Tasks\n\n"
    "### Step 1: Setup\n"
    "- [x] Implementation\n"
    "- [x] Quality checks\n\n"
    "### Step 2: Title\n"
    "- [ ] Implementation\n"
    "- [ ] Quality checks\n\n"
    "## Pull Request\n"
    "- [x] PR review\n"
)
_TWO_STEPS_DONE = _TWO_STEPS.replace("- [ ]", "- [x]")

_CL = "mcp_coder.workflows.implement.check_loop"
_CI = "mcp_coder.workflow_steps.ci"
_LT = "mcp_coder.workflow_utils.label_transitions"
_SHA = "abc1234def5678"
_BRANCH = "1508-output-lines"
_OK = ActionResult(status="ok", summary="clean")
_FINDINGS = ActionResult(
    status="findings",
    summary="1 error",
    findings=[Finding(key="k", message="m")],
    fix_text="a.py:1 error",
)


def test_implement_output_line_set(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """A whole run logs exactly the short run log at OUTPUT, no duplicates."""
    caplog.set_level(OUTPUT)
    (tmp_path / "pr_info" / "steps").mkdir(parents=True)
    tracker = tmp_path / "pr_info" / "TASK_TRACKER.md"
    tracker.write_text(_TWO_STEPS, encoding="utf-8")

    def implement_task(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
        tracker.write_text(_TWO_STEPS_DONE, encoding="utf-8")
        return _llm_response()

    calls: dict[str, int] = {}

    def run_request(_loaded: Any, _dir: Path, request: str) -> ActionResult:
        calls[request] = calls.get(request, 0) + 1
        if request == "check@standard" and calls[request] == 1:
            return _FINDINGS
        return _OK

    loaded = MagicMock()
    loaded.config.bindings = {
        "implement_task": ("check@quick",),
        "implement_final": ("check@standard", "test@standard"),
    }
    ci_manager = MagicMock()
    ci_manager.get_latest_ci_status.return_value = {
        "run": {
            "status": "completed",
            "conclusion": "success",
            "commit_sha": _SHA,
            "run_ids": [1],
        }
    }
    issue_manager = MagicMock()
    issue_manager.transition_issue_label.return_value = True

    patches: dict[str, Any] = {
        # task_processing: the task path runs, the LLM and git are mocked
        f"{_TP}.prepare_llm_environment": {},
        f"{_TP}.llm_permissions": [],
        f"{_TP}.get_prompt": "Template",
        f"{_TP}.resolve_prompt_slots": {},
        f"{_TP}.get_branch_name_for_logging": _BRANCH,
        f"{_TP}.store_session": None,
        f"{_TP}.get_full_status": _CHANGED,
        f"{_TP}.run_formatters": True,
        f"{_TP}.commit_changes": True,
        f"{_TP}.push_changes": True,
        # check_loop: the toolkit, the fix turn's LLM and git are mocked
        f"{_CL}.load_toolkit": loaded,
        f"{_CL}.get_fragment": "FRAG",
        f"{_CL}.llm_permissions": [],
        f"{_CL}.toolkit_declares_bash_grants": False,
        f"{_CL}.get_branch_name_for_logging": _BRANCH,
        f"{_CL}.prompt_llm": _llm_response("fixed"),
        f"{_CL}.store_session": None,
        f"{_CL}.commit_all_changes": {"success": True, "commit_hash": None},
        f"{_CL}.push_changes": True,
        f"{_CL}.run_formatters": True,
        # steps: prerequisites, rebase and git
        f"{_STEPS}.check_git_clean": True,
        f"{_STEPS}.check_main_branch": True,
        f"{_STEPS}.check_prerequisites": True,
        f"{_STEPS}._attempt_rebase_and_push": RebaseOutcome("ok"),
        _FORMATTER_CONFIG: None,
        f"{_STEPS}.prepare_llm_environment": {},
        f"{_STEPS}.run_formatters": True,
        f"{_STEPS}.get_full_status": _UNCHANGED,
        f"{_STEPS}.commit_changes": True,
        f"{_STEPS}.push_changes": True,
        f"{_STEPS}.get_current_branch_name": _BRANCH,
        f"{_STEPS}.get_latest_commit_sha": _SHA,
        f"{_DEF}.get_repo_flag": False,
        # check_and_fix_ci externals
        f"{_CI}.CIResultsManager": ci_manager,
        f"{_CI}.get_latest_commit_sha": _SHA,
        # apply_final_label externals
        f"{_LT}.IssueManager": issue_manager,
        f"{_LT}.get_current_branch_name": _BRANCH,
        f"{_LT}.IssueBranchManager": MagicMock(),
        f"{_LT}.is_branch_linked_to_issue": True,
    }
    with ExitStack() as stack:
        for target, value in patches.items():
            stack.enter_context(patch(target, return_value=value))
        stack.enter_context(patch(f"{_TP}.prompt_llm", side_effect=implement_task))
        stack.enter_context(patch(f"{_CL}.run_request", side_effect=run_request))
        stack.enter_context(patch("mcp_coder.workflow_steps.ci_polling.time.sleep"))
        check_clock = stack.enter_context(patch(f"{_CL}.time"))
        check_clock.perf_counter.return_value = 0.0
        stack.enter_context(patch(f"{_CORE}.time")).time.return_value = _START
        stack.enter_context(patch(f"{_RT}.time")).time.return_value = _END

        rc = run_implement_workflow(tmp_path, "claude", update_issue_labels=True)

    assert rc == 0
    names = build_label_lookups(load_labels_config(get_labels_config_path()))[
        "id_to_name"
    ]
    lines = _output_lines(caplog)
    assert lines == [
        "Tracker: 2 steps, 1 done, 1 open",
        "Implement step 1/2: done in an earlier run",
        "Implement step 2/2: Title",
        "Implement: final checks",
        "check@standard: findings (0.0 s): 1 error",
        "check@standard: ok (0.0 s): clean",
        "test@standard: ok (0.0 s): clean",
        "Checks passed after 1 fix turns",
        "Implement: CI check",
        f"CI_PASSED: Pipeline succeeded (sha: {_short_sha(_SHA)})",
        f"Successfully updated issue #1508 label: {names['implementing']}"
        f" → {names['code_review']}",
        "Implement workflow completed successfully! Processed 1 task(s) in 1m 5s.",
    ]
    sections = [line for line in lines if SECTION_PATTERN.search(line)]
    assert sections == [
        "Implement step 1/2: done in an earlier run",
        "Implement step 2/2: Title",
        "Implement: final checks",
        "Implement: CI check",
    ]
