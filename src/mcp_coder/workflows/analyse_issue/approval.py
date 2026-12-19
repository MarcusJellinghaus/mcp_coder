"""Automatic approval decision of the analyse-issue auto mode.

``decide_approval`` is pure: it maps the facts read after the body was
written to the final status label. The texts it returns are fixed, so the
summary line built from them carries no issue content. ``check_approval``
gathers the facts: from the issue read back after the write, and from one
more comment read.
"""

import logging
from dataclasses import dataclass

from mcp_coder.config.label_config import (
    build_label_lookups,
    get_epic_label_names,
    get_labels_config_path,
    get_promotions,
    load_labels_config,
)
from mcp_coder.mcp_workspace_github import (
    CommentData,
    IssueData,
    IssueManager,
    is_trusted_author,
)
from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflow_utils.runtime import RunContext
from mcp_coder.workflows.analyse_issue.body import open_questions_none
from mcp_coder.workflows.analyse_issue.comments import new_answers
from mcp_coder.workflows.analyse_issue.definition import SUCCESS_LABEL_ID
from mcp_coder.workflows.analyse_issue.llm import AnalysisResult

logger = logging.getLogger(__name__)

REASON_NOT_DISMISSED = "the review did not end with dismiss"
REASON_OPEN_QUESTIONS = "open questions remain"
REASON_COMMENTS_UNREADABLE = "the comments could not be read again"
REASON_ANSWERS_CHANGED = "new or edited answers arrived during the run"
REASON_TITLE_CHANGED = "the title changed during the run"
REASON_EPIC = "the issue is an Epic"
REASON_BLOCKERS_UNKNOWN = "the blocker state could not be read"
REASON_AUTHOR_UNTRUSTED = "the issue author is not trusted"
REASON_CHECKOUT_CHANGED = (
    "the checkout changed during the analysis or could not be checked"
)
REASON_OTHER_BASE_BRANCH = "the issue sets another base branch"


@dataclass(frozen=True)
class ApprovalFacts:  # pylint: disable=too-many-instance-attributes
    """Facts read after the body was written; drives ``decide_approval``."""

    status_unchanged: bool
    """Open, and the run's busy label is the only status label."""
    dismissed: bool
    """The review verdict was dismiss."""
    no_open_questions: bool
    """``## Open questions`` is exactly ``None.``."""
    answers_unchanged: bool | None
    """None: the second comment read failed."""
    title_unchanged: bool
    is_epic: bool
    blocked_by_open: int | None
    """None: unknown."""
    author_trusted: bool
    checkout_changed: bool
    """Changed during the run, or could not be checked."""
    other_base_branch: bool
    """The issue sets a base branch other than the checkout."""


@dataclass(frozen=True)
class ApprovalDecision:
    """Outcome of ``decide_approval``."""

    label_id: str | None
    """Final label ID; None: set no label (status changed)."""
    approved: bool
    reason: str | None
    """Fixed text when not approved, else None."""


def _checks(facts: ApprovalFacts) -> list[tuple[bool, str]]:
    """Return (failed, reason) per approval condition, in reporting order."""
    return [
        (not facts.dismissed, REASON_NOT_DISMISSED),
        (not facts.no_open_questions, REASON_OPEN_QUESTIONS),
        (facts.answers_unchanged is None, REASON_COMMENTS_UNREADABLE),
        (facts.answers_unchanged is False, REASON_ANSWERS_CHANGED),
        (not facts.title_unchanged, REASON_TITLE_CHANGED),
        (facts.is_epic, REASON_EPIC),
        (facts.blocked_by_open is None, REASON_BLOCKERS_UNKNOWN),
        (not facts.author_trusted, REASON_AUTHOR_UNTRUSTED),
        (facts.checkout_changed, REASON_CHECKOUT_CHANGED),
        (facts.other_base_branch, REASON_OTHER_BASE_BRANCH),
    ]


def decide_approval(
    facts: ApprovalFacts, to_id: str, blocked_id: str
) -> ApprovalDecision:
    """Decide the final status label of an auto-mode run.

    Args:
        facts: Facts read after the body was written.
        to_id: Label ID to approve to when no blocker is open.
        blocked_id: Label ID to park at when a blocker is open.

    Returns:
        No label when the status changed during the run; the success label
        with the first failing condition's reason; else the approval target.
    """
    if not facts.status_unchanged:
        return ApprovalDecision(label_id=None, approved=False, reason=None)
    for failed, reason in _checks(facts):
        if failed:
            return ApprovalDecision(
                label_id=SUCCESS_LABEL_ID, approved=False, reason=reason
            )
    target = blocked_id if facts.blocked_by_open else to_id
    return ApprovalDecision(label_id=target, approved=True, reason=None)


def approval_targets() -> tuple[str, str]:
    """Return the label IDs the success label promotes to: (to, when blocked).

    Read from the ``promotes_to`` / ``promotes_to_when_blocked`` of the
    success label in labels.json, the same targets ``/approve`` uses.

    Raises:
        ValueError: If the success label has no blocked promotion target.
    """
    config = load_labels_config(get_labels_config_path())
    lookups = build_label_lookups(config)
    name = lookups["id_to_name"][SUCCESS_LABEL_ID]
    _, to_name, blocked_name = next(p for p in get_promotions(config) if p[0] == name)
    if blocked_name is None:
        raise ValueError(f"{name} has no promotes_to_when_blocked")
    return lookups["name_to_id"][to_name], lookups["name_to_id"][blocked_name]


def approval_line(
    decision: ApprovalDecision, label_name: str, blockers: str | None
) -> str | None:
    """Return the summary comment line for ``decision``.

    Args:
        decision: The approval decision.
        label_name: GitHub name of the label that was set.
        blockers: Open blockers, e.g. ``"#12, #34"``, or None.

    Returns:
        None when no label is set; else the approved or not-approved line.
    """
    if decision.label_id is None:
        return None
    if decision.approved:
        line = f"Approved automatically: status set to `{label_name}`."
        if blockers:
            line += f" Open blockers: {blockers}."
        return line
    return f"Not approved automatically: {decision.reason}; the issue is back with you."


def _keys(comments: list[CommentData]) -> list[tuple[int, str]]:
    """Return (id, body) per comment: an edited answer counts as changed."""
    return [(c["id"], c["body"]) for c in comments]


def _answers_unchanged(
    run: RunContext,
    number: int,
    answers: list[CommentData],
    last_read_id: int | None,
    trusted: frozenset[str],
) -> bool | None:
    """Read the comments again and compare the new answers with ``answers``.

    Returns:
        True when they are the same (ID and text), False when not, None when
        the comments could not be read.
    """
    try:
        comments = IssueManager(run.project_dir).get_comments_or_raise(number)
    except Exception:  # pylint: disable=broad-exception-caught
        logger.warning("Issue #%d: the comments could not be read again", number)
        return None
    return _keys(new_answers(comments, last_read_id, trusted)) == _keys(answers)


def open_blockers(run: RunContext, count: int) -> str:
    """Return the open blockers of the run's issue, e.g. ``"#3, owner/repo#5"``.

    Args:
        run: The run context.
        count: Open blockers as counted by the issue read; the fallback.

    Returns:
        ``#N`` for this repository, ``owner/repo#N`` for another; when the
        list fails or holds no open blocker, ``"<count> issue(s)"``. Never
        raises.
    """
    fallback = f"{count} issue(s)"
    number = run.issue_number
    if number is None:
        return fallback
    try:
        manager = IssueManager(run.project_dir)
        full_name = manager.repo_identifier.full_name
        refs = manager.list_dependencies(full_name, number, "blocked_by")
    except Exception:  # pylint: disable=broad-exception-caught
        logger.warning("Issue #%d: the list of blockers could not be read", number)
        return fallback
    names = [
        (
            f"#{ref.number}"
            if ref.repo_full_name.lower() == full_name.lower()
            else f"{ref.repo_full_name}#{ref.number}"
        )
        for ref in refs
        if ref.state == "open"
    ]
    return ", ".join(names) if names else fallback


def check_approval(  # pylint: disable=too-many-arguments,too-many-locals
    run: RunContext,
    *,
    start: IssueData,
    written: IssueData,
    answers: list[CommentData],
    last_read_id: int | None,
    trusted: frozenset[str],
    result: AnalysisResult,
    checkout_changed: bool,
    other_base_branch: bool,
) -> tuple[str | None, str | None]:
    """Gather the approval facts, decide, and build the summary line.

    A failed second comment read is a fact (not approved), never an abort.

    Args:
        run: The run context.
        start: The issue as read when it was claimed.
        written: The issue as read back after the body was written.
        answers: The trusted new comments passed to the LLM.
        last_read_id: The last-read comment ID the run started from.
        trusted: Lowercased commenter allowlist.
        result: The analysis result.
        checkout_changed: The checkout changed or could not be checked.
        other_base_branch: The issue sets a base branch other than the checkout.

    Returns:
        ``(final label ID, approval line)``; ``(None, None)`` when the status
        changed during the run, so no label is set.
    """
    config = load_labels_config(get_labels_config_path())
    lookups = build_label_lookups(config)
    busy_name = lookups["id_to_name"][run.definition.busy_label_id]
    status_labels = [n for n in written["labels"] if n in lookups["all_names"]]
    epic_names = {name.lower() for name in get_epic_label_names(config)}

    facts = ApprovalFacts(
        status_unchanged=written["state"] == "open" and status_labels == [busy_name],
        dismissed=result.dismissed,
        no_open_questions=open_questions_none(result.draft),
        answers_unchanged=_answers_unchanged(
            run, written["number"], answers, last_read_id, trusted
        ),
        title_unchanged=written["title"] == start["title"],
        is_epic=any(label.lower() in epic_names for label in written["labels"]),
        blocked_by_open=written.get("blocked_by_open"),
        author_trusted=is_trusted_author(
            written["user"], written["author_association"], trusted
        ),
        checkout_changed=checkout_changed,
        other_base_branch=other_base_branch,
    )
    to_id, blocked_id = approval_targets()
    decision = decide_approval(facts, to_id, blocked_id)
    blockers = (
        open_blockers(run, facts.blocked_by_open or 0)
        if decision.label_id == blocked_id
        else None
    )
    label_name = lookups["id_to_name"].get(decision.label_id or "", "")
    if decision.label_id is None:
        logger.log(OUTPUT, "Issue #%d: status changed; no label set", written["number"])
    else:
        logger.log(
            OUTPUT,
            "Issue #%d: %s",
            written["number"],
            f"approved to {label_name}" if decision.approved else decision.reason,
        )
    return decision.label_id, approval_line(decision, label_name, blockers)
