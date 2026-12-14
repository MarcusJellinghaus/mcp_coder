"""Argument parser definitions for GitHub and Git tool CLI commands.

Extracted from parsers.py to keep file sizes within project limits.
"""

from __future__ import annotations

from typing import Any

from .command_catalog import COMMAND_DESCRIPTIONS
from .commands.set_status import build_set_status_epilog
from .parsers import WideHelpFormatter
from .shared_args import add_project_dir_arg


def add_gh_tool_parsers(subparsers: Any) -> None:
    """Add gh-tool command parsers."""
    gh_tool_parser = subparsers.add_parser("gh-tool", help="GitHub tool commands")
    gh_tool_subparsers = gh_tool_parser.add_subparsers(
        dest="gh_tool_subcommand",
        help="Available GitHub tool commands",
        metavar="SUBCOMMAND",
    )

    # gh-tool get-base-branch command
    get_base_branch_parser = gh_tool_subparsers.add_parser(
        "get-base-branch",
        help=COMMAND_DESCRIPTIONS["gh-tool get-base-branch"],
        formatter_class=WideHelpFormatter,
        epilog="""Exit codes:
  0  Success - base branch printed to stdout
  1  Could not detect base branch
  2  Error (not a git repo, API failure)""",
    )
    add_project_dir_arg(get_base_branch_parser)

    # gh-tool define-labels (moved from top-level)
    define_labels_parser = gh_tool_subparsers.add_parser(
        "define-labels",
        help=COMMAND_DESCRIPTIONS["gh-tool define-labels"],
        description="Sync workflow and ignore label definitions to a GitHub repository.",
        epilog="""Operations (always):
  - Validate labels config (default label, promotes_to targets)
  - Create, update, and delete status-* label definitions from config
  - Create missing ignore labels (Overview, Epic, blocked, wait); existing
    ones are never overwritten

With --init:
  - Assign the default label to open issues without a status label

With --validate:
  - Check all open issues for errors (multiple status labels)
    and warnings (stale bot processes)

With --generate-github-actions:
  - Write label-new-issues.yml and approve-command.yml
    to {project_dir}/.github/workflows/

With --all:
  - Run all optional operations (--init --validate --generate-github-actions)""",
        formatter_class=WideHelpFormatter,
    )
    add_project_dir_arg(
        define_labels_parser, help="Project directory. Default: current directory"
    )
    define_labels_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview changes without applying them",
    )
    define_labels_parser.add_argument(
        "--init",
        action="store_true",
        help="Assign the default label to open issues without a status label",
    )
    define_labels_parser.add_argument(
        "--validate",
        action="store_true",
        help="Check all open issues for errors and warnings",
    )
    define_labels_parser.add_argument(
        "--generate-github-actions",
        action="store_true",
        help="Write label-new-issues.yml and approve-command.yml to .github/workflows/",
    )
    define_labels_parser.add_argument(
        "--all",
        action="store_true",
        help="Enable all optional operations (--init --validate --generate-github-actions)",
    )

    # gh-tool issue-stats (moved from coordinator)
    issue_stats_parser = gh_tool_subparsers.add_parser(
        "issue-stats",
        help=COMMAND_DESCRIPTIONS["gh-tool issue-stats"],
        formatter_class=WideHelpFormatter,
    )
    issue_stats_parser.add_argument(
        "--filter",
        type=str.lower,
        choices=["all", "human", "bot"],
        default="all",
        help="Filter issues by category (default: all)",
    )
    issue_stats_parser.add_argument(
        "--details",
        action="store_true",
        default=False,
        help="Show individual issue details with links",
    )
    add_project_dir_arg(
        issue_stats_parser,
        help="Project directory. Default: current directory",
        metavar="PATH",
    )

    # gh-tool checkout-issue-branch command
    checkout_branch_parser = gh_tool_subparsers.add_parser(
        "checkout-issue-branch",
        help=COMMAND_DESCRIPTIONS["gh-tool checkout-issue-branch"],
        formatter_class=WideHelpFormatter,
        epilog="""Resolution order:
  1. Linked branch, open PR referencing the issue, closed PR whose
     branch still exists, branch-name pattern (N-... / .../N_...)
  2. Otherwise: linked branches, open closing-PR heads and matching
     remote branches; exactly one is checked out
  3. Otherwise: a new linked branch is created

Exit codes:
  0  Branch checked out (found, single candidate, or created)
  1  Issue not found, or branch creation failed
  2  Error (invalid project dir, no repo identifier, lookup or
     ls-remote failed, API error, git checkout failed)
  3  Ambiguous: two or more candidate branches found (listed in log)""",
    )
    checkout_branch_parser.add_argument(
        "issue_number", type=int, help="GitHub issue number"
    )
    add_project_dir_arg(checkout_branch_parser)

    # gh-tool set-status command
    set_status_parser = gh_tool_subparsers.add_parser(
        "set-status",
        help=COMMAND_DESCRIPTIONS["gh-tool set-status"],
        formatter_class=WideHelpFormatter,
        epilog=build_set_status_epilog(),
    )
    set_status_parser.add_argument(
        "status_label",
        nargs="?",
        default=None,
        help="Status label to set (e.g., status-05:plan-ready)",
    )
    set_status_parser.add_argument(
        "--issue",
        type=int,
        default=None,
        help="Issue number (default: auto-detect from branch name)",
    )
    add_project_dir_arg(set_status_parser)
    set_status_parser.add_argument(
        "--force",
        action="store_true",
        help="Bypass clean working directory check",
    )
    set_status_parser.add_argument(
        "--from-status",
        type=str,
        default=None,
        help="Only update if current status matches this label (precondition guard)",
    )

    # gh-tool merge-pr command
    merge_pr_parser = gh_tool_subparsers.add_parser(
        "merge-pr",
        help=COMMAND_DESCRIPTIONS["gh-tool merge-pr"],
        description="Squash-merge an issue's open PR through the GitHub API if no "
        "showstopper blocks it; otherwise refuse. Writes nothing else.",
        formatter_class=WideHelpFormatter,
        epilog="""Exit codes:
  0  Merged - "merged PR #N for issue #<issue> into <base>" printed to stdout
  1  Refused - "refused: <token>" printed to stdout
  2  Error (invalid project dir, unknown --repo, --repo with --project-dir,
     no repository or GitHub token, auth error, rate limit, branch listing
     failed (checkout only), unexpected exception)
  With --repo, a GitHub error in the PR lookup (incl. auth, rate limit) refuses no-pr.

Refusal tokens:
  no-pr, several-prs, draft, threads, changes-requested, review-read-failed,
  ci-failed, ci-not-green, alerts, alerts-unavailable, dirty, behind,
  not-mergeable:<state>, head-moved, merge-refused:<status>""",
    )
    merge_pr_parser.add_argument("issue_number", type=int, help="GitHub issue number")
    add_project_dir_arg(merge_pr_parser)
    merge_pr_parser.add_argument(
        "--repo",
        type=str,
        default=None,
        metavar="REPO",
        help="Coordinator section name or owner/repo from the user config.toml: "
        "merge that repo's PR without a local checkout. Not with --project-dir",
    )


def add_git_tool_parsers(subparsers: Any) -> None:
    """Add git-tool command parsers."""
    git_tool_parser = subparsers.add_parser("git-tool", help="Git tool commands")
    git_tool_subparsers = git_tool_parser.add_subparsers(
        dest="git_tool_subcommand",
        help="Available Git tool commands",
        metavar="SUBCOMMAND",
    )

    # git-tool compact-diff command
    compact_diff_parser = git_tool_subparsers.add_parser(
        "compact-diff",
        help=COMMAND_DESCRIPTIONS["git-tool compact-diff"],
        formatter_class=WideHelpFormatter,
        epilog="""Exit codes:
  0  Success - compact diff printed to stdout
  1  Could not detect base branch
  2  Error (invalid repo, unexpected exception)""",
    )
    compact_diff_parser.add_argument(
        "--base-branch",
        type=str,
        default=None,
        help="Base branch to diff against (default: auto-detected)",
    )
    add_project_dir_arg(compact_diff_parser)
    compact_diff_parser.add_argument(
        "--exclude",
        action="append",
        metavar="PATTERN",
        help="Exclude files matching pattern (repeatable)",
    )
    compact_diff_parser.add_argument(
        "--committed-only",
        action="store_true",
        help="Show only committed changes (exclude uncommitted changes from output)",
    )
