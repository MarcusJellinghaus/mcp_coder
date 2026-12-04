"""Thin shim re-exporting the file-size check from mcp_workspace.

The CLI and the ``check_file_size`` MCP tool share this implementation, so the
same allowlist gives the same result. Only names mcp-coder uses are re-exported.
"""

from mcp_workspace.checks.file_sizes import (
    CheckResult,
    FileMetrics,
    check_file_sizes,
    count_lines,
    load_allowlist,
    render_allowlisted,
    render_output,
)

__all__: list[str] = [
    "CheckResult",
    "FileMetrics",
    "check_file_sizes",
    "count_lines",
    "load_allowlist",
    "render_allowlisted",
    "render_output",
]
