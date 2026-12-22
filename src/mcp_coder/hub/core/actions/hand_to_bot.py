"""Row actions that hand a status-10 PR problem to its next step.

One entry per escalation target of the coordinator's PR-health check: merge
conflict (status-71), failing CI (status-81) and review follow-up
(status-91). ``applies`` reads the row only: the entry whose target equals
``PrCell.escalation_target`` is offered, so the hub never picks a label the
coordinator would not.

``run`` writes no label itself. Inside the dispatch lock shared with
``mcp-coder coordinator`` it re-reads the issue and runs the coordinator's
``check_pr_health`` on it, so the hub and the coordinator never write
concurrently and the label written is the one the fresh PR check picks.
``ref.update_issue_labels`` is not read, as the coordinator does not read it.
"""

from __future__ import annotations

import dataclasses
import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import cast

from mcp_coder.config.label_config import load_label_catalogue
from mcp_coder.mcp_workspace_github import (
    GitHubRateLimitError,
    IssueData,
    IssueManager,
    RepoIdentifier,
    refresh_issue_in_cache,
)
from mcp_coder.workflows.coordinator.dispatch_lock import (
    DispatchLockError,
    dispatch_lock,
    dispatch_lock_path,
)
from mcp_coder.workflows.pr_health.checks import PR_CREATED_LABEL, check_pr_health

# Module import, not ``from ..engine_actions import action_error``:
# engine_actions imports this package, so the name may not exist yet at import.
from .. import engine_actions
from ..assess.interactive_session import SESSION_CELL
from ..assess.pr_cell import PR_CELL
from ..model import Fact, HubSnapshot, IssueKey, RepoName, RowView
from ..rate_budget import utc_now
from ..results import ActionResult
from ..sources.pr_health import SOURCE_NAME
from .base import Action, ActionContext

logger = logging.getLogger(__name__)

BUSY_MESSAGE = "Bot is dispatching — try again in a moment"
"""Status-bar text when another dispatch cycle holds the lock."""

_HAND_OVER_ERRORS = (DispatchLockError, GitHubRateLimitError)
"""Errors that end a hand-over as ``ok=False``; any other propagates."""


@dataclass(frozen=True)
class _Target:
    """One escalation target and its menu entry."""

    internal_id: str
    action_id: str
    label: str
    tail: str
    bot: bool
    """A bot step (71 / 81); False for the human step (91)."""


_CONFLICT = _Target(
    internal_id="merge_conflict",
    action_id="hand_to_bot_conflict",
    label="Hand to bot: resolve merge conflict (→ status-71)",
    tail=(
        "The bot then rebases the branch and resolves the conflict"
        " (status-72 while it runs)."
    ),
    bot=True,
)
_CI = _Target(
    internal_id="failing_ci",
    action_id="hand_to_bot_ci",
    label="Hand to bot: fix failing CI (→ status-81)",
    tail="The bot then runs the CI fix loop (status-82 while it runs).",
    bot=True,
)
_REVIEW = _Target(
    internal_id="pr_review_comments",
    action_id="start_review_follow_up",
    label="Start review follow-up (→ status-91)",
    tail=(
        "This is your step: Launch interactive opens a session with /pr_comment_triage."
    ),
    bot=False,
)


def _applies(
    target: _Target,
) -> Callable[[RowView | None, RepoName | None, HubSnapshot], bool]:
    """Return the ``applies`` of ``target``'s action."""

    def applies(
        row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot
    ) -> bool:
        del repo, snapshot
        if row is None or row.kind != "issue" or row.status is None:
            return False
        if row.status.internal_id != "pr_created" or row.held:
            return False
        cell = row.cells.get(PR_CELL)
        if cell is None or cell.escalation_target != target.internal_id:
            return False
        if SOURCE_NAME in row.stale:
            return False
        session = row.cells.get(SESSION_CELL)
        return session is not None and not session.no_launch

    return applies


def _confirm(target: _Target) -> Callable[[RowView | None], str | None]:
    """Return the ``confirm`` of ``target``'s action."""

    def confirm(row: RowView | None) -> str | None:
        if row is None:
            return None
        name = load_label_catalogue().by_id(target.internal_id).name
        text = f"Change #{row.key[1]} from {PR_CREATED_LABEL} to {name}? {target.tail}"
        cell = row.cells.get(PR_CELL)
        if target.bot and cell is not None and not cell.bot_on:
            text += (
                f" Launch bot is off for {row.repo_name}:"
                " only the scheduled coordinator job picks this up."
            )
        return text

    return confirm


def _result(
    ok: bool, message: str, key: IssueKey, issue: IssueData, read_at: datetime
) -> ActionResult:
    """Return a result carrying the re-read issue and a ``pr_health`` re-check."""
    return ActionResult(
        ok=ok,
        message=message,
        issues={key: Fact(issue, read_at)},
        memory={key: lambda m: dataclasses.replace(m, refreshed_at=read_at)},
        force={SOURCE_NAME: frozenset({key})},
        refresh={SOURCE_NAME: False},
    )


def _run(target: _Target) -> Callable[[ActionContext, RowView | None], ActionResult]:
    """Return the ``run`` of ``target``'s action."""
    applies = _applies(target)

    def run(ctx: ActionContext, row: RowView | None) -> ActionResult:
        """Re-read the issue and let the PR-health check escalate it.

        ``DispatchLockError`` and ``GitHubRateLimitError`` end as
        ``ok=False``; a rate limit's message is ``action_error``'s, naming the
        reset time like every other action. Any other exception propagates to
        the action runner, which also reports ``ok=False``.

        Returns:
            ``ok=True`` with the issue carrying the written label once
            ``check_pr_health`` escalated it; otherwise ``ok=False`` with the
            reason. Every path that re-read the issue returns it, stamps
            ``refreshed_at`` and forces a ``pr_health`` re-check; a gone
            issue is removed.
        """
        if ctx.options.no_launch:
            return ActionResult(ok=False, message="hand to bot disabled (--no-launch)")
        ref = ctx.registry.by_name(row.repo_name) if row is not None else None
        if row is None or ref is None or not applies(row, None, ctx.snapshot):
            return ActionResult(ok=False, message="nothing to hand over")
        key = row.key
        number = key[1]
        fresh: IssueData | None = None
        read_at = utc_now()
        try:
            with dispatch_lock(dispatch_lock_path(), "hub") as lock:
                if not lock.acquired:
                    return ActionResult(ok=False, message=BUSY_MESSAGE)
                fresh = refresh_issue_in_cache(
                    RepoIdentifier.from_full_name(ref.full_name),
                    IssueManager(repo_url=ref.repo_url),
                    number,
                )
                if fresh is None:
                    return ActionResult(
                        ok=False,
                        message=f"#{number} no longer exists — not changed",
                        removed_issues=frozenset({key}),
                    )
                if PR_CREATED_LABEL not in fresh["labels"]:
                    return _result(
                        False,
                        f"#{number} is no longer status-10 — not changed",
                        key,
                        fresh,
                        read_at,
                    )
                escalated = check_pr_health(
                    ref.name, {"repo_url": ref.repo_url}, [fresh]
                )
        except _HAND_OVER_ERRORS as exc:
            logger.warning("Hub hand to bot: %s #%d failed: %s", ref.name, number, exc)
            message = (
                engine_actions.action_error(exc)
                if isinstance(exc, GitHubRateLimitError)
                else f"hand to bot failed: {exc}"
            )
            if fresh is None:
                return ActionResult(ok=False, message=message)
            return _result(False, message, key, fresh, read_at)
        label = escalated.get(number)
        if label is None:
            return _result(
                False, "nothing escalated — see hub.log", key, fresh, read_at
            )
        labels = [
            label if name == PR_CREATED_LABEL else name for name in fresh["labels"]
        ]
        replacement = cast(IssueData, {**fresh, "labels": labels})
        return _result(True, f"#{number} → {label}", key, replacement, read_at)

    return run


def _make(target: _Target, order: int) -> Action:
    """Return the row action of ``target``."""
    return Action(
        id=target.action_id,
        label=target.label,
        order=order,
        scope="row",
        applies=_applies(target),
        run=_run(target),
        confirm=_confirm(target),
        busy_label="handing over…",
        long_running=True,
    )


HAND_TO_BOT_CONFLICT = _make(_CONFLICT, 74)
HAND_TO_BOT_CI = _make(_CI, 75)
START_REVIEW_FOLLOW_UP = _make(_REVIEW, 76)
