"""Shim-contract tests for mcp_coder.workflow_utils.work_order.

The module re-exports mcp_workspace.workflows.work_order. These tests assert
only the shim contract; ranking behaviour is covered by mcp-workspace's own
suite.
"""

import mcp_workspace.workflows.work_order as upstream

import mcp_coder.workflow_utils.work_order as shim

EXPECTED_NAMES = ["rank_work", "unit_weight"]


def test_all_is_pinned() -> None:
    """__all__ lists exactly the names mcp-coder uses."""
    assert shim.__all__ == EXPECTED_NAMES


def test_reexports_upstream_objects() -> None:
    """Every re-exported name is upstream's object."""
    for name in EXPECTED_NAMES:
        assert getattr(shim, name) is getattr(upstream, name), name
