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
from unittest.mock import MagicMock

import pytest

from mcp_coder.workflows.review import core
from mcp_coder.workflows.review.config import REVIEW_PLAN
from tests.workflows.review.plan_lane_helpers import (
    _DISMISS,
    _ESCALATE,
    _GARBAGE,
    _TASKS,
    _label_transition,
    _resp,
    _reviewer,
    _run,
)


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
