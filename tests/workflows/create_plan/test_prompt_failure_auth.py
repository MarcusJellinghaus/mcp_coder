"""create-plan classifies an auth failure under the general label (#33)."""

from pathlib import Path
from unittest.mock import patch

import pytest

from mcp_coder.llm.interface import LLMAuthError
from mcp_coder.workflow_utils.failure_handling import WorkflowAbort
from mcp_coder.workflows.create_plan.definition import CREATE_PLAN
from mcp_coder.workflows.create_plan.prompts import run_planning_prompts
from tests.github_factories import make_issue_data
from tests.logged_out_capture import AUTH_HINT, AUTH_MESSAGE

_PROMPTS_MODULE = "mcp_coder.workflows.create_plan.prompts"


def test_auth_failure_aborts_with_auth_reason(tmp_path: Path) -> None:
    """A logged-out prompt 1 aborts with reason ``auth`` and the login hint."""
    issue = make_issue_data(number=123, title="Test Issue", body="Body")
    with (
        patch(f"{_PROMPTS_MODULE}.get_prompt", return_value="Test prompt"),
        patch(f"{_PROMPTS_MODULE}.prompt_llm", side_effect=LLMAuthError(AUTH_MESSAGE)),
        pytest.raises(WorkflowAbort) as exc,
    ):
        run_planning_prompts(tmp_path, issue, "claude")

    assert exc.value.reason == "auth"
    assert exc.value.stage == "Prompt 1 (auth)"
    assert AUTH_HINT in exc.value.message


def test_auth_has_no_own_label() -> None:
    """``auth`` has no own label: the runtime maps it to ``planning_failed``."""
    assert "auth" not in CREATE_PLAN.failure_labels
    assert CREATE_PLAN.failure_labels["general"] == "planning_failed"
