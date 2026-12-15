"""Stage labels on the review loop's commits (implementation lane).

The fix commit carries ``config.round_label(run, round)``; every round-log
commit carries ``"<round label>: add review log"`` of the round that wrote the
log, also when that log lands at the top of the next round.

The ``env`` fixture and ``_run`` come from ``conftest.py``.
"""

from pathlib import Path
from types import SimpleNamespace

from mcp_coder.workflows.review import steps
from tests.workflows.review.conftest import _DISMISS, _TASKS, _resp, _reviewer, _run

_ESCALATE = '```json\n{"decision": "escalate", "escalate_reason": "needs a human"}\n```'


def test_fix_commit_carries_the_round_label(
    env: SimpleNamespace, tmp_path: Path
) -> None:
    """Round 1's fix commit is labelled ``Code review round 1``."""
    env.prompt_llm.side_effect = [
        _reviewer(),
        _resp(_TASKS),
        _reviewer(session_id="rev-1"),
        _reviewer(),
        _resp(_DISMISS),
    ]

    assert _run(tmp_path) == 0

    env.commit_changes.assert_called_once()
    assert env.commit_changes.call_args.kwargs["label"] == "Code review round 1"


def test_round_log_keeps_the_label_of_the_round_that_wrote_it(
    env: SimpleNamespace, tmp_path: Path
) -> None:
    """Round 1's log lands at round 2's entry under round 1's label."""
    env.prompt_llm.side_effect = [
        _reviewer(),
        _resp(_TASKS),
        _reviewer(session_id="rev-1"),
        _reviewer(),
        _resp(_DISMISS),
    ]

    assert _run(tmp_path) == 0

    env.commit_paths.assert_called_once()
    assert env.commit_paths.call_args.args[0] == "Code review round 1: add review log"
    # The dismiss round's terminal whole-tree flush is the last whole-tree
    # commit; FORMAT_BEFORE_GATE_MESSAGE goes through the same mock before it.
    assert (
        env.commit_all_changes.call_args_list[-1].args[0]
        == "Code review round 2: add review log"
    )


def test_later_run_carries_the_run_number(env: SimpleNamespace, tmp_path: Path) -> None:
    """With run 1's log already present, the fix label names run 2."""
    pr_info = tmp_path / "pr_info"
    pr_info.mkdir()
    (pr_info / "implementation_review_log_1.md").write_text("old", encoding="utf-8")
    env.prompt_llm.side_effect = [
        _reviewer(),
        _resp(_TASKS),
        _reviewer(session_id="rev-1"),
        _reviewer(),
        _resp(_DISMISS),
    ]

    assert _run(tmp_path) == 0

    assert env.commit_changes.call_args.kwargs["label"] == "Code review 2 round 1"
    assert env.commit_paths.call_args.args[0] == "Code review 2 round 1: add review log"


def test_escalate_flushes_under_the_round_label(
    env: SimpleNamespace, tmp_path: Path
) -> None:
    """An escalate in round 1 hands off with round 1's log message."""
    env.prompt_llm.side_effect = [_reviewer(), _resp(_ESCALATE)]

    assert _run(tmp_path) == 0

    env.commit_paths.assert_called_once()
    assert env.commit_paths.call_args.args[0] == "Code review round 1: add review log"


def test_rounds_cap_flushes_the_last_round_label(
    env: SimpleNamespace, tmp_path: Path
) -> None:
    """At the rounds cap the last log lands under the last round's label."""
    per_round = [_reviewer(), _resp(_TASKS), _reviewer(session_id="rev-1")]
    env.prompt_llm.side_effect = per_round * steps.REVIEW_MAX_ROUNDS

    assert _run(tmp_path) == 0

    messages = [c.args[0] for c in env.commit_paths.call_args_list]
    assert messages == [
        f"Code review round {r}: add review log"
        for r in range(1, steps.REVIEW_MAX_ROUNDS + 1)
    ]
    assert messages[-1] == "Code review round 5: add review log"
