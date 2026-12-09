"""Plan-lane failure paths of :func:`run_review_workflow` (mocked LLM).

LLM, commit and push failures map to their failure labels; empty reports retry
inline; the guard nets an escape from ``body()``; deliberate failure comments
carry round, verdict and elapsed time.
"""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from mcp_coder.llm.interface import LLMTimeoutError
from mcp_coder.llm.providers.claude.claude_code_cli import McpServersUnavailableError
from mcp_coder.workflows.review import core, reviewer
from mcp_coder.workflows.review.config import REVIEW_PLAN
from tests.workflows.review.plan_lane_helpers import (
    _DISMISS,
    _TASKS,
    _resp,
    _reviewer,
    _run,
)


def test_timeout_maps_to_timeout_label(env: SimpleNamespace, tmp_path: Path) -> None:
    """An LLMTimeoutError from the reviewer maps to the timeout failure label."""
    env.prompt_llm.side_effect = LLMTimeoutError("slow")

    result = _run(tmp_path)

    assert result == 1
    failure = env.handle_workflow_failure.call_args.args[0]
    assert failure.category == REVIEW_PLAN.failure_labels["timeout"]


def test_mcp_unavailable_maps_to_mcp_label(
    env: SimpleNamespace, tmp_path: Path
) -> None:
    """A McpServersUnavailableError maps to the mcp failure label."""
    env.prompt_llm.side_effect = McpServersUnavailableError("down", {})

    result = _run(tmp_path)

    assert result == 1
    failure = env.handle_workflow_failure.call_args.args[0]
    assert failure.category == REVIEW_PLAN.failure_labels["mcp_unavailable"]
    assert "MCP servers unavailable" in env.handle_workflow_failure.call_args.args[1]


def test_commit_failure_fails_run_and_skips_push(
    env: SimpleNamespace, tmp_path: Path
) -> None:
    """commit_changes False -> return 1, general label, log entry, no push."""
    env.commit_changes.return_value = False
    env.prompt_llm.side_effect = [
        _reviewer(),
        _resp(_TASKS),
        _reviewer(session_id="rev-1"),
    ]

    result = _run(tmp_path)

    assert result == 1
    env.push_changes.assert_not_called()
    env.handle_workflow_failure.assert_called_once()
    failure = env.handle_workflow_failure.call_args.args[0]
    assert failure.category == REVIEW_PLAN.failure_labels["general"]
    assert "commit-failed" in failure.message

    log = (tmp_path / "pr_info" / "plan_review_log_1.md").read_text(encoding="utf-8")
    assert "commit-failed" in log


def test_push_failure_fails_run(env: SimpleNamespace, tmp_path: Path) -> None:
    """push_changes False -> return 1, general label, log entry."""
    env.push_changes.return_value = False
    env.prompt_llm.side_effect = [
        _reviewer(),
        _resp(_TASKS),
        _reviewer(session_id="rev-1"),
    ]

    result = _run(tmp_path)

    assert result == 1
    env.commit_changes.assert_called_once()
    env.handle_workflow_failure.assert_called_once()
    failure = env.handle_workflow_failure.call_args.args[0]
    assert failure.category == REVIEW_PLAN.failure_labels["general"]
    assert "push-failed" in failure.message

    log = (tmp_path / "pr_info" / "plan_review_log_1.md").read_text(encoding="utf-8")
    assert "push-failed" in log


# --- Step 5: broadened excepts + empty-report retry + enriched comment ------


def test_generic_exception_at_reviewer_fails_general(
    env: SimpleNamespace, tmp_path: Path
) -> None:
    """A generic (non-LLM) exception at the fresh reviewer is categorized general.

    The broadened ``except`` must catch it and route through ``_fail`` with the
    general label + a comment + exit 1 — never an uncaught escape.
    """
    env.prompt_llm.side_effect = RuntimeError("kaboom")

    result = _run(tmp_path)

    assert result == 1
    env.handle_workflow_failure.assert_called_once()
    failure = env.handle_workflow_failure.call_args.args[0]
    assert failure.category == REVIEW_PLAN.failure_labels["general"]
    assert "RuntimeError: kaboom" in env.handle_workflow_failure.call_args.args[1]
    # A generic exception is not retried — it fails on the first invocation.
    assert env.prompt_llm.call_count == 1


def test_empty_reports_retry_inline_then_fail_general(
    env: SimpleNamespace, tmp_path: Path
) -> None:
    """Whitespace-only reports are retried inline (no round consumed) then fail."""
    env.prompt_llm.side_effect = [
        _reviewer(text="   "),
        _reviewer(text="\n\t "),
        _reviewer(text="  "),
    ]

    result = _run(tmp_path)

    assert result == 1
    # The reviewer is re-invoked as an INNER retry, all within round 1.
    assert env.prompt_llm.call_count == core.EMPTY_REPORT_RETRIES
    failure = env.handle_workflow_failure.call_args.args[0]
    assert failure.category == REVIEW_PLAN.failure_labels["general"]
    # No round was consumed by the inner retry: the comment still reports round 1.
    comment = env.handle_workflow_failure.call_args.args[1]
    assert "**Stage:** Plan Review, round 1" in comment.splitlines()


def test_empty_then_valid_report_recovers(env: SimpleNamespace, tmp_path: Path) -> None:
    """A whitespace report retried once then valid proceeds to a normal verdict."""
    env.prompt_llm.side_effect = [
        _reviewer(text="   "),  # empty -> inner retry
        _reviewer(),  # valid report
        _resp(_DISMISS),  # supervisor -> dismiss
    ]

    result = _run(tmp_path)

    assert result == 0
    env.handle_workflow_failure.assert_not_called()


def test_empty_report_retries_pass_retry_index(
    env: SimpleNamespace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each fresh reviewer try gets its 0-based retry index and step name."""
    run_reviewer = MagicMock(wraps=reviewer._run_reviewer)
    monkeypatch.setattr(reviewer, "_run_reviewer", run_reviewer)
    env.prompt_llm.side_effect = [
        _reviewer(text="   "),
        _reviewer(text="  "),
        _reviewer(),
        _resp(_DISMISS),
    ]

    assert _run(tmp_path) == 0

    assert [c.kwargs["retry"] for c in run_reviewer.call_args_list] == [0, 1, 2]
    names = [c.kwargs["step_name"] for c in env.prompt_llm.call_args_list]
    assert names == [
        "review_round_1",
        "review_round_1_retry_1",
        "review_round_1_retry_2",
        "supervisor_round_1",
    ]


def test_body_escape_is_netted_by_guard(
    env: SimpleNamespace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A ``SystemExit`` escaping ``body()`` is netted (general) then re-raised.

    ``SystemExit`` (SIGTERM / ``sys.exit``) is not an ``Exception``, so it slips
    past the in-body classify-and-fail paths and is caught only by the guard,
    which maps it to the general label and re-raises.
    """
    net = MagicMock()
    monkeypatch.setattr(
        "mcp_coder.workflow_utils.failure_handling.handle_workflow_failure", net
    )
    env.prompt_llm.side_effect = SystemExit(1)

    with pytest.raises(SystemExit):
        _run(tmp_path)

    net.assert_called_once()
    failure = net.call_args.args[0]
    assert failure.category == REVIEW_PLAN.failure_labels["general"]
    comment = net.call_args.args[1]
    assert comment.splitlines()[0] == "## ❌ Plan Review Crashed"


def test_deliberate_fail_comment_carries_round_verdict_elapsed(
    env: SimpleNamespace, tmp_path: Path
) -> None:
    """A deliberate failure comment is enriched with round, verdict, elapsed."""
    env.commit_changes.return_value = False  # deliberate _fail after a tasks verdict
    env.prompt_llm.side_effect = [
        _reviewer(),
        _resp(_TASKS),
        _reviewer(session_id="rev-1"),
    ]

    result = _run(tmp_path)

    assert result == 1
    comment = env.handle_workflow_failure.call_args.args[1]
    lines = comment.splitlines()
    assert lines[0] == "## ❌ Plan Review Failed"
    assert "**Category:** Commit failed" in lines
    assert "**Stage:** Plan Review, round 1" in lines
    assert "**Verdict:** tasks" in lines
    assert any(line.startswith("**Elapsed:** ") for line in lines)
