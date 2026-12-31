"""Steps of the analyse-issue workflow up to the built body.

Every step inside ``run_workflow`` turns a failed read, trust check or lookup
into a :class:`WorkflowAbort` with a fixed message: neither exception text nor
issue text ever reaches a failure comment. :func:`claim_issue` runs before
``run_workflow`` and returns None instead of aborting.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TypeVar

from mcp_coder.config.label_config import load_label_catalogue
from mcp_coder.mcp_workspace_git import (
    get_current_branch_name,
    get_latest_commit_sha,
    get_working_tree_status,
)
from mcp_coder.mcp_workspace_github import (
    BodyTrust,
    CommentData,
    GitHubRateLimitError,
    IssueData,
    IssueManager,
    get_authenticated_username,
    get_trusted_commenters,
    is_trusted_author,
)
from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflow_utils.failure_handling import WorkflowAbort
from mcp_coder.workflow_utils.issue_trust import evaluate_body_trust
from mcp_coder.workflow_utils.label_transitions import update_workflow_label
from mcp_coder.workflow_utils.runtime import RunContext

from .body import (
    RunKind,
    base_branch_matches,
    compose_body,
    issue_refs,
    original_idea,
    split_first_run,
)
from .definition import ACCEPTED_LABEL_IDS
from .llm import (
    AnalysisError,
    AnalysisFailure,
    AnalysisInput,
    AnalysisResult,
    analyse,
)

__all__ = [
    "MAX_LINKED_ISSUES",
    "IssueData",
    "LinkedIssues",
    "Snapshot",
    "analyse_with_llm",
    "build_body",
    "checkout_snapshot",
    "claim_issue",
    "read_comments",
    "read_linked_issues",
    "require_known_layout",
    "require_trusted_body",
    "require_valid_base_branch",
    "token_user",
    "trusted_logins",
]

logger = logging.getLogger(__name__)

_T = TypeVar("_T")

MAX_LINKED_ISSUES = 5
TITLE_WITHHELD = "(title withheld)"

LAYOUT_MESSAGE = "The Original idea markers are missing or broken"

ANALYSIS_MESSAGES: dict[AnalysisFailure, str] = {
    AnalysisFailure.LAYOUT: "The draft did not meet the layout rules after the repairs",
    AnalysisFailure.VERDICT: "The supervisor gave no valid verdict after the repairs",
    AnalysisFailure.SESSION: "An LLM turn left no session to resume",
}
"""Fixed failure-comment text for each :class:`AnalysisFailure`."""


@dataclass(frozen=True)
class LinkedIssues:
    r"""The linked issues passed to the LLM, and those that were not.

    Attributes:
        texts: ``"#N <title>\\n<body>"`` of the trusted linked issues read.
        unreadable: Linked issues that are missing, failed to read, are not
            trusted or are pull requests.
        unlisted: Linked issues over :data:`MAX_LINKED_ISSUES`, not read.
        blockers_unreadable: The list of blockers could not be read.
    """

    texts: list[str]
    unreadable: list[int]
    unlisted: list[int]
    blockers_unreadable: bool


@dataclass(frozen=True)
class Snapshot:
    """The checkout state around the LLM call; None marks a failed read.

    Attributes:
        branch: Current branch name.
        head: HEAD commit SHA.
        status: ``(staged, modified, untracked)`` paths.
    """

    branch: str | None
    head: str | None
    status: tuple[list[str], ...] | None


def _issue_number(run: RunContext) -> int:
    """Return the run's issue number.

    Raises:
        WorkflowAbort: If the run has no issue number.
    """
    if run.issue_number is None:
        raise WorkflowAbort("general", "Setup", "No issue number was given")
    return run.issue_number


def _manager(run: RunContext, stage: str, message: str) -> IssueManager:
    """Create the run's issue manager; a failure aborts with ``message``.

    Returns:
        The issue manager for the project directory.

    Raises:
        WorkflowAbort: If the manager cannot be created.
    """
    try:
        return IssueManager(run.project_dir)
    except Exception as exc:  # pylint: disable=broad-exception-caught
        raise WorkflowAbort("general", stage, message) from exc


def claim_issue(
    project_dir: Path, issue_number: int, busy_label_id: str
) -> IssueData | None:
    """Read the issue and set the busy label when the run may start.

    The issue must be open and carry exactly one workflow status label, one
    of :data:`ACCEPTED_LABEL_IDS`. Never raises :class:`WorkflowAbort`.

    Args:
        project_dir: Project git repository.
        issue_number: Issue to analyse.
        busy_label_id: Label ID of the run's busy label.

    Returns:
        The issue as read before the label change, or None when it cannot be
        read, is not claimable or the label change failed.
    """
    try:
        manager = IssueManager(project_dir)
        issue = manager.get_issue_or_raise(issue_number)
    except Exception:  # pylint: disable=broad-exception-caught
        logger.error("Issue #%d could not be read", issue_number)
        return None

    if issue["state"] != "open":
        logger.error("Issue #%d is not open", issue_number)
        return None

    labels = load_label_catalogue()
    status_ids = [
        info.internal_id for name in issue["labels"] if (info := labels.status(name))
    ]
    if len(status_ids) != 1 or status_ids[0] not in ACCEPTED_LABEL_IDS:
        logger.error(
            "Issue #%d does not have exactly one status label the analysis starts from",
            issue_number,
        )
        return None

    try:
        claimed = update_workflow_label(
            manager,
            from_label_id=status_ids[0],
            to_label_id=busy_label_id,
            validated_issue_number=issue_number,
            log_level=OUTPUT,
        )
    except GitHubRateLimitError:
        logger.error("GitHub rate limit while claiming issue #%d", issue_number)
        return None
    if not claimed:
        logger.error("The busy label could not be set on issue #%d", issue_number)
        return None
    return issue


def require_trusted_body(run: RunContext, issue: IssueData) -> None:
    """Abort unless the issue body comes from a trusted author.

    Raises:
        WorkflowAbort: If the body is untrusted or the check failed.
    """
    stage = "Trust check"
    message = "The issue body is not from a trusted author; nothing was rewritten"
    manager = _manager(run, stage, message)
    try:
        result = evaluate_body_trust(manager, issue)
    except GitHubRateLimitError as exc:
        raise WorkflowAbort("general", stage, message) from exc
    if result.status is not BodyTrust.TRUSTED:
        raise WorkflowAbort("general", stage, message)


def require_valid_base_branch(run: RunContext, issue: IssueData) -> None:
    """Abort when the issue's ``### Base Branch`` section is malformed.

    Raises:
        WorkflowAbort: If the issue read reported a base-branch error.
    """
    if issue.get("base_branch_error"):
        logger.error("Issue #%s: malformed Base Branch section", run.issue_number)
        raise WorkflowAbort(
            "general", "Base branch check", "The `### Base Branch` section is malformed"
        )


def read_comments(run: RunContext) -> list[CommentData]:
    """Read all comments of the run's issue.

    Returns:
        The comments in API order.

    Raises:
        WorkflowAbort: If the comments cannot be read.
    """
    stage = "Comments"
    message = "The issue comments could not be read"
    number = _issue_number(run)
    manager = _manager(run, stage, message)
    try:
        return manager.get_comments_or_raise(number)
    except Exception as exc:  # pylint: disable=broad-exception-caught
        raise WorkflowAbort("general", stage, message) from exc


def token_user(run: RunContext) -> str:
    """Return the login of the GitHub token user.

    Raises:
        WorkflowAbort: If the login cannot be looked up.
    """
    stage = "Token user"
    message = "The GitHub token user could not be read"
    manager = _manager(run, stage, message)
    try:
        return get_authenticated_username(manager.repo_identifier.hostname)
    except Exception as exc:  # pylint: disable=broad-exception-caught
        raise WorkflowAbort("general", stage, message) from exc


def trusted_logins(run: RunContext) -> frozenset[str]:
    """Return the commenter allowlist.

    Raises:
        WorkflowAbort: If the allowlist cannot be read.
    """
    try:
        return get_trusted_commenters()
    except Exception as exc:  # pylint: disable=broad-exception-caught
        logger.error("Issue #%s: trusted commenters not read", run.issue_number)
        raise WorkflowAbort(
            "general", "Trusted commenters", "The trusted commenters could not be read"
        ) from exc


def require_known_layout(run: RunContext, kind: RunKind) -> None:
    """Abort when the body's original-idea markers are missing or broken.

    Raises:
        WorkflowAbort: If ``kind`` is :attr:`RunKind.INVALID`.
    """
    if kind is RunKind.INVALID:
        raise WorkflowAbort("general", "Layout check", LAYOUT_MESSAGE)
    logger.log(OUTPUT, "Issue #%s: %s run", run.issue_number, kind.value)


def _same_repo(repo: str, full_name: str) -> bool:
    return repo.lower() == full_name.lower()


def _title(issue: IssueData, trusted: frozenset[str]) -> str:
    """Return the title, or :data:`TITLE_WITHHELD` for an untrusted author."""
    if issue["title"] and is_trusted_author(
        issue["user"], issue["author_association"], trusted
    ):
        return issue["title"]
    return TITLE_WITHHELD


def _is_pull_request(issue: IssueData) -> bool:
    """Return True when ``issue`` is a pull request (its web URL is ``/pull/N``).

    ``find_issue`` accepts pull request numbers and drops the payload's
    ``pull_request`` field, so the web URL is the only sign left.
    """
    return "/pull/" in (issue.get("url") or "")


def read_linked_issues(run: RunContext, issue: IssueData) -> LinkedIssues:
    """Read the parent, the blockers and the ``#N`` issues the body names.

    Only issues of this repository count. The first :data:`MAX_LINKED_ISSUES`
    are read; an issue that is missing or fails to read, whose body is not
    trusted, or that is a pull request is listed as unreadable and its text is
    not passed on.
    A failed blocker lookup only sets a flag.

    Returns:
        The linked issue texts and the issues left out.

    Raises:
        WorkflowAbort: If the issue manager or the allowlist cannot be set up.
    """  # noqa: DOC502 - raised by _manager / trusted_logins
    manager = _manager(run, "Linked issues", "The linked issues could not be read")
    trusted = trusted_logins(run)
    full_name = manager.repo_identifier.full_name
    number = issue["number"]

    candidates: list[int] = []
    parent = issue.get("parent")
    if parent and _same_repo(parent["repo"], full_name):
        candidates.append(parent["number"])

    blockers_unreadable = False
    try:
        for ref in manager.list_dependencies(full_name, number, "blocked_by"):
            if _same_repo(ref.repo_full_name, full_name):
                candidates.append(ref.number)
    except Exception:  # pylint: disable=broad-exception-caught
        logger.warning("Issue #%d: the list of blockers could not be read", number)
        blockers_unreadable = True

    candidates.extend(issue_refs(issue["body"]))
    unique = list(dict.fromkeys(n for n in candidates if n != number))

    texts: list[str] = []
    unreadable: list[int] = []
    # Looked up outside the ``try``: an mcp-workspace without ``find_issue`` must
    # fail with AttributeError, not list every linked issue as unreadable.
    find_issue = manager.find_issue
    for linked_number in unique[:MAX_LINKED_ISSUES]:
        try:
            linked = find_issue(linked_number)
            if linked is not None and (
                _is_pull_request(linked)
                or evaluate_body_trust(manager, linked).status is not BodyTrust.TRUSTED
            ):
                linked = None
        except Exception:  # pylint: disable=broad-exception-caught
            linked = None
        if linked is None:
            unreadable.append(linked_number)
            continue
        texts.append(f"#{linked_number} {_title(linked, trusted)}\n{linked['body']}")

    return LinkedIssues(
        texts=texts,
        unreadable=unreadable,
        unlisted=unique[MAX_LINKED_ISSUES:],
        blockers_unreadable=blockers_unreadable,
    )


def _part(read: Callable[[], _T], label: str) -> _T | None:
    """Call ``read``; log and return None when it raises.

    Returns:
        The value ``read`` returned, or None when it raised.
    """
    try:
        return read()
    except Exception:  # pylint: disable=broad-exception-caught
        logger.warning("Checkout snapshot: %s could not be read", label)
        return None


def checkout_snapshot(run: RunContext) -> Snapshot:
    """Record branch, HEAD and working tree; never raises.

    Returns:
        The snapshot; a part that could not be read is None.
    """
    project_dir = run.project_dir
    branch = _part(lambda: get_current_branch_name(project_dir), "the branch")
    head = _part(lambda: get_latest_commit_sha(project_dir), "HEAD")
    result = _part(lambda: get_working_tree_status(project_dir), "the status")

    status: tuple[list[str], ...] | None = None
    if result is not None and result["success"]:
        status = (
            list(result["staged"]),
            list(result["modified"]),
            list(result["untracked"]),
        )
    return Snapshot(branch=branch, head=head, status=status)


def analyse_with_llm(
    run: RunContext,
    issue: IssueData,
    kind: RunKind,
    answers: list[CommentData],
    linked: LinkedIssues,
) -> AnalysisResult:
    """Run the drafter and the supervisor on the trusted issue data.

    Returns:
        The accepted draft and the number of points left out.

    Raises:
        WorkflowAbort: If an LLM session fails or the draft stays unusable.
    """  # noqa: DOC501 - from_llm_error builds a WorkflowAbort
    first_run = kind is RunKind.FIRST
    recognised = split_first_run(issue["body"])[1] if first_run else ""
    data = AnalysisInput(
        issue_number=issue["number"],
        first_run=first_run,
        issue_text=f"{_title(issue, trusted_logins(run))}\n\n{issue['body']}",
        recognised_sections=recognised,
        answers=[answer["body"] for answer in answers],
        linked=list(linked.texts),
    )
    logger.log(
        OUTPUT,
        "Analysing issue #%d (%s run): %d new answers, %d linked issues",
        issue["number"],
        kind.value,
        len(data.answers),
        len(data.linked),
    )
    try:
        result = analyse(
            run.project_dir, run.provider, run.mcp_config, run.settings_file, data
        )
    except AnalysisError as exc:
        raise WorkflowAbort(
            "general", "Analysis", ANALYSIS_MESSAGES[exc.cause]
        ) from exc
    except Exception as exc:  # pylint: disable=broad-exception-caught
        raise WorkflowAbort.from_llm_error(
            exc, "Analysis ({reason})", message="The LLM session failed"
        ) from exc
    logger.log(
        OUTPUT,
        "Analysis done: %d open questions left out",
        result.questions_left_out,
    )
    return result


def build_body(run: RunContext, issue: IssueData, kind: RunKind, draft: str) -> str:
    """Build the new issue body from the draft and the original text.

    Returns:
        The complete body to write.

    Raises:
        WorkflowAbort: If the original text cannot be found or the body would
            change the base branch.
    """
    try:
        original = (
            split_first_run(issue["body"])[0]
            if kind is RunKind.FIRST
            else original_idea(issue["body"])
        )
    except ValueError as exc:
        raise WorkflowAbort("general", "Build body", LAYOUT_MESSAGE) from exc
    base_branch = issue.get("base_branch")
    body = compose_body(draft, original, base_branch)
    if not base_branch_matches(body, base_branch):
        logger.error("Issue #%s: the base branch would change", run.issue_number)
        raise WorkflowAbort(
            "general",
            "Build body",
            "The rewritten body would change the base branch; nothing was written",
        )
    return body
