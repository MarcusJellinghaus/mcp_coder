"""Phase lines of the implement workflow.

``task`` (per tracker step), ``prerequisites``, ``task_tracker_prep`` and
``finalisation``; shared helpers nested in a task log at their own level only.
"""

from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.llm.interface import LLMAuthError
from mcp_coder.workflows.implement.constants import BLOCKED_FILE, MAX_NO_CHANGE_RETRIES
from mcp_coder.workflows.implement.core import run_implement_workflow
from mcp_coder.workflows.implement.finalisation import run_finalisation
from mcp_coder.workflows.implement.task_processing import process_single_task
from mcp_coder.workflows.implement.task_tracker_prep import TrackerPrepError

PhaseLines = Callable[[], list[dict[str, str]]]

_TASK = "mcp_coder.workflows.implement.task_processing"
_CORE = "mcp_coder.workflows.implement.core"
_FINAL = "mcp_coder.workflows.implement.finalisation"
_COMMIT = "mcp_coder.workflow_steps.commit"

# Step 1 done, step 2 open: the current step is 2
TRACKER_STEP_2 = """# Task Status Tracker

## Tasks

### Step 1: Setup

- [x] Create test file

### Step 2: Feature

- [ ] Implement feature X

## Pull Request

- [ ] PR review
"""

TRACKER_ALL_DONE = """# Task Status Tracker

## Tasks

### Step 1: Setup

- [x] Create test file

## Pull Request

- [ ] PR review
"""

_CHANGED = {"staged": ["file.py"], "modified": [], "untracked": []}
_UNCHANGED: dict[str, list[str]] = {"staged": [], "modified": [], "untracked": []}


def _project(tmp_path: Path, tracker: str = TRACKER_STEP_2) -> Path:
    """Write ``tracker`` to ``tmp_path/pr_info/TASK_TRACKER.md``; return tmp_path."""
    pr_info = tmp_path / "pr_info"
    pr_info.mkdir(exist_ok=True)
    (pr_info / "TASK_TRACKER.md").write_text(tracker, encoding="utf-8")
    return tmp_path


def _llm_response(text: str = "Response") -> dict[str, Any]:
    """Return a minimal LLMResponseDict-compatible dict."""
    return {
        "version": "1.0",
        "timestamp": "2025-10-01T10:30:00",
        "text": text,
        "session_id": "test-session-id",
        "provider": "claude",
        "raw_response": {},
    }


def _of(lines: list[dict[str, str]], phase: str) -> list[dict[str, str]]:
    """Return the lines of one phase, in log order."""
    return [line for line in lines if line["phase"] == phase]


def _assert_one_pair(
    lines: list[dict[str, str]], phase: str, status: str = "ok"
) -> list[dict[str, str]]:
    """Assert exactly one start and one end line, the end with ``status``."""
    own = _of(lines, phase)
    assert [line["event"] for line in own] == ["start", "end"]
    assert own[1]["status"] == status
    return own


@pytest.fixture
def task_mocks() -> Iterator[dict[str, MagicMock]]:
    """Patch the LLM, git status and helpers of ``process_single_task`` for success."""
    with (
        patch(f"{_TASK}.get_prompt", return_value="Template") as get_prompt,
        patch(f"{_TASK}.prompt_llm", return_value=_llm_response()) as prompt_llm,
        patch(f"{_TASK}.store_session") as store_session,
        patch(f"{_TASK}.get_full_status", return_value=_CHANGED) as status,
        patch(f"{_TASK}.run_formatters", return_value=True) as formatters,
        patch(f"{_TASK}._count_incomplete_tasks", return_value=0) as count,
    ):
        yield {
            "get_prompt": get_prompt,
            "prompt_llm": prompt_llm,
            "store_session": store_session,
            "get_full_status": status,
            "run_formatters": formatters,
            "count": count,
        }


class TestTaskPhase:
    """``task`` phase of ``process_single_task``."""

    def test_completed_task_logs_ok_with_step(
        self,
        tmp_path: Path,
        phase_lines: PhaseLines,
        task_mocks: dict[str, MagicMock],
    ) -> None:
        """A completed task logs one ``task`` pair with the tracker step, ``ok``."""
        with (
            patch(f"{_TASK}.commit_changes", return_value=True),
            patch(f"{_TASK}.push_changes", return_value=True),
        ):
            outcome = process_single_task(_project(tmp_path), "claude")

        assert outcome.reason == "completed"
        own = _assert_one_pair(phase_lines(), "task")
        assert [line["step"] for line in own] == ["2", "2"]

    @pytest.mark.parametrize(
        ("attempt", "status"),
        [(1, "ok"), (MAX_NO_CHANGE_RETRIES, "error")],
    )
    def test_no_changes_is_ok_while_retries_remain(
        self,
        tmp_path: Path,
        phase_lines: PhaseLines,
        task_mocks: dict[str, MagicMock],
        attempt: int,
        status: str,
    ) -> None:
        """A retried ``no_changes`` attempt is ``ok``; the last attempt is ``error``."""
        task_mocks["get_full_status"].return_value = _UNCHANGED

        outcome = process_single_task(_project(tmp_path), "claude", attempt=attempt)

        assert outcome.reason == "no_changes"
        _assert_one_pair(phase_lines(), "task", status=status)

    def test_llm_error_logs_error(
        self,
        tmp_path: Path,
        phase_lines: PhaseLines,
        task_mocks: dict[str, MagicMock],
    ) -> None:
        """An ``error`` outcome ends the ``task`` phase with ``error``."""
        task_mocks["prompt_llm"].side_effect = RuntimeError("LLM error")

        outcome = process_single_task(_project(tmp_path), "claude")

        assert outcome.reason == "error"
        _assert_one_pair(phase_lines(), "task", status="error")

    def test_blocked_logs_error(
        self,
        tmp_path: Path,
        phase_lines: PhaseLines,
        task_mocks: dict[str, MagicMock],
    ) -> None:
        """A ``blocked`` outcome ends the ``task`` phase with ``error``."""
        project_dir = _project(tmp_path)

        def _write_marker(*_args: object, **_kwargs: object) -> dict[str, Any]:
            (project_dir / BLOCKED_FILE).write_text("cannot proceed", encoding="utf-8")
            return _llm_response()

        task_mocks["prompt_llm"].side_effect = _write_marker

        outcome = process_single_task(project_dir, "claude")

        assert outcome.reason == "blocked"
        _assert_one_pair(phase_lines(), "task", status="error")

    def test_no_task_logs_no_task_line(
        self, tmp_path: Path, phase_lines: PhaseLines
    ) -> None:
        """A pass that finds no incomplete task opens no ``task`` phase."""
        outcome = process_single_task(_project(tmp_path, TRACKER_ALL_DONE), "claude")

        assert outcome.reason == "no_tasks"
        assert not _of(phase_lines(), "task")

    def test_commit_and_push_nest_inside_task_once(
        self,
        tmp_path: Path,
        phase_lines: PhaseLines,
        task_mocks: dict[str, MagicMock],
    ) -> None:
        """The real commit / push helpers log one pair each, inside ``task``."""
        with (
            patch(
                f"{_COMMIT}.get_working_tree_status",
                return_value={"success": True, "clean": False, "error": None},
            ),
            patch(
                f"{_COMMIT}.generate_commit_message_with_llm",
                return_value=(True, "feat: x", None),
            ),
            patch(
                f"{_COMMIT}.commit_all_changes",
                return_value={
                    "success": True,
                    "commit_hash": "abc1234",
                    "error": None,
                },
            ),
            patch(f"{_COMMIT}.git_push", return_value={"success": True, "error": None}),
        ):
            outcome = process_single_task(_project(tmp_path), "claude")

        assert outcome.reason == "completed"
        lines = phase_lines()
        _assert_one_pair(lines, "task")
        _assert_one_pair(lines, "commit")
        _assert_one_pair(lines, "push")
        order = [(line["phase"], line["event"]) for line in lines]
        assert order.index(("task", "start")) < order.index(("commit", "start"))
        assert order.index(("commit", "end")) < order.index(("push", "start"))
        assert order.index(("push", "end")) < order.index(("task", "end"))


class TestWorkflowPhases:
    """``prerequisites``, ``task_tracker_prep`` and ``finalisation`` phases."""

    def test_unclean_git_logs_prerequisites_error(
        self, phase_lines: PhaseLines
    ) -> None:
        """A failed prerequisite logs one ``prerequisites`` pair, ``error``."""
        with patch(f"{_CORE}.check_git_clean", return_value=False):
            result = run_implement_workflow(Path("/test/project"), "claude")

        assert result == 1
        _assert_one_pair(phase_lines(), "prerequisites", status="error")

    def test_tracker_prep_error_logs_error(self, phase_lines: PhaseLines) -> None:
        """A ``TrackerPrepError`` ends the ``task_tracker_prep`` phase with ``error``."""
        with (
            patch(f"{_CORE}.check_git_clean", return_value=True),
            patch(f"{_CORE}.check_main_branch", return_value=True),
            patch(f"{_CORE}.check_prerequisites", return_value=True),
            patch(f"{_CORE}._attempt_rebase_and_push"),
            patch(
                f"{_CORE}.prepare_task_tracker",
                side_effect=TrackerPrepError("task_tracker_prep_failed", "failed"),
            ),
            patch(
                "mcp_coder.workflows.implement.failure_reporting."
                "handle_workflow_failure"
            ),
        ):
            result = run_implement_workflow(Path("/test/project"), "claude")

        assert result == 1
        lines = phase_lines()
        _assert_one_pair(lines, "prerequisites")
        _assert_one_pair(lines, "task_tracker_prep", status="error")

    def test_finalisation_auth_error_logs_error(
        self, tmp_path: Path, phase_lines: PhaseLines
    ) -> None:
        """An ``LLMAuthError`` propagates and ends ``finalisation`` with ``error``."""
        with (
            patch(f"{_FINAL}.has_incomplete_work", return_value=True),
            patch(f"{_FINAL}.prepare_llm_environment", return_value={}),
            patch(f"{_FINAL}.prompt_llm", side_effect=LLMAuthError("logged out")),
            pytest.raises(LLMAuthError),
        ):
            run_finalisation(tmp_path, "claude")

        _assert_one_pair(phase_lines(), "finalisation", status="error")
