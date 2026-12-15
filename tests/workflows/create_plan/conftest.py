"""Shared fixtures for the create_plan workflow tests."""

from collections.abc import Iterator
from unittest.mock import patch

import pytest

_FH = "mcp_coder.workflow_utils.failure_handling"
_DEF = "mcp_coder.workflows.create_plan.definition"


@pytest.fixture(autouse=True)
def _no_git_in_failure_comments() -> Iterator[None]:
    """Keep failure comments away from real git.

    Tests that patch ``_branch_head`` or ``get_diff_stat`` themselves still
    win: their patch is applied inside this one.
    """
    with (
        patch(f"{_FH}._branch_head", return_value=("feature-branch", "abc1234")),
        patch(f"{_DEF}.get_diff_stat", return_value=""),
    ):
        yield
