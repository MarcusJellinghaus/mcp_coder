"""Shared fixtures for implement workflow tests."""

import re
from collections.abc import Iterator
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.workflow_utils.failure_handling import WorkflowFailure
from mcp_coder.workflows.implement.check_loop import CheckOutcome
from mcp_coder.workflows.implement.definition import CATEGORY_DISPLAY

_FIELD_LINE = re.compile(r"\*\*(.+?):\*\* (.*)")


def reported(mock: MagicMock) -> tuple[WorkflowFailure, str]:
    """Return the failure and the comment of the last reported failure.

    The runtime calls ``handle_workflow_failure`` with both positionally.
    """
    return mock.call_args[0][0], mock.call_args[0][1]


def comment_fields(comment: str) -> dict[str, str]:
    """Return the ``**Label:** value`` lines of a failure comment by label."""
    fields: dict[str, str] = {}
    for line in comment.splitlines():
        match = _FIELD_LINE.match(line)
        if match:
            fields[match.group(1)] = match.group(2)
    return fields


def comment_reason(comment: str) -> str:
    """Return the failure reason whose Category the comment shows."""
    display = comment_fields(comment)["Category"]
    return next(r for r, text in CATEGORY_DISPLAY.items() if text == display)


@pytest.fixture
def failure_handler() -> Iterator[MagicMock]:
    """Patch the shared failure handler the runtime reports every failure to."""
    with patch(
        "mcp_coder.workflow_utils.failure_handling.handle_workflow_failure"
    ) as mock:
        yield mock


@pytest.fixture(autouse=True)
def _stub_branch_head() -> Iterator[None]:
    """Keep the shared failure comment builder away from real git."""
    with patch(
        "mcp_coder.workflow_utils.failure_handling._branch_head",
        return_value=("feat", "abc1234"),
    ):
        yield


@pytest.fixture(autouse=True)
def _stub_head_sha() -> Iterator[None]:
    """Keep implement's CI-check HEAD read away from real git."""
    with patch(
        "mcp_coder.workflows.implement.steps.get_latest_commit_sha",
        return_value=None,
    ):
        yield


@pytest.fixture(autouse=True)
def _stub_task_checks(request: pytest.FixtureRequest) -> Iterator[None]:
    """Keep process_single_task away from the real check loop and toolkit.

    A test that needs another result patches the same target itself (the
    innermost patch wins); ``@pytest.mark.real_check_loop`` opts out entirely.
    """
    if request.node.get_closest_marker("real_check_loop"):
        yield
        return
    with patch(
        "mcp_coder.workflows.implement.task_processing.check_and_fix",
        return_value=CheckOutcome("clean"),
    ):
        yield
