"""``pr_cell`` contributor: the PR column's value (number, link, health flags).

Reads the ``PrHealth`` of the ``pr_health`` source, the resolved status from
the draft and ``RowMemory.last_pr_number``. "merge failed" comes from the
status alone; "merged" comes from the status, or, on a kept row (a closed
issue kept by ``kept_merged``), from a remembered PR number. A row with the
"merged" flag and no open PR shows the remembered number and links to it.

A kept row ignores any leftover ``PR`` fact: the last fact may still show the
PR as open, and a kept cell must never be merge-ready.

Runs on context rows too. Rows without a PR, without failing or running CI
and without a merged / merge-failed flag get no cell.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from mcp_coder.mcp_workspace_github import RepoIdentifier
from mcp_coder.workflow_utils.issue_helpers import ignore_reason
from mcp_coder.workflows.pr_health.assess import PrHealth, escalation_target

from ..cycles.base import cycle_repos
from ..model import AssessContext, CellKey, RowFacts
from ..sources.pr_health import PR, PR_RANGE_IDS
from .base import RowDraft
from .kept_merged import is_kept_closed


@dataclass(frozen=True)
class PrFlag:
    """One health flag; ``source`` names where it comes from (tooltip).

    ``text`` is the stable filter value; ``label`` the cell text (with a count
    or a short word), ``""`` when it is ``text``.
    """

    text: str
    source: str
    label: str = ""

    @property
    def shown(self) -> str:
        """Return the cell text of the flag."""
        return self.label or self.text


GOOD_NEWS: frozenset[str] = frozenset({"CI passed", "approved"})
"""Flag texts the cell text hides while any other flag except ``merged`` shows."""


def shown_flags(flags: Sequence[PrFlag]) -> tuple[PrFlag, ...]:
    """Drop GOOD_NEWS while any flag other than GOOD_NEWS and "merged" is present.

    Returns:
        The flags the PR column's cell text shows, in their order.
    """
    bad = any(flag.text not in GOOD_NEWS and flag.text != "merged" for flag in flags)
    return tuple(flag for flag in flags if not (bad and flag.text in GOOD_NEWS))


@dataclass(frozen=True)
class PrCell:  # pylint: disable=too-many-instance-attributes
    """The PR column's value.

    ``number`` None = no PR known (no open PR, and no remembered PR for a
    merged row): flags only.

    ``escalation_target`` is the internal label id the coordinator would
    escalate the issue to (``escalation_target(health)``); ``None`` without a
    health or when nothing escalates. ``bot_on``: Launch bot runs for the
    row's repo.
    """

    number: int | None = None
    url: str | None = None
    branch: str | None = None
    head_sha: str | None = None
    base_branch: str | None = None
    draft: bool | None = None
    flags: tuple[PrFlag, ...] = ()
    merge_ready: bool = False
    mergeable_state: str | None = None
    escalation_target: str | None = None
    bot_on: bool = False
    ci_run_url: str | None = None
    notes: tuple[str, ...] = ()
    """Tooltip-only lines: alerts not checked, unchanged since."""


PR_CELL: CellKey[PrCell] = CellKey("pr")

PR_SAME_REPO: CellKey[bool] = CellKey("pr_same_repo")
"""PR rows only: the PR's head branch is in the base repo."""

PR_NO_LAUNCH: CellKey[bool] = CellKey("pr_no_launch")
"""PR rows only: the hub runs with --no-launch."""

_LABEL_FLAG_TEXT = {"merge_failed": "merge failed", "merged": "merged"}
"""Flag text of the statuses that are flags on their own, by internal id."""


def is_held(facts: RowFacts, ctx: AssessContext) -> bool:
    """Return whether an ignore label or an open blocker holds the issue."""
    issue = facts.issue.value
    if issue is None:
        return False
    return ignore_reason(issue, ctx.labels.ignore_labels) is not None


def in_pr_range(draft: RowDraft) -> bool:
    """Return whether the row's resolved status is in the PR range; no status = outside."""
    return draft.status is not None and draft.status.internal_id in PR_RANGE_IDS


def merge_ready(health: PrHealth, held: bool) -> bool:
    """Return whether the PR could be merged now (data-model §4.6).

    Unchecked verdicts (``None``), a failed lookup (the other verdicts may be
    partial) and a mergeable state GitHub has not computed yet count as not
    ready.
    """
    return (
        not health.lookup_error
        and health.ci_status == "completed"
        and health.ci_conclusion == "success"
        and health.merge_conflict is False
        and not health.draft
        and health.mergeable_state not in ("behind", "blocked", "unknown")
        and health.alerts_final is True
        and not health.alerts
        and health.trusted_feedback is False
        and not held
    )


CI_FAILING = "CI failing"
CI_RUNNING = "CI running"
"""Flag text matched by the Next Action's waiting reason; keep it as is."""

DRAFT_FLAG = PrFlag("draft", "draft pull request")

_NEWER = "trusted, newer than the last review round"
_HANDLED = "trusted, newer than marked handled"
_STANDING = "trusted"


def _ci_runs(health: PrHealth) -> str:
    """Return "N CI run(s) on the head", or "CI runs on the head" without a count."""
    count = health.ci_run_count
    if not count:
        return "CI runs on the head"
    return f"{count} CI run{'' if count == 1 else 's'} on the head"


def _ci_failing(health: PrHealth) -> PrFlag:
    return PrFlag(CI_FAILING, f"{_ci_runs(health)}: {health.ci_conclusion}")


def _ci_running(health: PrHealth) -> PrFlag:
    return PrFlag(CI_RUNNING, f"{_ci_runs(health)}: not all completed")


def _trust_flags(health: PrHealth) -> list[PrFlag]:
    """Return the untrusted-author and untrusted-feedback flags."""
    flags: list[PrFlag] = []
    if health.author_trusted is False:
        flags.append(
            PrFlag(
                "untrusted PR author",
                f"@{health.pr_author}: alerts and review comments not checked",
            )
        )
    if logins := health.untrusted_logins:
        authors = ", ".join(f"@{login}" for login in logins)
        flags.append(PrFlag("untrusted feedback", f"from {authors} — review manually"))
    return flags


def _counted(count: int, one: str, many: str) -> str:
    """Return "<count> <one|many>"."""
    return f"{count} {one if count == 1 else many}"


def _problem_flags(health: PrHealth) -> list[PrFlag]:
    """Return the conflict, failing-CI and alert flags.

    Alerts count only once ``alerts_final`` is true.
    """
    flags: list[PrFlag] = []
    if health.merge_conflict:
        flags.append(
            PrFlag("merge conflict", "GitHub mergeable_state: dirty", "conflict")
        )
    if health.ci_failed:
        flags.append(_ci_failing(health))
    if health.alerts_final and health.alerts:
        count = len(health.alerts)
        flags.append(
            PrFlag(
                "code-scanning alerts",
                f"{count} open code-scanning alert(s)",
                _counted(count, "alert", "alerts"),
            )
        )
    return flags


def _state_flags(health: PrHealth) -> list[PrFlag]:
    """Return the mergeable-state, review-request, draft and running-CI flags.

    ``behind base``, ``blocked`` and ``unstable`` never show on a draft; on
    any other PR they show whatever the CI state.
    """
    state = health.mergeable_state
    not_draft = health.draft is not True
    flags: list[PrFlag] = []
    if not_draft and state == "behind":
        flags.append(
            PrFlag(
                "behind base",
                "GitHub mergeable_state: behind — the head is out of date with the base",
            )
        )
    if not_draft and state == "blocked":
        flags.append(
            PrFlag(
                "blocked", "branch protection: a required review or check is missing"
            )
        )
    if not_draft and state == "unstable":
        flags.append(PrFlag("unstable", "a non-required check is not passing"))
    if logins := health.requested_reviewers:
        reviewers = ", ".join(f"@{login}" for login in logins)
        flags.append(PrFlag("review requested", f"waiting for {reviewers}"))
    if health.draft is True:
        flags.append(DRAFT_FLAG)
    if health.ci_running:
        flags.append(_ci_running(health))
    if state == "unknown":
        flags.append(
            PrFlag("mergeability pending", "GitHub is still computing mergeability")
        )
    return flags


def _count_flag(
    text: str, count: int | None, source: str, one: str, many: str
) -> list[PrFlag]:
    """Return ``[flag]`` labelled ``<count> <one|many>`` when ``count`` is positive.

    The tooltip source reads ``<count> <source>``.
    """
    if count is None or count <= 0:
        return []
    return [PrFlag(text, f"{count} {source}", _counted(count, one, many))]


def _comment_source(dated: str, comments: int, reviews: int) -> str:
    """Return the ``comments`` flag's source; names both parts when reviews count.

    ``dated`` alone without "Comment" reviews, else
    ``<dated> (N comment(s), M review comment(s))``.
    """
    if not reviews:
        return dated
    parts = [_counted(comments, "comment", "comments")] if comments else []
    parts.append(_counted(reviews, "review comment", "review comments"))
    return f"{dated} ({', '.join(parts)})"


def _review_flags(health: PrHealth) -> list[PrFlag]:
    """Return the changes-requested, thread and comment flags.

    The ``comments`` flag counts conversation comments plus "Comment"
    reviews. The changes-requested and comment counts say "newer than the
    last review round" only when a review watermark filtered them. Without an
    issue the watermark is the handled mark and filters the comments and
    "Comment" reviews only: they say "newer than marked handled", the
    changes-requested reviews stay standing.
    """
    has_issue = health.issue_number is not None
    watermark = health.review_watermark is not None
    reviews_dated = _NEWER if watermark and has_issue else _STANDING
    comments_dated = _STANDING if not watermark else _NEWER if has_issue else _HANDLED
    comments = health.trusted_comments or 0
    comment_reviews = health.trusted_comment_reviews or 0
    return (
        _count_flag(
            "changes requested",
            health.trusted_changes_requested,
            reviews_dated,
            "changes requested",
            "changes requested",
        )
        + _count_flag(
            "unresolved threads",
            health.trusted_threads,
            _STANDING,
            "thread",
            "threads",
        )
        + _count_flag(
            "comments",
            comments + comment_reviews,
            _comment_source(comments_dated, comments, comment_reviews),
            "comment",
            "comments",
        )
    )


def _good_flags(health: PrHealth) -> list[PrFlag]:
    """Return the passed-CI and approved flags."""
    flags: list[PrFlag] = []
    if health.ci_status == "completed" and health.ci_conclusion == "success":
        flags.append(PrFlag("CI passed", f"{_ci_runs(health)}: success"))
    if health.approved is True:
        flags.append(PrFlag("approved", "approved by a trusted reviewer"))
    return flags


def health_flags(health: PrHealth) -> list[PrFlag]:
    """Return the flags of an open PR, worst first (issue rows and PR rows).

    Order: trust, conflict / failing CI / alerts, review feedback, mergeable
    state / review requested / draft / running CI / pending mergeability,
    then good news.
    Flag texts carry no counts (counts go into ``label`` and ``source``), so
    the PR column's filter values stay stable.
    """
    return (
        _trust_flags(health)
        + _problem_flags(health)
        + _review_flags(health)
        + _state_flags(health)
        + _good_flags(health)
    )


def health_notes(health: PrHealth, since: datetime | None) -> tuple[str, ...]:
    """Return the tooltip-only lines of a PR health (issue rows and PR rows).

    ``since``: since when the health is unchanged, shown in local time;
    ``None`` gives no age line.
    """
    notes: list[str] = []
    if health.alerts_skipped is not None:
        notes.append(
            "alerts not checked: code scanning off or not accessible"
            f" (HTTP {health.alerts_skipped})"
        )
    if since is not None:
        notes.append(f"unchanged since {since.astimezone():%Y-%m-%d %H:%M}")
    return tuple(notes)


def _label_flags(draft: RowDraft) -> list[PrFlag]:
    """Return the merged / merge-failed flag of the resolved status, if any."""
    status = draft.status
    if status is None or status.internal_id not in _LABEL_FLAG_TEXT:
        return []
    return [PrFlag(_LABEL_FLAG_TEXT[status.internal_id], f"label {status.name}")]


def _is_merged(flags: list[PrFlag]) -> bool:
    """Return whether the flags include ``merged``."""
    return any(flag.text == _LABEL_FLAG_TEXT["merged"] for flag in flags)


def _pr_url(facts: RowFacts, number: int | None) -> str | None:
    """Return ``<repo https url>/pull/<number>``; ``None`` without a number."""
    if number is None:
        return None
    base = RepoIdentifier.from_repo_url(facts.repo.repo_url).https_url
    return f"{base}/pull/{number}"


class PrCellContributor:
    """Sets ``PR_CELL`` from the PR health and the resolved status."""

    name = "pr_cell"
    order = 110

    def contribute(self, facts: RowFacts, ctx: AssessContext, draft: RowDraft) -> None:
        """Set the PR cell; append a why-line when the branch is not resolved.

        The why-line needs the status to be in the PR range as well.
        """
        kept = is_kept_closed(draft, facts)
        memory = ctx.memory.get(facts.key)
        remembered = memory.last_pr_number if memory is not None else None
        label_flags = _label_flags(draft)
        if kept and remembered is not None and not _is_merged(label_flags):
            label_flags.append(
                PrFlag("merged", f"issue closed while PR #{remembered} was open")
            )
        number = remembered if _is_merged(label_flags) else None
        fact = None if kept else facts.get(PR)
        health = fact.value if fact is not None else None
        bot_on = facts.repo.name in cycle_repos(
            "bot", ctx.repos, ctx.settings, ctx.options
        )
        if health is None:
            if label_flags:
                draft.set_cell(
                    PR_CELL,
                    PrCell(
                        number=number,
                        url=_pr_url(facts, number),
                        flags=tuple(label_flags),
                        bot_on=bot_on,
                    ),
                )
            return
        if health.branch_status in ("not_found", "ambiguous") and in_pr_range(draft):
            draft.why.append(f"no PR: branch {health.branch_status}")
        if health.pr_number is None:
            flags = list(label_flags)
            if health.ci_failed:
                flags.append(_ci_failing(health))
            if health.ci_running:
                flags.append(_ci_running(health))
            if flags:
                draft.set_cell(
                    PR_CELL,
                    PrCell(
                        number=number,
                        url=_pr_url(facts, number),
                        branch=health.branch,
                        flags=tuple(flags),
                        escalation_target=escalation_target(health),
                        bot_on=bot_on,
                        ci_run_url=health.ci_run_url,
                        # pr_unchanged_since is never cleared: it may still
                        # hold the time of a PR closed since; no age line here.
                        notes=health_notes(health, since=None),
                    ),
                )
            return
        since = memory.pr_unchanged_since if memory is not None else None
        draft.set_cell(
            PR_CELL,
            PrCell(
                number=health.pr_number,
                url=_pr_url(facts, health.pr_number),
                branch=health.branch,
                head_sha=health.head_sha,
                base_branch=health.base_branch,
                draft=health.draft,
                flags=tuple(label_flags + health_flags(health)),
                merge_ready=merge_ready(health, is_held(facts, ctx)),
                mergeable_state=health.mergeable_state,
                escalation_target=escalation_target(health),
                bot_on=bot_on,
                ci_run_url=health.ci_run_url,
                notes=health_notes(health, since),
            ),
        )
