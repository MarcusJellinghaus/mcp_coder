"""Tests for the process-wide workflow context variable."""

from mcp_coder.llm.run_context import get_workflow, set_workflow


def test_get_workflow_unset_is_none() -> None:
    """Without a set_workflow call the workflow is None."""
    assert get_workflow() is None


def test_set_workflow_roundtrip() -> None:
    """set_workflow stores the name; None clears it."""
    set_workflow("implement")
    assert get_workflow() == "implement"

    set_workflow(None)
    assert get_workflow() is None
