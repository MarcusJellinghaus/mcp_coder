"""Step 7 — review engine core loop tests (mocked LLM).

These deterministic tests drive :func:`run_review_workflow` with a mocked
``prompt_llm`` and mocked git / label / failure helpers. They exercise the
shared loop against ``REVIEW_PLAN`` (``run_after_steps=False``), so the
``_after_steps`` stub always returns ``None`` here — Step 8 covers the
after-steps behaviour separately.

The ``env`` fixture comes from ``conftest.py`` (shared with the after-steps and
gate modules); the after-steps mocks it adds are inert in this lane.

Call order per round:
    1. fresh reviewer (``session_id=None``)               -> prompt_llm call
    2. supervisor verdict (persistent session)            -> prompt_llm call
    3. (only on a ``tasks`` verdict) reviewer resume       -> prompt_llm call

so the ``prompt_llm`` ``side_effect`` list is built to match that sequence.
"""

from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest

from mcp_coder.llm.interface import LLMTimeoutError
from mcp_coder.llm.providers.claude.claude_code_cli import McpServersUnavailableError
from mcp_coder.workflows.review import core, reviewer
from mcp_coder.workflows.review.config import REVIEW_PLAN

# --- verdict payloads -------------------------------------------------------

_DISMISS = '```json\n{"decision": "dismiss"}\n```'
_TASKS = '```json\n{"decision": "tasks", "tasks": ["Fix the bug at foo.py:1"]}\n```'
_ESCALATE = '```json\n{"decision": "escalate", "escalate_reason": "needs a human"}\n```'
_GARBAGE = "no verdict here, just prose"

_REPORT = "foo.py:1 — high — something is wrong"
_REPORT_LOW = "foo.py:1 — low — a minor nit"
_REPORT_NO_SEVERITY = "general prose about the code with no finding lines"


def _resp(text: str, session_id: str | None = "sup-1") -> dict[str, Any]:
    """Build a minimal LLMResponseDict-shaped mock response."""
    return {
        "text": text,
        "session_id": session_id,
        "version": "1.0",
        "timestamp": "2026-01-01T00:00:00",
        "provider": "claude",
        "raw_response": {},
    }


def _reviewer(text: str = _REPORT, session_id: str | None = "rev-1") -> dict[str, Any]:
    """Reviewer response (distinct session id from the supervisor)."""
    return _resp(text, session_id=session_id)


def _run(project_dir: Path, **kwargs: Any) -> int:
    """Invoke the workflow with label updates on unless overridden."""
    params: dict[str, Any] = {
        "config": REVIEW_PLAN,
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


def test_dismiss_round_one_succeeds(env: SimpleNamespace, tmp_path: Path) -> None:
    """A round-1 dismiss returns 0, sets the success label, posts no failure."""
    env.prompt_llm.side_effect = [_reviewer(), _resp(_DISMISS)]

    result = _run(tmp_path)

    assert result == 0
    env.handle_workflow_failure.assert_not_called()
    env.apply_final_label.assert_called_once()
    from_id, to_id = _label_transition(env.apply_final_label)
    assert from_id == REVIEW_PLAN.busy_label_id
    assert to_id == REVIEW_PLAN.success_label_id


@pytest.mark.parametrize("verdict", [_DISMISS, _ESCALATE])
def test_final_label_failure_returns_1_without_net(
    env: SimpleNamespace,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    verdict: str,
) -> None:
    """A failed final label (success or escalate) → exit 1, net stays silent."""
    net = MagicMock()
    monkeypatch.setattr(
        "mcp_coder.workflow_utils.failure_handling.handle_workflow_failure", net
    )
    env.apply_final_label.return_value = 1
    env.prompt_llm.side_effect = [_reviewer(), _resp(verdict)]

    result = _run(tmp_path)

    assert result == 1
    env.apply_final_label.assert_called_once()
    env.handle_workflow_failure.assert_not_called()
    net.assert_not_called()


def test_escalate_sets_escalate_label_and_logs_reason(
    env: SimpleNamespace, tmp_path: Path
) -> None:
    """An escalate verdict returns 0, escalate label, log reason, no failure.

    The handoff path also flushes the round log to the committed review log and
    posts a handoff comment carrying the escalate reason.
    """
    env.prompt_llm.side_effect = [_reviewer(), _resp(_ESCALATE)]

    result = _run(tmp_path)

    assert result == 0
    env.handle_workflow_failure.assert_not_called()
    from_id, to_id = _label_transition(env.apply_final_label)
    assert from_id == REVIEW_PLAN.busy_label_id
    assert to_id == REVIEW_PLAN.escalate_label_id
    # Handoff path: the last round's log is flushed (scoped to that file, never
    # the whole tree) and a comment is posted.
    env.commit_paths.assert_called()
    env.commit_all_changes.assert_not_called()
    lines = env.issue_manager.return_value.add_comment.call_args.args[1].splitlines()
    assert lines[0] == "## ❌ Plan Review Handed Off"
    assert "**Category:** Escalated by supervisor" in lines
    assert "**Reason:** needs a human" in lines
    assert "**Stage:** Plan Review, round 1" in lines

    log = (tmp_path / "pr_info" / "plan_review_log_1.md").read_text(encoding="utf-8")
    assert "needs a human" in log


def test_tasks_then_dismiss_resumes_reviewer(
    env: SimpleNamespace, tmp_path: Path
) -> None:
    """A tasks verdict resumes the reviewer session, then converges to success."""
    env.prompt_llm.side_effect = [
        _reviewer(),  # round 1 fresh reviewer
        _resp(_TASKS),  # round 1 supervisor -> tasks
        _reviewer(text="fixed", session_id="rev-1"),  # round 1 apply-tasks resume
        _reviewer(),  # round 2 fresh reviewer
        _resp(_DISMISS),  # round 2 supervisor -> dismiss
    ]

    result = _run(
        tmp_path,
        mcp_config="cfg.json",
        settings_file="s.json",
    )

    assert result == 0
    assert env.prompt_llm.call_count == 5
    # The apply-tasks call resumes the reviewer session and carries the task.
    apply_call = env.prompt_llm.call_args_list[2]
    assert apply_call.kwargs["session_id"] == "rev-1"
    assert "Fix the bug at foo.py:1" in apply_call.args[0]
    # The post-apply commit runs with the same session params as the reviewer
    # and carries the round's stage label.
    env.commit_changes.assert_called_once_with(
        tmp_path,
        "claude",
        mcp_config="cfg.json",
        settings_file="s.json",
        label="Plan review round 1",
    )
    env.push_changes.assert_called_once()
    _, to_id = _label_transition(env.apply_final_label)
    assert to_id == REVIEW_PLAN.success_label_id


def test_tasks_round_log_lands_at_the_next_round_entry(
    env: SimpleNamespace, tmp_path: Path
) -> None:
    """The plan lane honours the same loop-entry flush as the impl lane.

    ``review-plan`` runs no after-steps, so nothing rebases here — but the
    invariant is the loop's, not the rebase gate's: round 1's round-log write is
    committed (scoped, unpushed) before round 2 starts.
    """
    env.prompt_llm.side_effect = [
        _reviewer(),
        _resp(_TASKS),
        _reviewer(text="fixed", session_id="rev-1"),  # round 1 -> tasks
        _reviewer(),
        _resp(_DISMISS),  # round 2 -> dismiss
    ]

    assert _run(tmp_path) == 0

    # One scoped commit: round 1's log, landed at round 2's entry, naming that
    # file and nothing else.
    log_path = tmp_path / "pr_info" / "plan_review_log_1.md"
    env.stage_specific_files.assert_called_once_with([log_path], tmp_path)
    env.commit_paths.assert_called_once()
    # It does not push: the single push here is round 2's own terminal flush.
    assert env.flush_push.call_count == 1


def test_reviewer_is_fresh_each_round(env: SimpleNamespace, tmp_path: Path) -> None:
    """Each round's opening reviewer call uses a fresh (None) session id."""
    env.prompt_llm.side_effect = [
        _reviewer(),
        _resp(_TASKS),
        _reviewer(session_id="rev-1"),
        _reviewer(),
        _resp(_DISMISS),
    ]

    _run(tmp_path)

    # Calls 0 (round 1) and 3 (round 2) are the fresh reviewers.
    assert env.prompt_llm.call_args_list[0].kwargs["session_id"] is None
    assert env.prompt_llm.call_args_list[3].kwargs["session_id"] is None


def test_supervisor_session_recaptured(env: SimpleNamespace, tmp_path: Path) -> None:
    """The supervisor is resumed with the id returned by its previous turn."""
    env.prompt_llm.side_effect = [
        _reviewer(),
        _resp(_TASKS, session_id="sup-A"),  # round 1 supervisor returns sup-A
        _reviewer(session_id="rev-1"),
        _reviewer(),
        _resp(_DISMISS, session_id="sup-B"),  # round 2 supervisor
    ]

    _run(tmp_path)

    # Round 2 supervisor (call index 4) resumes with the id from round 1 (sup-A).
    assert env.prompt_llm.call_args_list[4].kwargs["session_id"] == "sup-A"


def test_unparseable_verdict_fails_after_repairs(
    env: SimpleNamespace, tmp_path: Path
) -> None:
    """Verdict garbage after 2 repair retries returns 1 with the general label."""
    env.prompt_llm.side_effect = [
        _reviewer(),  # reviewer
        _resp(_GARBAGE),  # supervisor (bad)
        _resp(_GARBAGE),  # repair 1 (bad)
        _resp(_GARBAGE),  # repair 2 (bad)
    ]

    result = _run(tmp_path)

    assert result == 1
    assert env.prompt_llm.call_count == 4  # reviewer + supervisor + 2 repairs
    env.handle_workflow_failure.assert_called_once()
    failure = env.handle_workflow_failure.call_args.args[0]
    assert failure.category == REVIEW_PLAN.failure_labels["general"]


def test_tasks_verdict_without_reviewer_session_fails(
    env: SimpleNamespace, tmp_path: Path
) -> None:
    """A report turn that reports no session id fails instead of resuming blank.

    A provider reports no session id when the turn was not recorded (langchain
    drops an id nothing was stored under). Applying the fix tasks with
    ``session_id=None`` would start a blank reviewer conversation that never saw
    the diff or the report, so the round fails with the general label.
    """
    env.prompt_llm.side_effect = [
        _reviewer(session_id=None),  # reviewer turn was not recorded
        _resp(_TASKS),  # supervisor -> tasks
    ]

    result = _run(tmp_path)

    assert result == 1
    # Only reviewer + supervisor ran: the apply-tasks resume never happened.
    assert env.prompt_llm.call_count == 2
    env.handle_workflow_failure.assert_called_once()
    failure = env.handle_workflow_failure.call_args.args[0]
    assert failure.category == REVIEW_PLAN.failure_labels["general"]


def test_repair_recovers_valid_verdict(env: SimpleNamespace, tmp_path: Path) -> None:
    """A repaired verdict (valid on retry 1) is honored — dismiss succeeds."""
    env.prompt_llm.side_effect = [
        _reviewer(),
        _resp(_GARBAGE),  # supervisor bad
        _resp(_DISMISS),  # repair 1 good
    ]

    result = _run(tmp_path)

    assert result == 0
    env.handle_workflow_failure.assert_not_called()


def test_rounds_cap_exhausted_hands_off(env: SimpleNamespace, tmp_path: Path) -> None:
    """tasks every round hits the cap and hands off (RC=0, escalate + comment).

    The plain rounds cap is no longer a failure: it flushes the last round's log
    to the committed review log, posts a handoff comment, transitions to the
    escalate (plan_review) recovery label, and returns 0 — no failure label.
    """
    per_round = [_reviewer(), _resp(_TASKS), _reviewer(session_id="rev-1")]
    env.prompt_llm.side_effect = per_round * core.REVIEW_MAX_ROUNDS

    result = _run(tmp_path)

    assert result == 0
    env.handle_workflow_failure.assert_not_called()
    _, to_id = _label_transition(env.apply_final_label)
    assert to_id == REVIEW_PLAN.escalate_label_id
    # The last round's log is flushed to the committed review log, scoped.
    env.commit_paths.assert_called()
    env.commit_all_changes.assert_not_called()
    # A handoff comment is posted on the issue.
    env.issue_manager.return_value.add_comment.assert_called_once()
    lines = env.issue_manager.return_value.add_comment.call_args.args[1].splitlines()
    assert lines[0] == "## ❌ Plan Review Handed Off"
    assert "**Category:** Round limit reached" in lines
    assert "**Reason:** 5 rounds without converging" in lines
    assert "**Stage:** Plan Review, round 5" in lines


def test_silent_no_op_is_logged_and_loops(env: SimpleNamespace, tmp_path: Path) -> None:
    """tasks with no change outside the review logs logs a no-op yet keeps looping."""
    env.round_applied.return_value = False
    per_round = [_reviewer(), _resp(_TASKS), _reviewer(session_id="rev-1")]
    env.prompt_llm.side_effect = per_round * core.REVIEW_MAX_ROUNDS

    result = _run(tmp_path)

    assert result == 0  # cap reached -> handoff (RC=0)
    log = (tmp_path / "pr_info" / "plan_review_log_1.md").read_text(encoding="utf-8")
    assert "no-op" in log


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


def test_clean_tree_round_proceeds_normally(
    env: SimpleNamespace, tmp_path: Path
) -> None:
    """A round with no file changes (commit no-ops True) keeps looping to success.

    The push must still happen: it carries the previous round's log, which is
    flushed with ``push=False``.
    """
    env.round_applied.return_value = False
    env.prompt_llm.side_effect = [
        _reviewer(),
        _resp(_TASKS),
        _reviewer(session_id="rev-1"),
        _reviewer(),
        _resp(_DISMISS),
    ]

    result = _run(tmp_path)

    assert result == 0
    env.handle_workflow_failure.assert_not_called()
    env.push_changes.assert_called()


def test_labels_not_touched_when_gating_off(
    env: SimpleNamespace, tmp_path: Path
) -> None:
    """With update_issue_labels False, no real label transition is attempted."""
    env.prompt_llm.side_effect = [_reviewer(), _resp(_DISMISS)]

    result = _run(tmp_path, update_issue_labels=False)

    assert result == 0
    env.apply_final_label.assert_not_called()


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


# --- Step 3: PR-feedback threading (plan lane skips it) ---------------------


def test_plan_lane_skips_pr_feedback(env: SimpleNamespace, tmp_path: Path) -> None:
    """REVIEW_PLAN makes no branch-status call and threads no PR feedback."""
    env.prompt_llm.side_effect = [_reviewer(), _resp(_DISMISS)]

    result = _run(tmp_path)

    assert result == 0
    env.collect_branch_status.assert_not_called()
    # Fresh reviewer prompt carries no PR-feedback note...
    assert "PR review feedback" not in env.prompt_llm.call_args_list[0].args[0]
    # ...and the supervisor got the bare reviewer report.
    assert "## PR review feedback" not in env.prompt_llm.call_args_list[1].args[0]


# --- Step 5: severity floor backstop (plan lane) ---------------------------


def test_low_severity_at_strict_round_downgrades_to_dismiss(
    env: SimpleNamespace, tmp_path: Path
) -> None:
    """At strict_from_round a tasks verdict with only low findings -> dismiss.

    Rounds 1-2 carry a ``high`` finding so they are not downgraded; round 3's
    report is all ``low``, so the backstop rewrites the tasks verdict to dismiss
    and the run converges to the success label (terminal, not a skip).
    """
    env.prompt_llm.side_effect = [
        _reviewer(_REPORT),
        _resp(_TASKS),
        _reviewer(session_id="rev-1"),  # round 1 (high -> stays tasks)
        _reviewer(_REPORT),
        _resp(_TASKS),
        _reviewer(session_id="rev-1"),  # round 2 (high -> stays tasks)
        _reviewer(_REPORT_LOW),
        _resp(_TASKS),  # round 3 (all-low -> downgraded to dismiss)
    ]

    result = _run(tmp_path)

    assert result == 0
    env.handle_workflow_failure.assert_not_called()
    _, to_id = _label_transition(env.apply_final_label)
    assert to_id == REVIEW_PLAN.success_label_id
    # The loop stopped at round 3: no round-3 apply-tasks resume was issued.
    assert env.prompt_llm.call_count == 8


def test_high_severity_at_strict_round_stays_tasks(
    env: SimpleNamespace, tmp_path: Path
) -> None:
    """A high finding at the strict round is not downgraded (loop continues)."""
    per_round = [_reviewer(_REPORT), _resp(_TASKS), _reviewer(session_id="rev-1")]
    env.prompt_llm.side_effect = per_round * core.REVIEW_MAX_ROUNDS

    result = _run(tmp_path)

    assert result == 0  # never downgraded -> hits the cap -> handoff (RC=0)
    env.handle_workflow_failure.assert_not_called()
    _, to_id = _label_transition(env.apply_final_label)
    assert to_id == REVIEW_PLAN.escalate_label_id


def test_unparseable_severity_fails_open_stays_tasks(
    env: SimpleNamespace, tmp_path: Path
) -> None:
    """A report with no severity token is never downgraded (fail open)."""
    per_round = [
        _reviewer(_REPORT_NO_SEVERITY),
        _resp(_TASKS),
        _reviewer(session_id="rev-1"),
    ]
    env.prompt_llm.side_effect = per_round * core.REVIEW_MAX_ROUNDS

    result = _run(tmp_path)

    assert result == 0  # fail open -> stays tasks -> cap -> handoff (RC=0)
    env.handle_workflow_failure.assert_not_called()
    _, to_id = _label_transition(env.apply_final_label)
    assert to_id == REVIEW_PLAN.escalate_label_id


def test_low_severity_below_strict_round_stays_tasks(
    env: SimpleNamespace, tmp_path: Path
) -> None:
    """An all-low report before the strict round is not downgraded early."""
    env.prompt_llm.side_effect = [
        _reviewer(_REPORT_LOW),
        _resp(_TASKS),
        _reviewer(session_id="rev-1"),  # round 1 (below floor)
        _reviewer(_REPORT_LOW),
        _resp(_TASKS),
        _reviewer(session_id="rev-1"),  # round 2 (below floor -> not downgraded)
        _reviewer(_REPORT_LOW),
        _resp(_TASKS),  # round 3 (>= floor -> downgraded to dismiss)
    ]

    result = _run(tmp_path)

    assert result == 0
    # Rounds 1-2 (below strict_from_round=3) each ran a full apply-tasks resume;
    # only round 3 was downgraded. 3 + 3 + 2 = 8 calls proves the loop was not
    # cut short at round 2.
    assert env.prompt_llm.call_count == 8
    _, to_id = _label_transition(env.apply_final_label)
    assert to_id == REVIEW_PLAN.success_label_id
