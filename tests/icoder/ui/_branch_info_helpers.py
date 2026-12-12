"""Shared helpers for the ICoderApp BranchInfoBar test modules."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from textual.widgets import Static

from mcp_coder.icoder.env_setup import RuntimeInfo
from mcp_coder.icoder.ui.app import ICoderApp
from mcp_coder.icoder.ui.widgets.branch_info_bar import BranchInfoBar
from mcp_coder.services.branch_info import BranchInfo


def _make_branch_info(
    *,
    branch: str | None = "main",
    is_dirty: bool = False,
    issue_number: int | None = None,
    issue_title: str | None = None,
    status_label: str | None = None,
) -> BranchInfo:
    return BranchInfo(
        is_git_repo=True,
        branch_name=branch,
        is_dirty=is_dirty,
        issue_number=issue_number,
        issue_title=issue_title,
        issue_status_label=status_label,
        cache_last_checked=datetime.now(tz=UTC),
    )


def _branch_zone(app: ICoderApp, zone: str) -> str:
    bar = app.query_one(BranchInfoBar)
    widget = bar.query_one(f"#branch-info-{zone}", Static)
    return str(widget.render())


def _make_runtime_info(project_dir: Path) -> RuntimeInfo:
    return RuntimeInfo(
        mcp_coder_version="9.9.9",
        mcp_coder_utils_version="1.2.3",
        python_version="3.12.0",
        claude_code_version="unknown",
        tool_env_path="/tmp/tool-env",
        project_venv_path="/tmp/proj-venv",
        project_dir=str(project_dir),
        env_vars={},
        mcp_servers=[],
    )
