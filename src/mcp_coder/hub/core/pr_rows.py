"""Rows of the open PRs that have no issue row, built from the ``OPEN_PRS`` fact.

Each ``PrRowData`` of a shown repo becomes a finished, non-context
``RowView`` with ``kind="pr"``. The local-favourite selector is added from
the current settings on every build, so toggling a favourite shows without a
``pr_health`` poll; a row left without any selector is dropped.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Mapping

from .assess.attention import (
    automated_problems,
    review_problems,
    untrusted_reasons,
)
from .assess.next_action import TURN_CELL, TURN_ME, TURN_OTHERS
from .assess.pr_cell import (
    DRAFT_FLAG,
    PR_CELL,
    PR_NO_LAUNCH,
    PR_SAME_REPO,
    PrCell,
    health_flags,
    health_notes,
    merge_ready,
)
from .assess.status import ASSIGNEES, assignee_names, assignment_of
from .favourite_entries import local_favourite_keys
from .memory import RowMemory
from .model import AssessContext, Attention, CellKey, CellMap, RowView
from .repos import RepoRef
from .rows.favourites import LOCAL_FAVOURITES
from .sources.pr_health import OpenPrs, PrRowData

__all__ = [
    "FOR_ISSUES",
    "PR_AUTHOR",
    "PR_NEXT_ACTIONS",
    "PR_ROW_RED_REASON",
    "WAITING_RANK",
    "build_pr_rows",
    "pr_next_action",
    "pr_turn",
]

PR_AUTHOR: CellKey[str] = CellKey("pr_author")
"""The PR author's login; ``me`` for the current user, ``""`` when unknown."""

FOR_ISSUES: CellKey[tuple[int, ...]] = CellKey("for_issues")
"""Cached issues of the same repo that the PR's branch or closing refs name."""

PR_ROW_RED_REASON = "no issue, so no bot fixes it"
"""Why a PR row without an issue is red: no coordinator acts on it."""

PR_NEXT_ACTIONS = ("resolve conflict", "fix CI", "merge", "review", "waiting for")
"""Next Action texts of PR rows in precedence order (``waiting for`` + ``@author``)."""

WAITING_RANK = 4
"""Rank ``pr_next_action`` returns for ``waiting for @author``."""


def _is_me(login: str | None, me: str | None) -> bool:
    """Return whether ``login`` is the current user (casefolded); unknown = no."""
    return bool(login and me and login.casefold() == me.casefold())


def pr_next_action(data: PrRowData, me: str | None) -> tuple[int, str]:
    """Return ``(rank, text)`` of the first matching Next Action of a PR row.

    Merge conflict, failing CI, merge-ready, review (author is not me and the
    PR is not approved), else waiting for the author (``waiting for author``
    when the PR has none, e.g. a deleted account).
    """
    health = data.health
    if health is not None and health.merge_conflict:
        return 0, PR_NEXT_ACTIONS[0]
    if health is not None and health.ci_failed:
        return 1, PR_NEXT_ACTIONS[1]
    if health is not None and merge_ready(health, held=False):
        return 2, PR_NEXT_ACTIONS[2]
    approved = health is not None and health.approved is True
    if not _is_me(data.author, me) and not approved:
        return 3, PR_NEXT_ACTIONS[3]
    waited_on = f"@{data.author}" if data.author else "author"
    return WAITING_RANK, f"{PR_NEXT_ACTIONS[4]} {waited_on}"


def pr_turn(data: PrRowData, rank: int, me: str | None) -> str:
    """Return the Turn glyph of a PR row from its Next Action ``rank``.

    👤 when I am the author or a requested reviewer (casefolded), 👥 while
    waiting for someone else (``WAITING_RANK``), else ``""``.
    """
    if _is_me(data.author, me) or any(
        _is_me(reviewer, me) for reviewer in data.requested_reviewers
    ):
        return TURN_ME
    if rank == WAITING_RANK:
        return TURN_OTHERS
    return ""


def _pr_cell(data: PrRowData, memory: RowMemory | None) -> PrCell:
    """Return the PR cell; health flags, merge-ready and notes only with a health.

    The draft flag and merge-ready always follow ``data.draft`` (the PR list,
    fetched every poll), like ``PrCell.draft``: a health served from memory
    may hold an older draft state. The age note comes from
    ``memory.pr_unchanged_since``.
    """
    if data.health is None:
        return PrCell(
            number=data.key[1],
            url=data.url,
            branch=data.head_branch,
            draft=data.draft,
            flags=(DRAFT_FLAG,) if data.draft else (),
        )
    health = dataclasses.replace(data.health, draft=data.draft)
    return PrCell(
        number=data.key[1],
        url=data.url,
        branch=data.head_branch,
        head_sha=health.head_sha,
        base_branch=health.base_branch,
        draft=data.draft,
        flags=tuple(health_flags(health)),
        merge_ready=merge_ready(health, held=False),
        mergeable_state=health.mergeable_state,
        ci_run_url=health.ci_run_url,
        notes=health_notes(
            health, memory.pr_unchanged_since if memory is not None else None
        ),
    )


def _attention(data: PrRowData) -> tuple[Attention, tuple[str, ...]]:
    """Return a PR row's attention and its reasons.

    Dark red for an untrusted author or feedback; red for every problem a
    human must fix (merge conflict, failing CI, final code-scanning alerts,
    trusted review feedback), since no bot acts on a PR without an issue.
    Behind base gives no tint; drafts follow the same rules.
    """
    health = data.health
    if health is None:
        return Attention.NONE, ()
    reasons = list(untrusted_reasons(health))
    level = Attention.DARK_RED if reasons else Attention.NONE
    if problems := automated_problems(health) + review_problems(health):
        reasons.append(
            f"PR #{health.pr_number}: {', '.join(problems)} — {PR_ROW_RED_REASON}"
        )
        level = max(level, Attention.RED)
    return level, tuple(reasons)


def _row(
    data: PrRowData,
    ref: RepoRef,
    ctx: AssessContext,
    selected_by: tuple[str, ...],
    stale: frozenset[str],
) -> RowView:
    """Return the finished row of one PR."""
    rank, next_action = pr_next_action(data, ctx.me)
    attention, reasons = _attention(data)
    author = "me" if _is_me(data.author, ctx.me) else (data.author or "")
    memory = ctx.memory.get(data.key)
    values: dict[str, object] = {
        PR_CELL.name: _pr_cell(data, memory),
        ASSIGNEES.name: assignee_names(list(data.assignees), ctx.me),
        PR_AUTHOR.name: author,
        FOR_ISSUES.name: data.for_issues,
        PR_SAME_REPO.name: data.same_repo,
        PR_NO_LAUNCH.name: ctx.options.no_launch,
    }
    if turn := pr_turn(data, rank, ctx.me):
        values[TURN_CELL.name] = turn
    cells = CellMap(values)
    return RowView(
        key=data.key,
        repo_name=ref.name,
        title=data.title,
        url=data.url,
        selected_by=selected_by,
        context=False,
        status=None,
        category=None,
        assignment=assignment_of(list(data.assignees), ctx.me),
        attention=attention,
        attention_reasons=reasons,
        held=False,
        hold_reasons=(),
        next_action=next_action,
        why=(f"PR health: {data.error}",) if data.error else (),
        cells=cells,
        priority=(rank, data.key[1]),
        stale=stale,
        next_to_pick=False,
        dimmed=False,
        busy=memory.busy if memory is not None else None,
        kind="pr",
    )


def build_pr_rows(
    part: OpenPrs | None,
    ctx: AssessContext,
    shown: Mapping[str, RepoRef],
    stale: frozenset[str] = frozenset(),
) -> list[RowView]:
    """Return the PR rows of the shown repos, ordered by Next Action rank, then number.

    Args:
        part: The ``OPEN_PRS`` fact's value; ``None`` gives no rows.
        ctx: The publish's context; its settings decide the local favourites.
        shown: Shown repos keyed by casefolded full name.
        stale: Stale part names every row carries.

    Returns:
        One row per PR of a shown repo that the setting or a local favourite
        picks.
    """
    if part is None:
        return []
    favourites = local_favourite_keys(ctx.settings, ctx.repos)
    rows: list[RowView] = []
    for data in part.rows:
        ref = shown.get(data.key[0].casefold())
        if ref is None:
            continue
        local = (LOCAL_FAVOURITES,) if data.key in favourites else ()
        selected_by = data.selected_by + local
        if not selected_by:
            continue
        rows.append(_row(data, ref, ctx, selected_by, stale))
    return sorted(rows, key=lambda row: row.priority)
