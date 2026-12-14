"""High-level checks behind CLI subcommands, reused by workflows.

Responsibility:
    Checks that answer "is this branch / repo in a good state?": branch
    status, CI policy, file sizes. Backs CLI subcommands and is reused by
    workflows and composed steps.

Not here:
    - composed CI / rebase steps → `workflow_steps`
    - git / GitHub calls → `mcp_workspace_git` / `mcp_workspace_github`
"""

from .branch_status import collect_branch_status

__all__ = ["collect_branch_status"]
