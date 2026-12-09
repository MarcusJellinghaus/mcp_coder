"""gh-tool merge-pr: squash-merge an issue's open PR unless a showstopper blocks it.

Works only through the GitHub API on the PR's head SHA: never reads the local
HEAD, never checks out, and writes nothing besides the merge itself (no labels,
comments, rebase or push). Prints one result line on stdout:
``merged PR #<pr> into <base>`` (exit 0) or ``refused: <token>`` (exit 1).
Every error raises and ends at the top-level handler (exit 2).
"""

import argparse
import logging
import re
from pathlib import Path

from ...mcp_workspace_git import list_remote_branches
from ...mcp_workspace_github import PRFeedback, PullRequestData, PullRequestManager
from ...workflow_steps.merge import check_ci_on_sha, pr_head_sha, squash_merge
from ...workflow_steps.merge_alerts import run_alert_gate
from ...workflow_steps.rebase import _poll_mergeable_state
from ...workflow_utils.rate_limit import as_rate_limit
from ...workflows.utils import resolve_project_dir

logger = logging.getLogger(__name__)

_READY_STATES = frozenset({"clean", "has_hooks"})


def _find_pr(project_dir: Path, issue_number: int) -> PullRequestData | str:
    """Find the issue's single open PR among the matching remote branches.

    Args:
        project_dir: Path to the project directory.
        issue_number: GitHub issue number.

    Returns:
        The PR, or the refusal token ``no-pr`` / ``several-prs``.

    Raises:
        RuntimeError: If listing the remote branches failed.
    """
    remote = list_remote_branches(project_dir)
    if not remote["success"]:
        raise RuntimeError(
            f"git ls-remote failed: {remote['stderr'] or remote['error']}"
        )
    pattern = re.compile(rf"(^|/){issue_number}[-_]")
    branches = [name for name in remote["branches"] if pattern.search(name)]
    if not branches:
        logger.warning("No remote branch found for issue #%d", issue_number)
        return "no-pr"
    manager = PullRequestManager(project_dir)
    prs = [
        pr
        for branch in branches
        for pr in manager.find_pull_request_by_head(branch)
        if pr["head_sha"]
    ]
    if not prs:
        logger.warning(
            "No open PR with a head SHA for branch(es) %s", ", ".join(branches)
        )
        return "no-pr"
    if len(prs) > 1:
        logger.warning(
            "Several open PRs for issue #%d: %s",
            issue_number,
            ", ".join(f"#{pr['number']} ({pr['head_branch']})" for pr in prs),
        )
        return "several-prs"
    return prs[0]


def _review_token(feedback: PRFeedback) -> str | None:
    """Judge the review state of one ``get_pr_feedback`` read.

    Alert sections are ignored; the alert gate judges those.

    Args:
        feedback: Result of ``get_pr_feedback``.

    Returns:
        A refusal token, or None when the review state allows the merge.

    Raises:
        GitHubRateLimitError: If the threads or comments read hit a rate limit.
    """  # noqa: DOC502 - raised as a variable, type not visible to ruff
    unavailable = feedback["unavailable"]
    for section in ("threads", "comments"):
        exc = unavailable.get(section)
        if exc is not None:
            rate_limit = as_rate_limit(exc)
            if rate_limit is not None:
                raise rate_limit from exc
    if "threads" in unavailable:
        logger.warning("Review threads could not be read: %s", unavailable["threads"])
        return "review-read-failed"
    if feedback["unresolved_threads"]:
        return "threads"
    if feedback["changes_requested"]:
        return "changes-requested"
    return None


def _mergeable_token(state: str | None) -> str | None:
    """Map GitHub's mergeable_state to a refusal token.

    Args:
        state: The polled mergeable_state; None when it could not be read.

    Returns:
        None when the PR is ready to merge, else the refusal token.
    """
    state = state or "unknown"
    if state in _READY_STATES:
        return None
    if state in ("dirty", "behind"):
        return state
    return f"not-mergeable:{state}"


def _decide(  # pylint: disable=too-many-return-statements
    project_dir: Path, issue_number: int
) -> str:
    """Run the showstopper checks in order and merge when none blocks.

    Args:
        project_dir: Path to the project directory.
        issue_number: GitHub issue number.

    Returns:
        The stdout line: ``merged PR #<pr> into <base>`` or ``refused: <token>``.

    Raises:
        RuntimeError: On a rate limit reported by the alert gate or the merge
            call (HTTP 429).
    """
    found = _find_pr(project_dir, issue_number)
    if isinstance(found, str):
        return f"refused: {found}"
    pr = found
    number, branch, sha = pr["number"], pr["head_branch"], pr["head_sha"]
    # _find_pr only returns PRs with a head SHA.
    assert sha is not None  # noqa: S101  # nosec B101
    logger.info("Checking PR #%d (%s at %s)", number, branch, sha)

    if pr["draft"]:
        return "refused: draft"

    token = _review_token(PullRequestManager(project_dir).get_pr_feedback(number))
    if token is not None:
        return f"refused: {token}"

    verdict = check_ci_on_sha(project_dir, branch, sha)
    if verdict == "failed":
        return "refused: ci-failed"
    if verdict == "soft":
        logger.warning("No passed CI run on %s", sha)
        return "refused: ci-not-green"

    gate = run_alert_gate(project_dir, number, sha)
    if gate.verdict == "rate_limited":
        raise RuntimeError("GitHub rate limit hit while reading code-scanning alerts")
    if gate.verdict == "check_failed":
        logger.warning("Alert check failed: %s", gate.detail)
        return "refused: alerts-unavailable"
    if gate.verdict == "alerts":
        return "refused: alerts"

    token = _mergeable_token(_poll_mergeable_state(project_dir, branch))
    if token is not None:
        return f"refused: {token}"

    # The gate always reads feedback before a "clear" verdict.
    assert gate.feedback is not None  # noqa: S101  # nosec B101
    token = _review_token(gate.feedback)
    if token is not None:
        return f"refused: {token}"

    if pr_head_sha(project_dir, branch) != sha:
        logger.warning("PR #%d head moved away from %s", number, sha)
        return "refused: head-moved"

    result = squash_merge(project_dir, pr, sha)
    if result["outcome"] == "merged":
        return f"merged PR #{number} into {pr['base_branch']}"
    if result["status"] == 409:
        logger.warning("Merge refused, head moved: %s", result["message"])
        return "refused: head-moved"
    if result["status"] == 429:
        raise RuntimeError(f"GitHub returned 429 on merge: {result['message']}")
    logger.warning("Merge refused: %s", result["message"])
    return f"refused: merge-refused:{result['status'] or 'error'}"


def execute_merge_pr(args: argparse.Namespace) -> int:
    """Execute the gh-tool merge-pr command.

    Args:
        args: Parsed arguments with ``issue_number`` and ``project_dir``.

    Returns:
        0: Merged - ``merged PR #N into <base>`` printed to stdout
        1: Refused - ``refused: <token>`` printed to stdout
        2: Error (invalid project dir, no GitHub token, auth error, rate
           limit, branch listing failed, unexpected exception)
    """
    try:
        project_dir = resolve_project_dir(args.project_dir)
        line = _decide(project_dir, args.issue_number)
    except ValueError as e:
        # Invalid --project-dir, or no GitHub token.
        logger.error("%s", e)
        return 2
    except Exception as e:  # pylint: disable=broad-exception-caught  # top-level CLI error boundary
        logger.error("Error during merge-pr: %s", e)
        logger.debug("Exception details:", exc_info=True)
        return 2
    print(line)
    return 0 if line.startswith("merged PR #") else 1
