"""OUTPUT lines of the create-plan workflow: step lines, label line, end line."""

from collections.abc import Iterator
from contextlib import ExitStack
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.config.label_config import (
    build_label_lookups,
    get_labels_config_path,
    load_labels_config,
)
from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflows.create_plan import run_create_plan_workflow
from tests.github_factories import make_issue_data
from tests.section_pattern import SECTION_PATTERN

_CORE = "mcp_coder.workflows.create_plan.core"
_STEPS = "mcp_coder.workflows.create_plan.steps"
_DEF = "mcp_coder.workflows.create_plan.definition"
_SHARED = "mcp_coder.workflow_steps.commit"
_RT = "mcp_coder.workflow_utils.runtime"
_PROMPTS_MODULE = "mcp_coder.workflows.create_plan.prompts"
_LT = "mcp_coder.workflow_utils.label_transitions"
_GUARD = "mcp_coder.workflow_utils.failure_handling"

_ISSUE = 123
_TITLE = "Test Issue"
_START = 1000.0
_END = 1065.0


def _output_lines(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.levelno == OUTPUT]


def _llm_response(n: int) -> dict[str, str]:
    return {"text": f"Response {n}", "session_id": "test-session-123"}


@pytest.fixture
def issue_manager() -> MagicMock:
    """IssueManager instance used by the real ``apply_final_label``."""
    manager = MagicMock()
    manager.transition_issue_label.return_value = True
    return manager


@pytest.fixture
def run_env(tmp_path: Path, issue_manager: MagicMock) -> Iterator[None]:
    """Patch the externals and the clock of a create-plan run.

    The run starts at ``_START`` and the runtime reads ``_END`` when it logs
    the end line. ``run_planning_prompts`` and ``apply_final_label`` run for
    real, so their step and label lines are part of the captured run.
    """
    (tmp_path / ".git").mkdir()
    issue_data = make_issue_data(number=_ISSUE, title=_TITLE, body="Body")
    patches: dict[str, Any] = {
        f"{_STEPS}.is_working_directory_clean": True,
        f"{_STEPS}.check_prerequisites": (True, issue_data),
        f"{_STEPS}.manage_branch": "123-test-issue",
        f"{_SHARED}.check_formatter_config": None,
        f"{_STEPS}.check_pr_info_not_exists": True,
        f"{_STEPS}.create_pr_info_structure": True,
        f"{_PROMPTS_MODULE}.get_prompt": "Test prompt",
        f"{_PROMPTS_MODULE}.store_session": "/fake/path.json",
        f"{_STEPS}.validate_output_files": True,
        f"{_STEPS}.format_best_effort": None,
        f"{_STEPS}.commit_all_changes": {"success": True, "commit_hash": "abc123"},
        f"{_STEPS}.git_push": {"success": True},
        f"{_DEF}.get_repo_flag": False,
        f"{_LT}.IssueManager": issue_manager,
        f"{_GUARD}.handle_workflow_failure": None,
    }
    with ExitStack() as stack:
        for target, value in patches.items():
            stack.enter_context(patch(target, return_value=value))
        stack.enter_context(
            patch(
                f"{_PROMPTS_MODULE}.prompt_llm",
                side_effect=[_llm_response(n) for n in (1, 2, 3)],
            )
        )
        stack.enter_context(patch(f"{_LT}.FINAL_LABEL_RETRY_DELAY_SECONDS", 0))
        stack.enter_context(patch(f"{_CORE}.time")).time.return_value = _START
        stack.enter_context(patch(f"{_RT}.time")).time.return_value = _END
        yield


@pytest.mark.usefixtures("run_env")
def test_create_plan_output_line_set(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """A successful run logs exactly the step lines, the label line, the end line."""
    caplog.set_level(OUTPUT)

    rc = run_create_plan_workflow(_ISSUE, tmp_path, "claude", update_issue_labels=True)

    assert rc == 0
    names = build_label_lookups(load_labels_config(get_labels_config_path()))[
        "id_to_name"
    ]
    steps = [
        "Plan creation step 1/7: Validating prerequisites...",
        "Plan creation step 2/7: Managing branch...",
        "Plan creation step 3/7: Setting up pr_info/ directory structure...",
        f"Plan creation step 4/7: Running initial analysis for issue #{_ISSUE}"
        f" '{_TITLE}'...",
        "Plan creation step 5/7: Running simplification review...",
        "Plan creation step 6/7: Generating implementation plan...",
        "Plan creation step 7/7: Validating output files...",
    ]
    lines = _output_lines(caplog)
    assert lines == [
        *steps,
        f"Successfully updated issue #{_ISSUE} label: {names['planning']}"
        f" → {names['plan_review']}",
        "Create plan workflow completed successfully in 1m 5s!",
    ]
    assert [line for line in lines if SECTION_PATTERN.search(line)] == steps


@pytest.mark.usefixtures("run_env")
def test_create_plan_label_failure_has_no_end_line(
    tmp_path: Path,
    issue_manager: MagicMock,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A failed final label update → exit 1 and no end line."""
    issue_manager.transition_issue_label.return_value = False
    caplog.set_level(OUTPUT)

    rc = run_create_plan_workflow(_ISSUE, tmp_path, "claude", update_issue_labels=True)

    assert rc == 1
    lines = _output_lines(caplog)
    assert lines[-1] == "Plan creation step 7/7: Validating output files..."
    assert not any("completed successfully" in line for line in lines)
