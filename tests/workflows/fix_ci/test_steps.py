"""Tests for the fix_ci steps."""

from pathlib import Path
from unittest.mock import patch

import pytest

from mcp_coder.llm.interface import LLMAuthError, LLMTimeoutError
from mcp_coder.llm.providers.claude.claude_code_cli import McpServersUnavailableError
from mcp_coder.workflow_steps.commit import BRANCH_MOVED_NEXT_STEP, PushRejectedError
from mcp_coder.workflow_utils.failure_handling import WorkflowAbort
from mcp_coder.workflow_utils.runtime import RunContext
from mcp_coder.workflows.fix_ci.definition import FIX_CI
from mcp_coder.workflows.fix_ci.steps import fix_ci_until_green
from tests.logged_out_capture import AUTH_MESSAGE

_CHECK = "mcp_coder.workflows.fix_ci.steps.check_and_fix_ci"
_BRANCH = "123-fix"


def _run(tmp_path: Path) -> RunContext:
    return RunContext(
        project_dir=tmp_path,
        issue_number=None,
        provider="claude",
        mcp_config="mcp.json",
        settings_file="settings.json",
        update_issue_labels=False,
        post_issue_comments=False,
        start_time=0.0,
        definition=FIX_CI,
    )


@pytest.mark.parametrize("ok", [True, False])
def test_returns_ci_result_without_abort(tmp_path: Path, ok: bool) -> None:
    with patch(_CHECK, return_value=ok) as check:
        assert fix_ci_until_green(_run(tmp_path), _BRANCH) == (ok, None)

    check.assert_called_once_with(
        tmp_path, _BRANCH, "claude", "mcp.json", "settings.json"
    )


@pytest.mark.parametrize(
    ("exc", "reason", "message"),
    [
        (LLMTimeoutError("timed out"), "timeout", "timed out"),
        (McpServersUnavailableError("unavailable"), "mcp_unavailable", "unavailable"),
        (LLMAuthError(AUTH_MESSAGE), "auth", f"LLMAuthError: {AUTH_MESSAGE}"),
    ],
)
def test_llm_error_returns_abort(
    tmp_path: Path, exc: Exception, reason: str, message: str
) -> None:
    with patch(_CHECK, side_effect=exc):
        green, abort = fix_ci_until_green(_run(tmp_path), _BRANCH)

    assert green is False
    assert isinstance(abort, WorkflowAbort)
    assert abort.reason == reason
    assert abort.stage == "CI pipeline analysis"
    assert abort.message.startswith(message)
    assert abort.next_step is None


def test_push_rejected_raises_branch_moved(tmp_path: Path) -> None:
    with (
        patch(_CHECK, side_effect=PushRejectedError("Push rejected")),
        pytest.raises(WorkflowAbort) as excinfo,
    ):
        fix_ci_until_green(_run(tmp_path), _BRANCH)

    abort = excinfo.value
    assert abort.reason == "branch_moved"
    assert abort.stage == "CI pipeline fix"
    assert abort.message == "Push rejected"
    assert abort.next_step is None
    assert abort.fields == (
        (
            "Next step",
            f"{BRANCH_MOVED_NEXT_STEP} "
            "Then set `status-10:pr-created` so CI is re-detected.",
        ),
    )


def test_other_exception_propagates(tmp_path: Path) -> None:
    with (
        patch(_CHECK, side_effect=RuntimeError("boom")),
        pytest.raises(RuntimeError, match="boom"),
    ):
        fix_ci_until_green(_run(tmp_path), _BRANCH)
