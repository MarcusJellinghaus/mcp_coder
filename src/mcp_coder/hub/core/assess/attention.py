"""``attention`` contributor: the row's attention level and its reasons.

The resolved status label's ``attention`` (labels.json) sets the base level;
the PR rules of F3 read the ``PrHealth`` of the ``pr_health`` source and only
apply once that fact has a value. Unchecked verdicts (``None``) never raise a
level. Every emit goes through ``RowDraft.raise_attention``, so the highest
level of all contributors wins. Runs on context rows too.
"""

from __future__ import annotations

from mcp_coder.workflows.pr_health.assess import PrHealth

from ..model import AssessContext, Attention, RowFacts
from ..sources.pr_health import PR
from .base import RowDraft
from .pr_cell import PR_CELL, PrCell, in_pr_range, is_held

LEVELS: dict[str, Attention] = {
    "yellow": Attention.YELLOW,
    "red": Attention.RED,
    "dark_red": Attention.DARK_RED,
}
LABEL_REASONS: dict[str, str] = {
    "yellow": "the bot is fixing it",
    "red": "needs you; a process covers it",
    "dark_red": "no process covers it; take a look",
}


def automated_problems(health: PrHealth) -> list[str]:
    """Return the problems the coordinator escalates from status-10 itself."""
    problems: list[str] = []
    if health.merge_conflict:
        problems.append("merge conflict")
    if health.ci_failed:
        problems.append("CI failing")
    return problems


def review_problems(health: PrHealth) -> list[str]:
    """Return the problems that need a review process (final alerts, trusted feedback)."""
    problems: list[str] = []
    if health.alerts_final and health.alerts:
        problems.append("code-scanning alerts")
    if health.trusted_feedback is True:
        problems.append("review feedback")
    return problems


def _pr_rules(  # pylint: disable=too-many-arguments,too-many-positional-arguments
    health: PrHealth,
    held: bool,
    is_10: bool,
    in_range: bool,
    bot_on: bool,
    draft: RowDraft,
) -> None:
    """Raise the levels of F3's PR rules.

    The held rule applies only when the status is in the PR range. Automated
    problems are yellow only while Launch bot runs for the repo; off, nothing
    picks the escalated label up, so they are red.
    """
    automated = automated_problems(health)
    review = review_problems(health)
    prefix = f"PR #{health.pr_number}: " if health.pr_number is not None else ""
    if is_10 and not held and automated:
        if bot_on:
            draft.raise_attention(
                Attention.YELLOW,
                f"{prefix}{', '.join(automated)}"
                " — the coordinator escalates it automatically",
            )
        else:
            draft.raise_attention(
                Attention.RED,
                f"{prefix}{', '.join(automated)} — Launch bot is off",
            )
    if is_10 and review:
        draft.raise_attention(
            Attention.RED, f"{prefix}{', '.join(review)} not yet escalated"
        )
    if held and in_range and (problems := automated + review):
        draft.raise_attention(
            Attention.RED, f"held: automation won't handle {', '.join(problems)}"
        )
    if is_10 and health.branch_status in ("not_found", "ambiguous"):
        draft.raise_attention(
            Attention.DARK_RED, f"status-10 but branch {health.branch_status}"
        )
    for reason in untrusted_reasons(health):
        draft.raise_attention(Attention.DARK_RED, reason)


def untrusted_reasons(health: PrHealth) -> tuple[str, ...]:
    """Return the dark-red reasons of an untrusted PR author and untrusted feedback.

    Shared by issue rows (``_pr_rules``) and PR rows, so both word them alike.
    """
    reasons: list[str] = []
    if health.author_trusted is False:
        reasons.append(f"untrusted PR author @{health.pr_author}")
    if logins := health.untrusted_logins:
        authors = ", ".join(f"@{login}" for login in logins)
        reasons.append(f"untrusted PR feedback from {authors}")
    return tuple(reasons)


class AttentionContributor:
    """Raises the row's attention from the status label and the PR health."""

    name = "attention"
    order = 120

    def contribute(self, facts: RowFacts, ctx: AssessContext, draft: RowDraft) -> None:
        """Raise the label's level, then the PR rules' levels."""
        status = draft.status
        if status is not None and status.attention is not None:
            draft.raise_attention(
                LEVELS[status.attention],
                f"{status.name}: {LABEL_REASONS[status.attention]}",
            )
        fact = facts.get(PR)
        health = fact.value if fact is not None else None
        if health is None:
            return
        is_10 = status is not None and status.internal_id == "pr_created"
        cell = draft.cells.get(PR_CELL.name)
        bot_on = isinstance(cell, PrCell) and cell.bot_on
        _pr_rules(health, is_held(facts, ctx), is_10, in_pr_range(draft), bot_on, draft)
