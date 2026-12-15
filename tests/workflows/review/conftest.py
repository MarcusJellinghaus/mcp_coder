"""Shared fixtures/helpers for the review after-steps + gate tests.

The ``env`` fixture patches every external the core loop + after-steps touch
and exposes the mocks; it is injected via pytest conftest discovery. The
``_status``/``_resp``/``_reviewer`` response builders, the ``_run`` workflow
entrypoint and the ``_label_transition`` assertion helper are plain functions
imported directly by the sibling test modules
(``test_core_after_steps`` and ``test_core_gates``).

Call order per round mirrors Step 7:
    1. fresh reviewer (``session_id=None``)               -> prompt_llm call
    2. supervisor verdict (persistent session)            -> prompt_llm call
    3. (only on a ``tasks`` verdict) reviewer resume       -> prompt_llm call
"""

from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest

from mcp_coder.checks.branch_status import CIStatus
from mcp_coder.workflow_steps.rebase import RebaseOutcome
from mcp_coder.workflow_utils import failure_handling
from mcp_coder.workflows.review import (
    after_steps,
    core,
    gates,
    handoff,
    reviewer,
    steps,
)
from mcp_coder.workflows.review.config import REVIEW_IMPLEMENTATION

# --- verdict payloads -------------------------------------------------------

_DISMISS = '```json\n{"decision": "dismiss"}\n```'
_TASKS = '```json\n{"decision": "tasks", "tasks": ["Fix the bug at foo.py:1"]}\n```'

_REPORT = "foo.py:1 — high — something is wrong"
_REPORT_MEDIUM = "foo.py:1 — medium — a moderate concern"


def _status(
    text: str | None = None,
    undeterminable: bool = False,
    ci_status: CIStatus = CIStatus.PASSED,
    pr_found: bool = False,
    pr_number: int | None = None,
) -> SimpleNamespace:
    """Build a branch-status stand-in with the fields the review loop reads."""
    return SimpleNamespace(
        pr_feedback_text=text,
        pr_feedback_undeterminable=undeterminable,
        ci_status=ci_status,
        pr_found=pr_found,
        pr_number=pr_number,
    )


def _resp(text: str, session_id: str = "sup-1") -> dict[str, Any]:
    """Build a minimal LLMResponseDict-shaped mock response."""
    return {
        "text": text,
        "session_id": session_id,
        "version": "1.0",
        "timestamp": "2026-01-01T00:00:00",
        "provider": "claude",
        "raw_response": {},
    }


def _reviewer(text: str = _REPORT, session_id: str = "rev-1") -> dict[str, Any]:
    """Reviewer response (distinct session id from the supervisor)."""
    return _resp(text, session_id=session_id)


@pytest.fixture(autouse=True)
def _branch_head(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the shared comment builder's branch/HEAD lookup off real git."""
    monkeypatch.setattr(
        "mcp_coder.workflow_utils.failure_handling._branch_head",
        lambda _project_dir: ("feat", "abc1234"),
    )


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """Patch every external the core loop + after-steps touch; expose the mocks."""
    mocks = SimpleNamespace()

    mocks.prompt_llm = MagicMock(name="prompt_llm")
    monkeypatch.setattr(reviewer, "prompt_llm", mocks.prompt_llm)

    monkeypatch.setattr(reviewer, "prepare_llm_environment", MagicMock(return_value={}))
    monkeypatch.setattr(
        reviewer, "get_branch_name_for_logging", MagicMock(return_value="1072-review")
    )

    mocks.run_formatters = MagicMock(return_value=True)
    monkeypatch.setattr(steps, "run_formatters", mocks.run_formatters)
    mocks.commit_changes = MagicMock(return_value=True)
    monkeypatch.setattr(steps, "commit_changes", mocks.commit_changes)
    mocks.push_changes = MagicMock(return_value=True)
    monkeypatch.setattr(steps, "push_changes", mocks.push_changes)

    mocks.get_latest_commit_sha = MagicMock(return_value="SHA0")
    monkeypatch.setattr(steps, "get_latest_commit_sha", mocks.get_latest_commit_sha)
    # By default every round registers a change outside the review logs.
    # steps.round_applied calls through the after_steps module, so this patch
    # reaches it.
    mocks.round_applied = MagicMock(return_value=True)
    monkeypatch.setattr(after_steps, "round_applied", mocks.round_applied)

    monkeypatch.setattr(
        after_steps, "get_current_branch_name", MagicMock(return_value="1072-review")
    )
    # The SHA _after_steps pins the CI poll to (the commit the rebase pushed).
    mocks.steps_get_latest_commit_sha = MagicMock(return_value="PUSHEDSHA")
    monkeypatch.setattr(
        after_steps, "get_latest_commit_sha", mocks.steps_get_latest_commit_sha
    )
    mocks.issue_manager = MagicMock(name="IssueManager")
    monkeypatch.setattr(handoff, "IssueManager", mocks.issue_manager)

    # Whole-tree log flush (handoff._flush_round_log commit + push, used by the
    # abort paths): mocked so the flush never touches real git; tests assert the
    # commit fired.
    mocks.commit_all_changes = MagicMock(
        return_value={
            "success": True,
            "commit_hash": "FLUSHSHA",
            "error": None,
            "error_category": None,
            "returncode": 0,
            "stderr": "",
        }
    )
    monkeypatch.setattr(handoff, "commit_all_changes", mocks.commit_all_changes)
    mocks.flush_push = MagicMock(return_value=True)
    monkeypatch.setattr(handoff, "push_changes", mocks.flush_push)

    # Scoped log flush (handoff._flush_round_log with only=, used by the
    # top-of-loop flush and _route_to_human): without these it would run against
    # the non-repo tmp_path, where stage_specific_files returns False and
    # nothing is ever committed.
    mocks.stage_specific_files = MagicMock(return_value=True)
    monkeypatch.setattr(handoff, "stage_specific_files", mocks.stage_specific_files)
    mocks.commit_paths = MagicMock(
        return_value={
            "success": True,
            "commit_hash": "LOGSHA",
            "error": None,
            "error_category": None,
            "returncode": 0,
            "stderr": "",
        }
    )
    monkeypatch.setattr(handoff, "commit_paths", mocks.commit_paths)
    mocks.unstage_paths = MagicMock(
        return_value={"success": True, "error": None, "returncode": 0, "stderr": ""}
    )
    monkeypatch.setattr(handoff, "unstage_paths", mocks.unstage_paths)

    mocks.apply_final_label = MagicMock(return_value=0)
    monkeypatch.setattr(handoff, "apply_final_label", mocks.apply_final_label)
    # The runtime reports aborts and crashes through this one patch point.
    mocks.handle_workflow_failure = MagicMock()
    monkeypatch.setattr(
        failure_handling, "handle_workflow_failure", mocks.handle_workflow_failure
    )

    # After-steps externals: default to a clean rebase + green CI + a base branch.
    mocks.detect_base_branch = MagicMock(return_value="main")
    monkeypatch.setattr(after_steps, "detect_base_branch", mocks.detect_base_branch)
    mocks.attempt_rebase_and_push = MagicMock(
        return_value=RebaseOutcome("ok", "main", "abc1234")
    )
    monkeypatch.setattr(
        after_steps, "rebase_with_llm_fallback", mocks.attempt_rebase_and_push
    )
    mocks.check_and_fix_ci = MagicMock(return_value=True)
    monkeypatch.setattr(after_steps, "check_and_fix_ci", mocks.check_and_fix_ci)

    # PR-feedback fetch (implementation lane): default to a report with no open
    # feedback so existing tests see no note; individual tests override the
    # return value to exercise the threading.
    mocks.collect_branch_status = MagicMock(return_value=_status())
    monkeypatch.setattr(steps, "collect_branch_status", mocks.collect_branch_status)

    # Gate 2 (exit guard) fetches branch status via gates.collect_branch_status,
    # a *separate* reference from the PR-feedback fetch above. Default to a
    # proven-green report so the dismiss path succeeds; individual tests override
    # the ci_status to exercise the guard.
    mocks.gate_collect_branch_status = MagicMock(return_value=_status())
    monkeypatch.setattr(
        gates, "collect_branch_status", mocks.gate_collect_branch_status
    )

    return mocks


def _run(project_dir: Path, **kwargs: Any) -> int:
    """Invoke the workflow (implementation lane) with label updates on."""
    params: dict[str, Any] = {
        "config": REVIEW_IMPLEMENTATION,
        "project_dir": project_dir,
        "provider": "claude",
        "update_issue_labels": True,
        "post_issue_comments": True,
    }
    params.update(kwargs)
    return core.run_review_workflow(**params)


def _label_transition(mock: MagicMock) -> tuple[str, str]:
    """Return the (from_label_id, to_label_id) of the last final-label call."""
    _, from_id, to_id = mock.call_args.args
    return from_id, to_id
