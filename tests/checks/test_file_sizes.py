"""Shim-contract tests for mcp_coder.checks.file_sizes.

The module is a thin re-export of mcp_workspace.checks.file_sizes, the module
behind the ``check_file_size`` MCP tool. These tests assert only the shim
contract; upstream behaviour is covered by mcp-workspace's own suite.
"""

import mcp_workspace.checks.file_sizes as upstream

import mcp_coder.checks.file_sizes as shim


def test_shim_reexports_upstream_objects() -> None:
    """Every re-exported name is the upstream object itself."""
    assert set(shim.__all__) == {
        "CheckResult",
        "FileMetrics",
        "check_file_sizes",
        "count_lines",
        "load_allowlist",
        "render_allowlisted",
        "render_output",
    }
    for name in shim.__all__:
        assert getattr(shim, name) is getattr(upstream, name)
