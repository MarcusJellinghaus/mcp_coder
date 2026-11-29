"""OUTPUT start lines of the implement workflow stages."""

import logging
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflow_steps.rebase import RebaseOutcome
from mcp_coder.workflow_utils.task_tracker import TASK_TRACKER_TEMPLATE
from mcp_coder.workflows.implement.check_loop import CheckOutcome
from mcp_coder.workflows.implement.constants import implement_label
from mcp_coder.workflows.implement.core import (
    _log_tracker_overview,
    run_implement_workflow,
)
from mcp_coder.workflows.implement.finalisation import run_finalisation
from mcp_coder.workflows.implement.task_processing import (
    TaskOutcome,
    process_single_task,
    process_task_with_retry,
)
from mcp_coder.workflows.implement.task_tracker_prep import (
    log_progress_summary,
    prepare_task_tracker,
)
from tests.section_pattern import SECTION_PATTERN

_TP = "mcp_coder.workflows.implement.task_processing"
_PREP = "mcp_coder.workflows.implement.task_tracker_prep"
_FIN = "mcp_coder.workflows.implement.finalisation"
_CORE = "mcp_coder.workflows.implement.core"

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
    """_log_tracker_overview logs the counts and the steps already done."""

    def test_counts_and_earlier_steps(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        caplog.set_level(OUTPUT)
        _write_tracker(tmp_path, ONE_OF_THREE_DONE)

        _log_tracker_overview(tmp_path)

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

        _log_tracker_overview(tmp_path)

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
            patch(f"{_CORE}.check_git_clean", return_value=True),
            patch(f"{_CORE}.check_main_branch", return_value=True),
            patch(f"{_CORE}.check_prerequisites", return_value=True),
            patch(
                f"{_CORE}._attempt_rebase_and_push", return_value=RebaseOutcome("ok")
            ),
            patch(f"{_CORE}.check_formatter_config", return_value=None),
            patch(f"{_CORE}.prepare_task_tracker"),
            patch(
                f"{_CORE}.process_task_with_retry",
                side_effect=[
                    TaskOutcome(True, "completed"),
                    TaskOutcome(False, "no_tasks"),
                ],
            ),
            patch(f"{_CORE}.prepare_llm_environment", return_value={}),
            patch(f"{_CORE}.check_and_fix", return_value=CheckOutcome("clean")),
            patch(f"{_CORE}.run_formatters", return_value=True),
            patch(f"{_CORE}.get_full_status", return_value=_UNCHANGED),
            patch(f"{_CORE}.run_finalisation", return_value=True),
            patch(f"{_CORE}.get_current_branch_name", return_value="feat"),
            patch(f"{_CORE}.get_latest_commit_sha", return_value="abc1234"),
            patch(f"{_CORE}.check_and_fix_ci", return_value=True),
            patch(f"{_CORE}._fail", return_value=1) as fail,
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
