"""Status banner file for vscodeclaude sessions, with the ❌ note from GitHub."""

import logging
from datetime import datetime
from pathlib import Path

from mcp_coder.mcp_workspace_github import (
    CommentData,
    IssueManager,
    get_trusted_commenters,
    is_trusted_author,
)

from ...config.label_config import load_label_catalogue
from ...workflow_utils.issue_helpers import is_marked
from .templates import (
    INTERVENTION_LINE,
    STATUS_FILE_NAME,
    STATUS_FILE_TEMPLATE,
    STATUS_NOTE_TEMPLATE,
    UNTRUSTED_STATUS_FILE_TEMPLATE,
)

logger = logging.getLogger(__name__)


def get_status_file_path(session_folder: Path) -> Path:
    """Return the status-file path inside a session folder.

    Single source of truth for the `<session folder>/.vscodeclaude_status.txt`
    convention, shared by the writer (`create_status_file`) and the launcher
    (`session_launch.launch_vscode`).
    """
    return session_folder / STATUS_FILE_NAME


def _find_marked_comment(
    comments: list[CommentData],
    trusted: frozenset[str],
    *,
    marker: str = "❌",
    window: int = 3,
) -> str | None:
    """Return the body of the most recent trusted ❌-marked comment, or None."""
    # Filter before the window so untrusted comments cannot push a note out.
    # Not named "trusted_*": CodeQL's name heuristic treats that as a secret.
    vetted = [
        c
        for c in comments
        if is_trusted_author(c["user"], c["author_association"], trusted)
    ]
    for comment in reversed(vetted[-window:]):
        if is_marked(comment["body"], marker):
            return comment["body"]
    return None


def _fetch_marked_comment(project_dir: Path, issue_number: int) -> str | None:
    """Best-effort fetch of the most recent ❌-marked issue comment.

    Never raises: any failure (network, auth, rate limit, or project_dir not
    being a usable git repo yet) is logged as a warning and treated the same
    as "no marked comment found".

    Returns:
        The marked comment's full body, or None on no-match or any failure.
    """
    try:
        comments = IssueManager(project_dir=project_dir).get_comments(issue_number)
        return _find_marked_comment(comments, get_trusted_commenters())
    except Exception as exc:  # pylint: disable=broad-exception-caught
        logger.warning("Failed to fetch issue comments for #%s: %s", issue_number, exc)
        return None


def create_status_file(
    folder_path: Path,
    issue_number: int,
    issue_title: str,
    status: str,
    repo_full_name: str,
    branch_name: str,
    issue_url: str,
    is_intervention: bool,
    untrusted_body: bool = False,
) -> None:
    """Create .vscodeclaude_status.txt in project root.

    Args:
        folder_path: Working folder path
        issue_number: GitHub issue number
        issue_title: Display title (the caller passes ``""`` for a session on
            an untrusted issue body)
        status: Status label
        repo_full_name: Full repo name (owner/repo)
        branch_name: Git branch name
        issue_url: GitHub issue URL
        is_intervention: If True, add intervention warning
        untrusted_body: If True, use the untrusted template (no title, no
            branch). Default False.
    """
    # Get emoji for status from config
    info = load_label_catalogue().status(status)
    block = info.vscodeclaude if info is not None else None
    status_emoji = block.emoji if block is not None else "📋"

    # Build intervention line if needed
    intervention_line = INTERVENTION_LINE if is_intervention else ""

    # Format status file (str.format ignores kwargs a template doesn't use)
    template = (
        UNTRUSTED_STATUS_FILE_TEMPLATE if untrusted_body else STATUS_FILE_TEMPLATE
    )
    content = template.format(
        issue_number=issue_number,
        title=issue_title,
        status_emoji=status_emoji,
        status_name=status,
        repo=repo_full_name,
        branch=branch_name,
        started_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        intervention_line=intervention_line,
        issue_url=issue_url,
    )

    note = _fetch_marked_comment(folder_path, issue_number)
    if note is not None:
        content += STATUS_NOTE_TEMPLATE.format(comment_body=note)

    # Write status file
    status_file = get_status_file_path(folder_path)
    status_file.write_text(content, encoding="utf-8")
