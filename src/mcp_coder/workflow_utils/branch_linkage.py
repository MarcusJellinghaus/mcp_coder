"""Branch-to-issue linkage check.

Decides whether a branch belongs to an issue, using GitHub's linked branches
and, once a PR exists, the head refs of open PRs that close the issue.
"""

import logging

from mcp_coder.mcp_workspace_github import (
    IssueBranchManager,
    LinkedBranchStatus,
    check_linked_branch,
)

logger = logging.getLogger(__name__)

__all__ = ["is_branch_linked_to_issue"]


def is_branch_linked_to_issue(
    branch_manager: IssueBranchManager,
    issue_number: int,
    branch_name: str,
) -> bool | None:
    """Check whether a branch is linked to an issue.

    Linked branches are checked first, then the head refs of open PRs that
    close the issue (``includeClosedPrs: false``). Both come from one GraphQL
    request. Once a PR is opened, GitHub drops the branch from the issue's
    linked branches, so the closing-PR fallback keeps the check working.

    The matching is done by mcp-workspace's ``check_linked_branch``; this
    function maps its result.

    Known limitations:
        - Only PRs that close the issue (``Closes #N`` or a manual link) are
          seen; a hand-made PR without that line fails.
        - Matching uses ``head_ref_name`` only, so a fork PR with the same
          branch name matches.
        - If create-pr's pre-PR linkage check fails, the PR body gets no
          ``Closes #N`` line, so the fallback can never match for that PR.

    On failure, the mcp-workspace method logs its own line too.

    Args:
        branch_manager: Manager used for the lookup.
        issue_number: Issue to check against.
        branch_name: Branch to look for.

    Returns:
        True if linked, False if not linked, None if the lookup failed.
    """
    check = check_linked_branch(branch_manager, issue_number, branch_name)
    if check.state is LinkedBranchStatus.UNKNOWN:
        logger.error(f"Could not determine linkage for issue #{issue_number}")
        return None

    if branch_name in check.linked_branches:
        logger.info(f"Branch {branch_name} is a linked branch of issue #{issue_number}")
        return True

    pr = check.matching_closing_pr
    if pr is not None:
        logger.info(
            f"Branch {branch_name} is the head of closing PR #{pr.number} "
            f"for issue #{issue_number}"
        )
        return True

    logger.warning(
        f"Branch {branch_name} is not linked to issue #{issue_number}: "
        f"no linked branch or open closing PR matches "
        f"(a PR without 'Closes #{issue_number}' is not detected). "
        f"Linked branches: {list(check.linked_branches)}, "
        f"closing PRs: {[f'#{pr.number}' for pr in check.closing_prs]}"
    )
    return False
