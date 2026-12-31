"""Tests for the create_plan step wrappers: results and aborts per failure."""

import logging
from collections.abc import Callable
from contextlib import ExitStack
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.mcp_workspace_github import create_empty_issue_data
from mcp_coder.workflow_steps.constants import WORKFLOW_PUSH_ATTEMPTS
from mcp_coder.workflow_utils.failure_handling import WorkflowAbort
from mcp_coder.workflow_utils.runtime import RunContext
from mcp_coder.workflows.create_plan import steps
from mcp_coder.workflows.create_plan.definition import CREATE_PLAN
from mcp_coder.workflows.create_plan.prerequisites import (
    BaseBranchMissingError,
    IssueReadError,
)
from tests.github_factories import make_issue_data

_STEPS = "mcp_coder.workflows.create_plan.steps"
_SHARED = "mcp_coder.workflow_steps.commit"

_ISSUE = make_issue_data(number=123, title="Test Issue", body="Body")

PhaseLines = Callable[[], list[dict[str, str]]]
StepCall = Callable[[RunContext], object]


def _run(tmp_path: Path, issue_number: int | None = 123) -> RunContext:
    return RunContext(
        project_dir=tmp_path,
        issue_number=issue_number,
        provider="claude",
        mcp_config="mcp.json",
        settings_file="settings.json",
        update_issue_labels=False,
        post_issue_comments=False,
        start_time=0.0,
        definition=CREATE_PLAN,
    )


# Helper -> kwargs for ``patch``; every helper a step calls succeeds.
_SUCCESS: dict[str, dict[str, Any]] = {
    f"{_STEPS}.is_working_directory_clean": {"return_value": True},
    f"{_STEPS}.check_prerequisites": {"return_value": (True, _ISSUE)},
    f"{_STEPS}.manage_branch": {"return_value": "123-test-issue"},
    f"{_SHARED}.check_formatter_config": {"return_value": None},
    f"{_STEPS}.check_pr_info_not_exists": {"return_value": True},
    f"{_STEPS}.create_pr_info_structure": {"return_value": True},
    f"{_STEPS}.run_planning_prompts": {"return_value": None},
    f"{_STEPS}.validate_output_files": {"return_value": True},
    f"{_STEPS}.commit_all_changes": {
        "return_value": {"success": True, "commit_hash": "abc123"}
    },
    f"{_STEPS}.git_push": {"return_value": {"success": True}},
}


def _patch_helpers(
    stack: ExitStack, overrides: dict[str, dict[str, Any]] | None = None
) -> dict[str, MagicMock]:
    """Patch every helper with its success value, then apply ``overrides``.

    Returns:
        The mocks, keyed by the helper's attribute name.
    """
    targets = {**_SUCCESS, **(overrides or {})}
    return {
        target.rsplit(".", 1)[1]: stack.enter_context(patch(target, **kwargs))
        for target, kwargs in targets.items()
    }


_CLEAN_STAGE = "Prerequisites (git working directory not clean)"
_BASE_MISSING = "Base branch 'epic/x' not found on origin."
_READ_FAILED = "Could not read issue #123 from GitHub: 502 Bad Gateway"
_PROMPT_ABORT = WorkflowAbort(
    "timeout", "Prompt 2 (timeout)", "LLM request timed out after 600s"
)


def _checkout(run: RunContext) -> None:
    steps.checkout_issue_branch(run, _ISSUE)


def _plan(run: RunContext) -> None:
    steps.plan_with_llm(run, _ISSUE)


def _commit(run: RunContext) -> None:
    steps.commit_and_push(run, "add plan for issue #123")


@pytest.mark.parametrize(
    ("step", "overrides", "expected", "error_log"),
    [
        pytest.param(
            steps.require_clean_tree,
            {
                f"{_STEPS}.is_working_directory_clean": {
                    "side_effect": ValueError("not a git repository")
                }
            },
            ("prereq", _CLEAN_STAGE, "not a git repository"),
            None,
            id="clean_tree_value_error",
        ),
        pytest.param(
            steps.require_clean_tree,
            {f"{_STEPS}.is_working_directory_clean": {"return_value": False}},
            ("prereq", _CLEAN_STAGE, "Git working directory is not clean"),
            None,
            id="clean_tree_dirty",
        ),
        pytest.param(
            steps.require_issue,
            {
                f"{_STEPS}.check_prerequisites": {
                    "return_value": (False, create_empty_issue_data())
                }
            },
            (
                "prereq",
                "Prerequisites (issue not found)",
                "Issue #123 not found or prerequisites failed",
            ),
            "Prerequisites validation failed",
            id="issue_not_found",
        ),
        pytest.param(
            steps.require_issue,
            {
                f"{_STEPS}.check_prerequisites": {
                    "side_effect": IssueReadError(_READ_FAILED)
                }
            },
            ("prereq", "Prerequisites (GitHub read failed)", _READ_FAILED),
            _READ_FAILED,
            id="issue_read_failed",
        ),
        pytest.param(
            _checkout,
            {
                f"{_STEPS}.manage_branch": {
                    "side_effect": BaseBranchMissingError(_BASE_MISSING)
                }
            },
            ("prereq", "Branch management (base branch missing)", _BASE_MISSING),
            _BASE_MISSING,
            id="base_branch_missing",
        ),
        pytest.param(
            _checkout,
            {f"{_STEPS}.manage_branch": {"return_value": None}},
            (
                "prereq",
                "Branch management (branch creation failed)",
                "Failed to create or checkout branch",
            ),
            "Branch management failed",
            id="branch_creation_failed",
        ),
        pytest.param(
            steps.require_formatter_config,
            {
                f"{_SHARED}.check_formatter_config": {
                    "return_value": "No formatter declared"
                }
            },
            ("prereq", "Prerequisites (formatter config)", "No formatter declared"),
            None,
            id="formatter_config",
        ),
        pytest.param(
            steps.create_pr_info,
            {f"{_STEPS}.check_pr_info_not_exists": {"return_value": False}},
            (
                "prereq",
                "Workspace setup (pr_info/ already exists)",
                "pr_info/ directory already exists",
            ),
            "pr_info/ directory already exists. "
            "Please clean up before creating a new plan.",
            id="pr_info_exists",
        ),
        pytest.param(
            steps.create_pr_info,
            {f"{_STEPS}.create_pr_info_structure": {"return_value": False}},
            (
                "prereq",
                "Workspace setup (directory creation failed)",
                "Failed to create pr_info/ directory structure",
            ),
            "Failed to create pr_info/ directory structure",
            id="pr_info_create_failed",
        ),
        pytest.param(
            _plan,
            {f"{_STEPS}.run_planning_prompts": {"side_effect": _PROMPT_ABORT}},
            ("timeout", "Prompt 2 (timeout)", "LLM request timed out after 600s"),
            None,
            id="prompt_chain",
        ),
        pytest.param(
            steps.require_plan_files,
            {f"{_STEPS}.validate_output_files": {"return_value": False}},
            ("general", "Output validation", "Required output files not found"),
            "Output files validation failed",
            id="output_validation",
        ),
        pytest.param(
            _commit,
            {
                f"{_STEPS}.commit_all_changes": {
                    "return_value": {"success": False, "error": "boom"}
                }
            },
            ("general", "Commit & push", "Commit failed: boom"),
            "Commit failed: boom",
            id="commit_failed",
        ),
        pytest.param(
            _commit,
            {
                f"{_STEPS}.commit_all_changes": {
                    "return_value": {"success": False, "error": None}
                }
            },
            ("general", "Commit & push", "Commit failed: unknown error"),
            "Commit failed: unknown error",
            id="commit_failed_no_error",
        ),
        pytest.param(
            _commit,
            {
                f"{_STEPS}.git_push": {
                    "return_value": {"success": False, "error": "rejected"}
                }
            },
            ("general", "Commit & push", "Push failed: rejected"),
            "Push failed: rejected",
            id="push_failed",
        ),
    ],
)
def test_step_failure_raises_abort(  # noqa: PLR0913
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    step: StepCall,
    overrides: dict[str, dict[str, Any]],
    expected: tuple[str, str, str],
    error_log: str | None,
) -> None:
    """Each failure of a step raises WorkflowAbort with its reason, stage, message."""
    with ExitStack() as stack, caplog.at_level(logging.ERROR, logger=_STEPS):
        _patch_helpers(stack, overrides)
        with pytest.raises(WorkflowAbort) as exc:
            step(_run(tmp_path))

    assert (exc.value.reason, exc.value.stage, exc.value.message) == expected
    errors = [
        r.getMessage()
        for r in caplog.records
        if r.name == _STEPS and r.levelno == logging.ERROR
    ]
    assert errors == ([error_log] if error_log else [])


@pytest.mark.parametrize(
    "step",
    [
        pytest.param(steps.require_clean_tree, id="require_clean_tree"),
        pytest.param(steps.checkout_issue_branch, id="checkout_issue_branch"),
        pytest.param(steps.require_formatter_config, id="require_formatter_config"),
        pytest.param(steps.create_pr_info, id="create_pr_info"),
        pytest.param(steps.plan_with_llm, id="plan_with_llm"),
        pytest.param(steps.require_plan_files, id="require_plan_files"),
        pytest.param(steps.commit_and_push, id="commit_and_push"),
    ],
)
def test_step_success_returns_none(tmp_path: Path, step: Callable[..., object]) -> None:
    """A step whose helpers succeed returns None."""
    args = {
        steps.checkout_issue_branch: (_ISSUE,),
        steps.plan_with_llm: (_ISSUE,),
        steps.commit_and_push: ("add plan for issue #123",),
    }.get(step, ())
    with ExitStack() as stack:
        _patch_helpers(stack)
        assert step(_run(tmp_path), *args) is None


def test_require_issue_returns_the_issue(tmp_path: Path) -> None:
    """require_issue returns the IssueData check_prerequisites fetched."""
    with ExitStack() as stack:
        mocks = _patch_helpers(stack)
        assert steps.require_issue(_run(tmp_path)) is _ISSUE
    mocks["check_prerequisites"].assert_called_once_with(tmp_path, 123)


def test_require_issue_without_number_aborts_without_lookup(tmp_path: Path) -> None:
    """A run without an issue number aborts and never fetches an issue."""
    with ExitStack() as stack:
        mocks = _patch_helpers(stack)
        with pytest.raises(WorkflowAbort) as exc:
            steps.require_issue(_run(tmp_path, issue_number=None))

    assert exc.value.reason == "prereq"
    assert exc.value.stage == "Prerequisites (issue not found)"
    assert exc.value.message == "Issue #None not found or prerequisites failed"
    mocks["check_prerequisites"].assert_not_called()


@pytest.mark.parametrize("base_branch", [None, "epic/x"])
def test_checkout_issue_branch_passes_base_branch(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, base_branch: str | None
) -> None:
    """manage_branch gets the issue's base branch, which is logged when set."""
    issue = make_issue_data(number=123, title="Test Issue", base_branch=base_branch)
    with ExitStack() as stack, caplog.at_level(logging.INFO, logger=_STEPS):
        mocks = _patch_helpers(stack)
        steps.checkout_issue_branch(_run(tmp_path), issue)

    mocks["manage_branch"].assert_called_once_with(
        tmp_path, 123, "Test Issue", base_branch=base_branch
    )
    logged = any(
        "Using base branch from issue" in r.getMessage() for r in caplog.records
    )
    assert logged is (base_branch is not None)


def test_plan_with_llm_passes_the_run_settings(tmp_path: Path) -> None:
    """The prompt chain gets the issue, provider, MCP config and settings file."""
    with ExitStack() as stack:
        mocks = _patch_helpers(stack)
        steps.plan_with_llm(_run(tmp_path), _ISSUE)

    mocks["run_planning_prompts"].assert_called_once_with(
        tmp_path, _ISSUE, "claude", "mcp.json", "settings.json"
    )


def test_require_formatter_config_calls_shared_step(tmp_path: Path) -> None:
    """The shared step runs with the create_plan reason and stage."""
    run = _run(tmp_path)
    with patch(f"{_STEPS}.commit.require_formatter_config") as mock_shared:
        steps.require_formatter_config(run)

    mock_shared.assert_called_once_with(
        run, reason="prereq", stage="Prerequisites (formatter config)"
    )


def test_commit_and_push_prefixes_the_message(tmp_path: Path) -> None:
    """The commit message carries the plan creation label."""
    with ExitStack() as stack:
        mocks = _patch_helpers(stack)
        steps.commit_and_push(_run(tmp_path), "add plan for issue #123")

    mocks["commit_all_changes"].assert_called_once_with(
        "Plan creation: add plan for issue #123", tmp_path
    )
    mocks["git_push"].assert_called_once_with(tmp_path, attempts=WORKFLOW_PUSH_ATTEMPTS)


def test_failed_commit_ends_phase_before_abort_and_skips_push(
    tmp_path: Path, phase_lines: PhaseLines
) -> None:
    """A failed commit ends plan_commit with error, raises, and never pushes."""
    overrides: dict[str, dict[str, Any]] = {
        f"{_STEPS}.commit_all_changes": {
            "return_value": {"success": False, "error": "boom"}
        }
    }
    with ExitStack() as stack:
        mocks = _patch_helpers(stack, overrides)
        with pytest.raises(WorkflowAbort):
            steps.commit_and_push(_run(tmp_path), "add plan for issue #123")
        commit_lines = [
            line for line in phase_lines() if line["phase"] == "plan_commit"
        ]

    assert [line["event"] for line in commit_lines] == ["start", "end"]
    assert commit_lines[1]["status"] == "error"
    assert not [line for line in phase_lines() if line["phase"] == "plan_push"]
    mocks["git_push"].assert_not_called()
