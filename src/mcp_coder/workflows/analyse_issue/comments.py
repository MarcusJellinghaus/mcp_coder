"""Comment helpers of the analyse-issue workflow.

Pure helpers on comment data the caller fetched: no GitHub requests.

The summary comment ends with a hidden marker holding the highest comment id
the run read (``<!-- analyse-issue:summary last-read=<id|none> -->``); the next
run reads only comments with a higher id. Only markers in comments by the
token user count, so nobody else can move that position.
"""

import re
from dataclasses import dataclass

from ...mcp_workspace_github import CommentData, is_trusted_author
from ...workflow_utils.failure_handling import parse_failure_comment
from .definition import COMMAND_TARGET_LABEL_IDS

SUMMARY_MARKER_PREFIX = "<!-- analyse-issue:summary last-read="
RERUN_MARKER = "<!-- analyse-issue:rerun -->"
SUMMARY_HEADING = "## 🤖 Issue analysis"

GITHUB_COMMANDS: frozenset[str] = frozenset({"/approve", *COMMAND_TARGET_LABEL_IDS})
"""Comments that are exactly one of these are commands, never answers."""

_SUMMARY_MARKER_RE = re.compile(re.escape(SUMMARY_MARKER_PREFIX) + r"(\d+|none) -->")


@dataclass(frozen=True)
class RunSummary:
    """Facts reported in the summary comment.

    Attributes:
        answer_urls: URLs of the trusted new comments passed to the LLM.
        comments_read: Number of comments after the last-read marker.
        last_read_id: Highest id of the fetched comments, None if none.
        open_questions: Open questions left in the body.
        questions_left_out: Remaining points not turned into questions.
        unreadable_links: Linked issues that could not be read.
        unlisted_links: Linked issues over the cap, named by number only.
        blockers_unreadable: The list of blockers could not be read.
        checkout_changed: The checkout changed, or could not be checked.
        other_base_branch: The issue's base branch when it differs from the
            checkout, else None.
        approval_line: Auto mode only: whether the issue was approved and
            why; None leaves the line out.
    """

    answer_urls: list[str]
    comments_read: int
    last_read_id: int | None
    open_questions: int
    questions_left_out: int
    unreadable_links: list[int]
    unlisted_links: list[int]
    blockers_unreadable: bool
    checkout_changed: bool
    other_base_branch: str | None
    approval_line: str | None = None


def summary_marker(last_read_id: int | None) -> str:
    """Return the hidden summary marker for a last-read comment id."""
    value = "none" if last_read_id is None else str(last_read_id)
    return f"{SUMMARY_MARKER_PREFIX}{value} -->"


def _parse_summary_marker(body: str) -> tuple[bool, int | None]:
    """Return ``(found, last_read_id)`` for the first summary marker in body."""
    match = _SUMMARY_MARKER_RE.search(body)
    if match is None:
        return False, None
    value = match.group(1)
    return True, None if value == "none" else int(value)


def find_last_read(
    comments: list[CommentData], token_user: str
) -> tuple[bool, int | None]:
    """Find the newest summary comment by the token user.

    Args:
        comments: Issue comments in API order (oldest first).
        token_user: Login of the GitHub token user.

    Returns:
        ``(has_summary_comment, last_read_id)``; ``(False, None)`` when no
        comment by the token user holds a summary marker.
    """
    wanted = token_user.lower()
    for comment in reversed(comments):
        user = comment["user"]
        if not user or user.lower() != wanted:
            continue
        found, last_id = _parse_summary_marker(comment["body"])
        if found:
            return True, last_id
    return False, None


def is_bot_comment(body: str) -> bool:
    """Return True for a summary, rerun or workflow failure comment."""
    return (
        SUMMARY_MARKER_PREFIX in body
        or RERUN_MARKER in body
        or parse_failure_comment(body) is not None
    )


def unread(comments: list[CommentData], last_read_id: int | None) -> list[CommentData]:
    """Return the comments after the last-read marker, in API order.

    Args:
        comments: Issue comments in API order.
        last_read_id: Highest id the last run read; None keeps all ids.

    Returns:
        Comments with an id above ``last_read_id``.
    """
    return [c for c in comments if last_read_id is None or c["id"] > last_read_id]


def new_answers(
    comments: list[CommentData],
    last_read_id: int | None,
    trusted: frozenset[str],
) -> list[CommentData]:
    """Select the trusted comments written after the last run.

    Args:
        comments: Issue comments in API order.
        last_read_id: Highest id the last run read; None keeps all ids.
        trusted: Lowercased allowlist from ``get_trusted_commenters``.

    Returns:
        Comments with a higher id, by a trusted author, not written by the
        workflow itself and not a GitHub command (a body that is exactly one
        of ``GITHUB_COMMANDS`` after stripping whitespace), in API order.
    """
    return [
        c
        for c in unread(comments, last_read_id)
        if is_trusted_author(c["user"], c["author_association"], trusted)
        and not is_bot_comment(c["body"])
        and c["body"].strip() not in GITHUB_COMMANDS
    ]


def last_read(comments: list[CommentData]) -> int | None:
    """Return the highest comment id, or None for no comments."""
    return max((c["id"] for c in comments), default=None)


def _issue_list(numbers: list[int]) -> str:
    return ", ".join(f"#{n}" for n in numbers)


def summary_comment(summary: RunSummary) -> str:
    """Build the summary comment from fixed text and the run's facts.

    Holds no comment bodies or titles, so untrusted text never reaches it.
    Lines without a value are left out; the marker is the last line.

    Args:
        summary: Facts of the run.

    Returns:
        The comment body.
    """
    lines = [SUMMARY_HEADING, "", f"Comments read: {summary.comments_read}."]
    if summary.answer_urls:
        lines.append(f"Answers used: {', '.join(summary.answer_urls)}")
    lines.append(f"Open questions left: {summary.open_questions}.")
    if summary.questions_left_out > 0:
        lines.append(f"{summary.questions_left_out} more points were left out.")
    if summary.unreadable_links:
        lines.append(
            "Linked issues that could not be read: "
            f"{_issue_list(summary.unreadable_links)}"
        )
    if summary.unlisted_links:
        lines.append(
            f"Linked issues not read (limit): {_issue_list(summary.unlisted_links)}"
        )
    if summary.blockers_unreadable:
        lines.append("The list of blockers could not be read.")
    if summary.checkout_changed:
        lines.append(
            "The checkout changed during the analysis or could not be checked."
        )
    if summary.other_base_branch is not None:
        lines.append(
            f"The issue sets base branch `{summary.other_base_branch}`; "
            "the analysis read the current checkout."
        )
    if summary.approval_line is not None:
        lines.append(summary.approval_line)
    lines.extend(["", summary_marker(summary.last_read_id)])
    return "\n".join(lines)


def rerun_comment(issue_number: int) -> str:
    """Build the "please run again" comment for a body changed mid-run.

    Names both ways to run again: the executor cannot read whether the
    ``/analyse`` GitHub command is switched on for the repository.

    Args:
        issue_number: Issue to name in the command line.

    Returns:
        The comment body, ending with ``RERUN_MARKER``.
    """
    return (
        "The issue body changed while the analysis ran. Nothing was written. "
        "Please run it again: comment `/analyse` if it is switched on for this "
        f"repository, or run `mcp-coder analyse-issue {issue_number}`.\n\n"
        f"{RERUN_MARKER}"
    )
