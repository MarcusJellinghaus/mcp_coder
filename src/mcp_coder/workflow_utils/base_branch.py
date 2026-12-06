"""Base branch origin check.

Base branch detection lives upstream (``mcp_workspace.github_operations``,
re-exported by ``mcp_coder.mcp_workspace_github``); this module only checks
that a base branch exists on origin.
"""

from pathlib import Path

from mcp_coder.mcp_workspace_git import probe_origin_branch


def check_base_branch_on_origin(project_dir: Path, base_branch: str) -> str | None:
    """Check that the base branch exists on origin.

    Asks origin directly (``probe_origin_branch``), so it works in a fresh
    clone that lacks ``origin/<base_branch>``.

    Args:
        project_dir: Path to git repository
        base_branch: Base branch name to look up

    Returns:
        None if the branch exists on origin, else an error message.
    """
    probe = probe_origin_branch(project_dir, base_branch)
    if probe["exists"] is True:
        return None
    detail = (probe["stderr"] or probe["error"] or "").strip()
    message = (
        f"Base branch '{base_branch}' not found on origin; create and push it first"
    )
    return f"{message} ({detail})" if detail else message
