"""Row action ``merge``: squash-merge a green, mergeable PR (F9).

``applies`` reads the row only (status, ``PR_CELL``, staleness, hold,
``SESSION_CELL.no_launch``); the repo's ``auto_merge`` is not read. ``run``
calls the bot's checkout-free merge chain with the PR's verified head SHA, so
the same head SHA guard and code-scanning alert gate apply. Only ``merged`` /
``merge_failed`` write a label (and, for ``merge_failed``, a comment); every
not-merged outcome is ``ok=False`` with a fixed reason text the status bar
shows.

``merge_pr`` (``MERGE_PR``) merges a PR row without an issue through the same
chain: menu only, same-repo PRs only, and it writes no label, no comment and no
issue fact. It forces a ``pr_health`` refresh of the row key, so a merged PR
row goes away.
"""

from __future__ import annotations

import dataclasses
import logging
from collections.abc import Mapping
from datetime import UTC
from types import MappingProxyType
from typing import cast

from mcp_coder.config.label_config import (
    build_label_lookups,
    get_labels_config_path,
    load_labels_config,
)
from mcp_coder.mcp_workspace_github import (
    IssueData,
    RepoIdentifier,
    update_issue_labels_in_cache,
)
from mcp_coder.workflow_steps.merge import MergeOutcome, run_auto_merge
from mcp_coder.workflow_steps.merge_finish import finish_merge_outcome

from ..assess.interactive_session import SESSION_CELL
from ..assess.pr_cell import PR_CELL, PR_NO_LAUNCH, PR_SAME_REPO
from ..model import Fact, HubSnapshot, IssueKey, RepoName, RowView
from ..rate_budget import utc_now
from ..results import ActionResult
from ..sources.pr_health import SOURCE_NAME
from .base import Action, ActionContext

logger = logging.getLogger(__name__)

_MERGEABLE_STATUSES = frozenset({"pr_created", "merge_failed"})
"""Statuses (internal ids) whose row may offer Merge."""

_WRITTEN_LABELS = frozenset({"merged", "merge_failed"})
"""Outcomes whose label (and comment) the finish core writes."""

_REFRESH_PR_HEALTH: Mapping[str, bool] = MappingProxyType({SOURCE_NAME: False})
"""Refresh the PR health at once after any merge attempt that called GitHub."""

_REASON_TEXT: Mapping[str, str] = MappingProxyType(
    {
        "pr_changed": "PR changed — not merged",
        "alerts_open": "open code-scanning alert — not merged",
        "alert_check_failed": "code-scanning alert check failed — not merged",
        "dirty": "PR has merge conflicts — not merged",
        "behind": "PR is behind its base — not merged",
    }
)


def _applies(row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot) -> bool:
    """Return whether the row's PR is green, mergeable and may be merged now."""
    del repo, snapshot
    if row is None or row.status is None:
        return False
    if row.status.internal_id not in _MERGEABLE_STATUSES:
        return False
    cell = row.cells.get(PR_CELL)
    if (
        cell is None
        or not cell.merge_ready
        or cell.number is None
        or not cell.branch
        or not cell.head_sha
    ):
        return False
    if SOURCE_NAME in row.stale or row.held:
        return False
    session = row.cells.get(SESSION_CELL)
    return session is not None and not session.no_launch


def _confirm(row: RowView | None) -> str | None:
    """Return the confirm text naming the PR and its base branch.

    Returns:
        ``"Squash-merge PR #N into <base>?"``; ``None`` without a PR cell.
    """
    cell = row.cells.get(PR_CELL) if row is not None else None
    if cell is None:
        return None
    return (
        f"Squash-merge PR #{cell.number} into {cell.base_branch or 'its base branch'}?"
    )


def _message(outcome: MergeOutcome) -> str:
    """Return the status-bar text of a not-merged outcome."""
    reason = outcome.reason
    if reason == "rate_limited":
        reset = outcome.rate_limit_reset
        if reset is None:
            return "GitHub rate limit, reset unknown — not merged"
        utc = reset.replace(tzinfo=UTC) if reset.tzinfo is None else reset
        return (
            f"GitHub rate limit, resets at {utc.astimezone(UTC):%H:%M} UTC — not merged"
        )
    if reason is not None and reason in _REASON_TEXT:
        return _REASON_TEXT[reason]
    error = dict(outcome.comment_fields).get("Error")
    return f"merge failed: {error or 'see log'}"


def _force_repo_prs(
    ctx: ActionContext, repo_full_name: str
) -> Mapping[str, frozenset[IssueKey]]:
    """Return the pr_health force marks for the repo's active issue rows with a PR.

    A merge moves the base tip, so every other PR of the repo may now conflict;
    forcing the keys makes the next ``pr_health`` run re-read them instead of
    serving not-yet-due entries from memory.
    """
    repo = repo_full_name.casefold()
    keys = frozenset(
        row.key
        for row in ctx.snapshot.scope_rows
        if row.kind == "issue"
        and "active" in row.selected_by
        and row.key[0].casefold() == repo
        and (cell := row.cells.get(PR_CELL)) is not None
        and cell.number is not None
    )
    return {SOURCE_NAME: keys} if keys else {}


def _label_names() -> dict[str, str]:
    """Return the workflow label names by internal id (bundled ``labels.json``)."""
    lookups = build_label_lookups(load_labels_config(get_labels_config_path()))
    return lookups["id_to_name"]


def _run(  # pylint: disable=too-many-locals
    ctx: ActionContext, row: RowView | None
) -> ActionResult:
    """Merge the row's PR at its verified head SHA; write the final label.

    Returns:
        ``ok=True`` once the PR is merged, with a replacement issue and a
        ``refreshed_at`` memory update when the label was written; otherwise
        ``ok=False`` with the reason. A failed final label write is ``ok=False``
        even after a merge. Every path that called GitHub asks for a
        ``pr_health`` refresh; a merged PR also forces a ``pr_health``
        re-check of the repo's active issue rows with a PR.
    """
    if ctx.options.no_launch:
        return ActionResult(ok=False, message="merge disabled (--no-launch)")
    cell = row.cells.get(PR_CELL) if row is not None else None
    ref = ctx.registry.by_full_name(row.key[0]) if row is not None else None
    issue = ctx.snapshot.issues.get(row.key) if row is not None else None
    if (
        row is None
        or row.status is None
        or cell is None
        or cell.number is None
        or cell.branch is None
        or cell.head_sha is None
        or ref is None
        or issue is None
        or not _applies(row, None, ctx.snapshot)
    ):
        return ActionResult(ok=False, message="nothing to merge")
    key = row.key
    names = _label_names()
    candidates = {names[i]: i for i in _MERGEABLE_STATUSES if i in names}
    old = next((label for label in issue["labels"] if label in candidates), None)
    from_label_id = candidates[old] if old is not None else row.status.internal_id
    written = False
    try:
        outcome = run_auto_merge(ref.repo_url, cell.branch, verified_sha=cell.head_sha)
        if outcome.label_id in _WRITTEN_LABELS:
            _, written = finish_merge_outcome(
                ref.repo_url,
                outcome,
                from_label_id=from_label_id,
                issue_number=key[1],
                update_issue_labels=ref.update_issue_labels,
                post_issue_comments=ref.post_issue_comments,
            )
    except Exception as exc:  # pylint: disable=broad-exception-caught
        logger.warning(
            "Hub merge: issue #%d PR #%d at %s failed: %s",
            key[1],
            cell.number,
            cell.head_sha,
            exc,
        )
        return ActionResult(
            ok=False, message=f"merge error: {exc}", refresh=_REFRESH_PR_HEALTH
        )
    logger.info(
        "Hub merge: issue #%d PR #%d at %s → %s (%s)",
        key[1],
        cell.number,
        cell.head_sha,
        outcome.label_id,
        outcome.reason,
    )
    merged = outcome.label_id == "merged"
    message = f"merged PR #{cell.number}" if merged else _message(outcome)
    force = _force_repo_prs(ctx, key[0]) if merged else {}
    if outcome.label_id in _WRITTEN_LABELS and ref.update_issue_labels and not written:
        return ActionResult(
            ok=False,
            message=f"{message} — label update failed",
            refresh=_REFRESH_PR_HEALTH,
            force=force,
        )
    if not written:
        return ActionResult(
            ok=merged, message=message, refresh=_REFRESH_PR_HEALTH, force=force
        )
    new = names[outcome.label_id]
    # No status label in the snapshot: swap from the label the write started
    # from; the cache patch adds ``new`` even when that label is absent.
    cache_old = old if old is not None else names.get(from_label_id, "")
    update_issue_labels_in_cache(
        RepoIdentifier.from_full_name(ref.full_name), key[1], cache_old, new
    )
    read_at = utc_now()
    labels = [new if label == old else label for label in issue["labels"]]
    if new not in labels:
        labels.append(new)
    replacement = cast(IssueData, {**issue, "labels": labels})
    return ActionResult(
        ok=merged,
        message=message,
        refresh=_REFRESH_PR_HEALTH,
        force=force,
        issues={key: Fact(replacement, read_at)},
        memory={key: lambda m: dataclasses.replace(m, refreshed_at=read_at)},
    )


def _applies_pr(
    row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot
) -> bool:
    """Return whether the PR row's same-repo PR is merge-ready and may be merged now."""
    del repo, snapshot
    if row is None or row.kind != "pr":
        return False
    cell = row.cells.get(PR_CELL)
    if (
        cell is None
        or not cell.merge_ready
        or cell.draft
        or cell.number is None
        or not cell.branch
        or not cell.head_sha
    ):
        return False
    if SOURCE_NAME in row.stale:
        return False
    return row.cells.get(PR_SAME_REPO) is True and row.cells.get(PR_NO_LAUNCH) is False


def _run_pr(ctx: ActionContext, row: RowView | None) -> ActionResult:
    """Merge the PR row's PR at its verified head SHA; no label, comment or issue.

    Returns:
        ``ok=True`` once the PR is merged, otherwise ``ok=False`` with the
        reason. Every path that called GitHub forces a ``pr_health`` refresh
        of the row key.
    """
    if ctx.options.no_launch:
        return ActionResult(ok=False, message="merge disabled (--no-launch)")
    cell = row.cells.get(PR_CELL) if row is not None else None
    ref = ctx.registry.by_full_name(row.key[0]) if row is not None else None
    if (
        row is None
        or cell is None
        or cell.branch is None
        or cell.head_sha is None
        or ref is None
        or not _applies_pr(row, None, ctx.snapshot)
    ):
        return ActionResult(ok=False, message="nothing to merge")
    force = {SOURCE_NAME: frozenset({row.key})}
    try:
        outcome = run_auto_merge(ref.repo_url, cell.branch, verified_sha=cell.head_sha)
    except Exception as exc:  # pylint: disable=broad-exception-caught
        logger.warning(
            "Hub merge: PR #%d of %s at %s failed: %s",
            row.key[1],
            row.key[0],
            cell.head_sha,
            exc,
        )
        return ActionResult(
            ok=False,
            message=f"merge error: {exc}",
            refresh=_REFRESH_PR_HEALTH,
            force=force,
        )
    logger.info(
        "Hub merge: PR #%d of %s at %s → %s (%s)",
        row.key[1],
        row.key[0],
        cell.head_sha,
        outcome.label_id,
        outcome.reason,
    )
    merged = outcome.label_id == "merged"
    return ActionResult(
        ok=merged,
        message=f"merged PR #{row.key[1]}" if merged else _message(outcome),
        refresh=_REFRESH_PR_HEALTH,
        force=force,
    )


MERGE = Action(
    id="merge",
    label="Merge",
    order=70,
    scope="row",
    applies=_applies,
    run=_run,
    inline=True,
    confirm=_confirm,
    busy_label="merging…",
    long_running=True,
)

MERGE_PR = Action(
    id="merge_pr",
    label="Merge",
    order=71,
    scope="row",
    applies=_applies_pr,
    run=_run_pr,
    inline=False,
    confirm=_confirm,
    busy_label="merging…",
    long_running=True,
)
