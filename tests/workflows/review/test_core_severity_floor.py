"""Plan-lane severity-floor backstop of :func:`run_review_workflow` (mocked LLM).

From the strict round on, a ``tasks`` verdict over a report with only low
findings is downgraded to ``dismiss``; high or unparseable severity is not.
"""

from pathlib import Path
from types import SimpleNamespace

from mcp_coder.workflows.review import steps
from mcp_coder.workflows.review.config import REVIEW_PLAN
from tests.workflows.review.plan_lane_helpers import (
    _REPORT,
    _REPORT_LOW,
    _REPORT_NO_SEVERITY,
    _TASKS,
    _label_transition,
    _resp,
    _reviewer,
    _run,
)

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
    env.prompt_llm.side_effect = per_round * steps.REVIEW_MAX_ROUNDS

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
    env.prompt_llm.side_effect = per_round * steps.REVIEW_MAX_ROUNDS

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
