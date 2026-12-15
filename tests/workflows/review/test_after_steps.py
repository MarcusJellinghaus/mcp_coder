"""Rebase- and CI-gate tests for :func:`after_steps._after_steps`, called directly.

The shared ``env`` fixture in ``conftest`` mocks the rebase and CI steps.
"""

import inspect
import logging
from pathlib import Path
from types import SimpleNamespace

import pytest

from mcp_coder.llm.interface import LLMAuthError
from mcp_coder.workflow_steps.rebase import RebaseOutcome, RebaseReason
from mcp_coder.workflows.review import after_steps
from mcp_coder.workflows.review.config import REVIEW_IMPLEMENTATION
from mcp_coder.workflows.review.handoff import _REBASE_HANDOFF
from tests.logged_out_capture import AUTH_HINT, AUTH_MESSAGE


@pytest.mark.parametrize("reason", sorted(_REBASE_HANDOFF))
def test_failed_rebase_gate_returns_outcome_and_warns(
    env: SimpleNamespace,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    reason: RebaseReason,
) -> None:
    """A non-ok outcome returns ``("rebase", outcome, None)`` and warns in plain words.

    The WARNING carries the hand-off comment's Reason text, so one review run
    shows one wording; the raw reason value never appears.
    """
    outcome = RebaseOutcome(reason, files=("a.py",))
    env.attempt_rebase_and_push.return_value = outcome

    with caplog.at_level(logging.WARNING, logger=after_steps.__name__):
        result = after_steps._after_steps(
            REVIEW_IMPLEMENTATION,
            tmp_path,
            "claude",
            None,
            None,
            is_dismiss=True,
            round_label="Code review round 1",
        )

    assert result == ("rebase", outcome, None)
    env.check_and_fix_ci.assert_not_called()
    warnings = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    expected = (
        f"Rebase gate did not pass ({_REBASE_HANDOFF[reason][1]}); "
        "routing to needs-human"
    )
    assert expected in warnings
    assert not any(f"({reason})" in message for message in warnings)


def test_ci_gate_auth_error_returns_auth_reason(
    env: SimpleNamespace, tmp_path: Path
) -> None:
    """An auth failure in the CI step is terminal ``"auth"``, not a CI finding."""
    env.check_and_fix_ci.side_effect = LLMAuthError(AUTH_MESSAGE)

    reason, _outcome, detail = after_steps._after_steps(
        REVIEW_IMPLEMENTATION,
        tmp_path,
        "claude",
        None,
        None,
        is_dismiss=False,
        round_label="Code review round 1",
    )

    assert reason == "auth"
    assert detail is not None
    assert detail.startswith(f"LLMAuthError: {AUTH_HINT}")


def test_rebase_slot_has_no_stale_follow_up_markers() -> None:
    """The rebase gate carries no #1066 / #1266 follow-up placeholders."""
    source = inspect.getsource(after_steps._after_steps)
    assert "#1266" not in source
    assert "#1066" not in source
    assert "NotYetImplemented" not in source
