"""Thin shim re-exporting the work-order ranking from mcp_workspace."""

from mcp_workspace.workflows.work_order import rank_work, unit_weight

__all__ = ["rank_work", "unit_weight"]
