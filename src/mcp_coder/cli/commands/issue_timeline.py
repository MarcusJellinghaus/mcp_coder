"""The `mcp-coder issue-timeline` command: one issue's timeline as text or JSON."""

from __future__ import annotations

import argparse
import logging
from datetime import UTC, datetime
from pathlib import Path

from ...mcp_workspace_git import get_repository_identifier
from ...services.issue_timeline import load
from ...services.issue_timeline.render import timeline_json, timeline_text
from ...utils.argparse_types import positive_int
from ...utils.repo_config import (
    RepoSection,
    RepoSectionNotFoundError,
    resolve_repo_section,
)

logger = logging.getLogger(__name__)


def _resolve_repo(repo: str | None) -> RepoSection:
    """Return --repo's section, else the cwd origin's section, else the bare cwd repo.

    Without a section for the cwd origin, the repo is named ``owner/repo`` and
    has no executor job, so only the GitHub part loads.

    Raises:
        ValueError: Unknown --repo, no GitHub origin remote in the current
            directory, or an unreadable / malformed config.toml.
    """
    if repo:
        return resolve_repo_section(repo)
    cwd = Path.cwd()
    identifier = get_repository_identifier(cwd)
    if identifier is None:
        raise ValueError(
            f"No GitHub origin remote in {cwd}: run from the repo root or pass --repo"
        )
    try:
        return resolve_repo_section(identifier.full_name)
    except RepoSectionNotFoundError:
        # Only "no matching section" falls back; config errors propagate.
        return RepoSection(identifier.full_name, identifier.https_url, None)


def execute_issue_timeline(args: argparse.Namespace) -> int:
    """Print the issue timeline as text or JSON.

    Returns:
        0 issue exists and a part loaded; 1 issue missing or every part failed
        (output still printed); 2 unknown --repo or no git repo / origin.
    """
    try:
        section = _resolve_repo(args.repo)
    except ValueError as exc:
        logger.error("%s", exc)
        return 2
    timeline = load.load_timeline(
        section.name,
        section.repo_url,
        section.executor_job_path,
        args.issue,
        None,
        datetime.now(UTC),
    )
    print(timeline_json(timeline) if args.json else timeline_text(timeline))
    if timeline.github_not_found or all(timeline.part_errors().values()):
        return 1
    return 0


def configure_issue_timeline(parser: argparse.ArgumentParser) -> None:
    """Add the issue-timeline command's arguments."""
    parser.epilog = (
        "Exit codes:\n"
        "  0  Timeline printed; the issue exists and at least one part loaded\n"
        "  1  Timeline printed, but the issue does not exist or every part failed\n"
        "  2  Error (unknown --repo, no git repo or origin remote in the current\n"
        "     directory, usage error)"
    )
    parser.add_argument("issue", type=positive_int, help="GitHub issue or PR number")
    parser.add_argument(
        "--repo",
        metavar="REPO",
        default=None,
        help="Coordinator section name or owner/repo "
        "(default: the current directory's origin remote)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print the timeline model as JSON",
    )
