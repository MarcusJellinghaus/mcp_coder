"""Argument definitions for GitHub and Git tool CLI commands.

Extracted from parsers.py to keep file sizes within project limits.
"""

from __future__ import annotations

import argparse

from .set_status_epilog import build_set_status_epilog
from .shared_args import add_project_dir_arg


def configure_get_base_branch(parser: argparse.ArgumentParser) -> None:
    """Add the gh-tool get-base-branch command's arguments."""
    parser.epilog = """Exit codes:
  0  Success - base branch printed to stdout
  1  Could not detect base branch
  2  Error (not a git repo, API failure)"""
    add_project_dir_arg(parser)


def configure_define_labels(parser: argparse.ArgumentParser) -> None:
    """Add the gh-tool define-labels command's arguments."""
    parser.description = (
        "Sync workflow and ignore label definitions to a GitHub repository."
    )
    parser.epilog = """Operations (always):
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
  - Run all optional operations (--init --validate --generate-github-actions)"""
    add_project_dir_arg(parser, help="Project directory. Default: current directory")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview changes without applying them",
    )
    parser.add_argument(
        "--init",
        action="store_true",
        help="Assign the default label to open issues without a status label",
    )
    parser.add_argument(
        "--validate",
        action="store_true",
        help="Check all open issues for errors and warnings",
    )
    parser.add_argument(
        "--generate-github-actions",
        action="store_true",
        help="Write label-new-issues.yml and approve-command.yml to .github/workflows/",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Enable all optional operations (--init --validate --generate-github-actions)",
    )


def configure_issue_stats(parser: argparse.ArgumentParser) -> None:
    """Add the gh-tool issue-stats command's arguments."""
    parser.add_argument(
        "--filter",
        type=str.lower,
        choices=["all", "human", "bot"],
        default="all",
        help="Filter issues by category (default: all)",
    )
    parser.add_argument(
        "--details",
        action="store_true",
        default=False,
        help="Show individual issue details with links",
    )
    add_project_dir_arg(
        parser,
        help="Project directory. Default: current directory",
        metavar="PATH",
    )


def configure_checkout_issue_branch(parser: argparse.ArgumentParser) -> None:
    """Add the gh-tool checkout-issue-branch command's arguments."""
    parser.epilog = """Resolution order:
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
  3  Ambiguous: two or more candidate branches found (listed in log)"""
    parser.add_argument("issue_number", type=int, help="GitHub issue number")
    add_project_dir_arg(parser)


def configure_set_status(parser: argparse.ArgumentParser) -> None:
    """Add the gh-tool set-status command's arguments."""
    parser.epilog = build_set_status_epilog()
    parser.add_argument(
        "status_label",
        nargs="?",
        default=None,
        help="Status label to set (e.g., status-05:plan-ready)",
    )
    parser.add_argument(
        "--issue",
        type=int,
        default=None,
        help="Issue number (default: auto-detect from branch name)",
    )
    add_project_dir_arg(parser)
    parser.add_argument(
        "--force",
        action="store_true",
        help="Bypass clean working directory check",
    )
    parser.add_argument(
        "--from-status",
        type=str,
        default=None,
        help="Only update if current status matches this label (precondition guard)",
    )


def configure_merge_pr(parser: argparse.ArgumentParser) -> None:
    """Add the gh-tool merge-pr command's arguments."""
    parser.description = (
        "Squash-merge an issue's open PR through the GitHub API if no "
        "showstopper blocks it; otherwise refuse. Writes nothing else."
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


def configure_compact_diff(parser: argparse.ArgumentParser) -> None:
    """Add the git-tool compact-diff command's arguments."""
    parser.epilog = """Exit codes:
  0  Success - compact diff printed to stdout
  1  Could not detect base branch
  2  Error (invalid repo, unexpected exception)"""
    parser.add_argument(
        "--base-branch",
        type=str,
        default=None,
        help="Base branch to diff against (default: auto-detected)",
    )
    add_project_dir_arg(parser)
    parser.add_argument(
        "--exclude",
        action="append",
        metavar="PATTERN",
        help="Exclude files matching pattern (repeatable)",
    )
    parser.add_argument(
        "--committed-only",
        action="store_true",
        help="Show only committed changes (exclude uncommitted changes from output)",
    )
