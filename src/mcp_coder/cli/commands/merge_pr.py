"""gh-tool merge-pr: squash-merge an issue's open PR unless a showstopper blocks it.

Works only through the GitHub API on the PR's head SHA: never reads the local
HEAD, never checks out, and writes nothing besides the merge itself, except
that after a merge into a non-default branch it closes the issues the PR names
and comments on each (no labels, rebase or push). Works on a local checkout
(``--project-dir``) or, with ``--repo``, on a coordinator repo without any
checkout. Prints one result line on stdout:
``merged PR #<pr> for issue #<N> into <base>`` (exit 0) or ``refused: <token>``
(exit 1). Every error raises and ends at the top-level handler (exit 2).
"""

import argparse
import logging
import re
from pathlib import Path

from ...mcp_workspace_git import list_remote_branches
from ...mcp_workspace_github import PullRequestData, PullRequestManager
from ...utils.repo_config import resolve_repo_url
from ...workflow_steps.merge_check import (
    READY_STATES,
    MergeCheck,
    MergeReason,
    check_merge,
    review_block,
    squash_merge,
)
from ...workflow_utils.github_target import Target, manager_kwargs
from ...workflows.utils import resolve_project_dir
from ..shared_args import add_project_dir_arg

logger = logging.getLogger(__name__)

_TOKENS: dict[MergeReason, str] = {
    "threads": "threads",
    "changes_requested": "changes-requested",
    "review_read_failed": "review-read-failed",
    "ci_failed": "ci-failed",
    "ci_not_green": "ci-not-green",
    "alerts_open": "alerts",
    "alert_check_failed": "alerts-unavailable",
    "pr_changed": "head-moved",
}


def _find_pr(target: Target, issue_number: int) -> PullRequestData | str:
    """Find the issue's single open PR among the matching head branches.

    A checkout (``Path``) takes the branch names from ``git ls-remote``; a repo
    URL takes them from the open PRs' head branches. A GitHub error while
    listing the open PRs yields no names, hence ``no-pr``.

    Args:
        target: Project directory or GitHub repo URL.
        issue_number: GitHub issue number.

    Returns:
        The PR, or the refusal token ``no-pr`` / ``several-prs``.

    Raises:
        RuntimeError: If listing the remote branches of a checkout failed.
    """
    manager: PullRequestManager | None
    if isinstance(target, Path):
        remote = list_remote_branches(target)
        if not remote["success"]:
            raise RuntimeError(
                f"git ls-remote failed: {remote['stderr'] or remote['error']}"
            )
        names = remote["branches"]
        manager = None
    else:
        manager = PullRequestManager(**manager_kwargs(target))
        names = [pr["head_branch"] for pr in manager.list_pull_requests(state="open")]
    pattern = re.compile(rf"(^|/){issue_number}[-_]")
    branches = list(dict.fromkeys(name for name in names if pattern.search(name)))
    if not branches:
        logger.warning("No head branch found for issue #%d", issue_number)
        return "no-pr"
    if manager is None:
        manager = PullRequestManager(**manager_kwargs(target))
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


def _mergeable_token(state: str | None) -> str | None:
    """Map GitHub's mergeable_state to a refusal token.

    Args:
        state: The polled mergeable_state; None when it could not be read.

    Returns:
        None when the PR is ready to merge, else the refusal token.
    """
    state = state or "unknown"
    if state in READY_STATES:
        return None
    if state in ("dirty", "behind"):
        return state
    return f"not-mergeable:{state}"


def _check_token(check: MergeCheck, number: int, sha: str) -> str | None:
    """Map the shared merge check to a refusal token.

    The check judges the review state before the head re-read, so open
    threads refuse as ``threads`` ahead of ``head-moved``.

    Args:
        check: Result of ``check_merge``.
        number: PR number, for the log line.
        sha: The PR head SHA that was checked, for the log lines.

    Returns:
        None when the PR may be merged, else the refusal token.

    Raises:
        RuntimeError: On a rate limit reported by the alert gate.
    """
    reason = check.reason
    if reason == "rate_limited":
        raise RuntimeError("GitHub rate limit hit while reading code-scanning alerts")
    if reason in ("dirty", "behind", "not_mergeable"):
        return _mergeable_token(check.mergeable_state)
    if reason is None:
        return None
    if reason == "ci_not_green":
        logger.warning("No passed CI run on %s", sha)
    elif reason == "alert_check_failed":
        logger.warning("Alert check failed: %s", check.detail)
    elif reason == "pr_changed":
        logger.warning("PR #%d head moved away from %s", number, sha)
    return _TOKENS[reason]


def _decide(target: Target, issue_number: int) -> str:
    """Run the showstopper checks in order and merge when none blocks.

    Args:
        target: Project directory or GitHub repo URL.
        issue_number: GitHub issue number.

    Returns:
        The stdout line: ``merged PR #<pr> for issue #<N> into <base>`` or
        ``refused: <token>``.

    Raises:
        RuntimeError: On a rate limit reported by the alert gate or the merge
            call (HTTP 429). A rate limit raised by a GitHub call, also one in
            the review read, propagates as is.
    """
    found = _find_pr(target, issue_number)
    if isinstance(found, str):
        return f"refused: {found}"
    pr = found
    number, branch, sha = pr["number"], pr["head_branch"], pr["head_sha"]
    # _find_pr only returns PRs with a head SHA.
    assert sha is not None  # noqa: S101  # nosec B101
    logger.info("Checking PR #%d (%s at %s)", number, branch, sha)

    if pr["draft"]:
        return "refused: draft"

    block = review_block(
        PullRequestManager(**manager_kwargs(target)).get_pr_feedback(number)
    )
    if block is not None:
        return f"refused: {_TOKENS[block]}"

    check = check_merge(target, branch, number, sha, wait_ci=True, judge_mergeable=True)
    token = _check_token(check, number, sha)
    if token is not None:
        return f"refused: {token}"

    attempt = squash_merge(target, pr, sha)
    result = attempt.result
    if attempt.kind == "merged":
        return f"merged PR #{number} for issue #{issue_number} into {pr['base_branch']}"
    if attempt.kind == "pr_changed":
        logger.warning("Merge refused, head moved: %s", result["message"])
        return "refused: head-moved"
    if attempt.kind == "rate_limited":
        raise RuntimeError(f"GitHub returned 429 on merge: {result['message']}")
    logger.warning("Merge refused: %s", result["message"])
    return f"refused: merge-refused:{result['status'] or 'error'}"


def execute_merge_pr(args: argparse.Namespace) -> int:
    """Execute the gh-tool merge-pr command.

    Args:
        args: Parsed arguments with ``issue_number``, ``project_dir`` and
            ``repo``.

    Returns:
        0: Merged - ``merged PR #N for issue #<issue> into <base>`` printed
           to stdout
        1: Refused - ``refused: <token>`` printed to stdout
        2: Error (invalid project dir, unknown --repo, --repo with
           --project-dir, no GitHub token, auth error, rate limit, branch
           listing failed (checkout only), unexpected exception)
    """
    if args.repo and args.project_dir:
        logger.error("--repo and --project-dir are mutually exclusive")
        return 2
    try:
        target: Target = (
            resolve_repo_url(args.repo)
            if args.repo
            else resolve_project_dir(args.project_dir)
        )
        line = _decide(target, args.issue_number)
    except ValueError as e:
        # Invalid --project-dir, unknown --repo, or no GitHub token.
        logger.error("%s", e)
        return 2
    except Exception as e:  # pylint: disable=broad-exception-caught  # top-level CLI error boundary
        logger.error("Error during merge-pr: %s", e)
        logger.debug("Exception details:", exc_info=True)
        return 2
    print(line)
    return 0 if line.startswith("merged PR #") else 1


def configure_merge_pr(parser: argparse.ArgumentParser) -> None:
    """Add the gh-tool merge-pr command's arguments."""
    parser.description = (
        "Squash-merge an issue's open PR through the GitHub API if no "
        "showstopper blocks it; otherwise refuse. Besides the merge, it only "
        "closes and comments on the PR's issues after a merge into a "
        "non-default branch; no labels, rebase or push."
    )
    parser.epilog = """Exit codes:
  0  Merged - "merged PR #N for issue #<issue> into <base>" printed to stdout
  1  Refused - "refused: <token>" printed to stdout
  2  Error (invalid project dir, unknown --repo, --repo with --project-dir,
     no repository or GitHub token, auth error, rate limit, branch listing
     failed (checkout only), unexpected exception)
  With --repo, a GitHub error in the PR lookup (incl. auth, rate limit) refuses no-pr.

Refusal tokens:
  no-pr, several-prs, draft, threads, changes-requested, review-read-failed,
  ci-failed, ci-not-green, alerts, alerts-unavailable, dirty, behind,
  not-mergeable:<state>, head-moved, merge-refused:<status>"""
    parser.add_argument("issue_number", type=int, help="GitHub issue number")
    add_project_dir_arg(parser)
    parser.add_argument(
        "--repo",
        type=str,
        default=None,
        metavar="REPO",
        help="Coordinator section name or owner/repo from the user config.toml: "
        "merge that repo's PR without a local checkout. Not with --project-dir",
    )
