"""Pure planner of the interactive reconciler: per-issue operations and back-off.

``plan_ops`` turns the published ``STATUS_ROWS`` into ``cleanup`` / ``restart``
/ ``launch`` operations; ``next_backoff`` computes the per-issue exponential
back-off after a failed operation; ``timer_op_failed`` decides whether a timer
run's retry of an operation failed. No Qt, no IO.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Literal, NamedTuple

from mcp_coder.mcp_workspace_github import IssueData
from mcp_coder.workflow_utils.issue_helpers import get_issue_status
from mcp_coder.workflows.vscodeclaude.cleanup import DELETE_FAILED_REASON
from mcp_coder.workflows.vscodeclaude.types import (
    LaunchOutcome,
    SessionAction,
    StatusRow,
    VSCodeClaudeSession,
)

from ..model import IssueKey
from ..repos import RepoRegistry

OpKind = Literal["cleanup", "restart", "launch"]

BACKOFF_BASE = timedelta(minutes=1)
BACKOFF_MAX = timedelta(minutes=30)
_MAX_EXPONENT = (BACKOFF_MAX // BACKOFF_BASE).bit_length()
"""Smallest exponent whose delay reaches ``BACKOFF_MAX``."""

_SESSION_OPS: dict[object, OpKind] = {
    SessionAction.DELETE: "cleanup",
    SessionAction.REMOVE_MISSING: "cleanup",
    SessionAction.RESTART: "restart",
}
_LAUNCH_KINDS = frozenset({"create", "create_untrusted"})
_STAGE = re.compile(r"status-(\d+)")


class Op(NamedTuple):
    """One per-issue operation of a requested run."""

    kind: OpKind
    key: IssueKey  # canonical (registry) key
    folder: str | None  # session folder; None for launch


@dataclass(frozen=True)
class Backoff:
    """Consecutive failures of an issue's operations and when to retry."""

    failures: int
    retry_at: datetime


def _stage(issue: IssueData) -> int:
    """Return the numeric prefix of the issue's status label; 0 without one."""
    match = _STAGE.match(get_issue_status(issue))
    return int(match.group(1)) if match else 0


def plan_ops(  # pylint: disable=too-many-arguments,too-many-positional-arguments
    rows: Sequence[StatusRow],
    issues: Mapping[IssueKey, IssueData],
    repo_order: Mapping[str, int],
    canonical: Callable[[str, int], IssueKey | None],
    backoff: Mapping[IssueKey, Backoff],
    now: datetime,
) -> list[Op]:
    """Return the operations the status rows call for, in execution order.

    Args:
        rows: The ``STATUS_ROWS`` of the published snapshot.
        issues: Cached issues by canonical key; a launch needs its issue.
        repo_order: Casefolded full name -> config order, covered repos only.
        canonical: Maps a row's ``(repo, number)`` to the registry key.
        backoff: Per-issue back-off; a key with ``retry_at > now`` is skipped.
        now: Current time.

    Returns:
        Cleanups (they free slots), then restarts, both in row order, then
        launches by repo order and later stage first. A key with any session
        row is never launched.
    """
    with_session = {
        canonical(row.repo_full_name, row.number)
        for row in rows
        if row.folder is not None
    }
    cleanups: list[Op] = []
    restarts: list[Op] = []
    launches: list[tuple[int, int, Op]] = []
    for row in rows:
        order = repo_order.get(row.repo_full_name.casefold())
        key = canonical(row.repo_full_name, row.number)
        if order is None or key is None:
            continue
        held = backoff.get(key)
        if held is not None and held.retry_at > now:
            continue
        if row.folder is not None:
            kind = _SESSION_OPS.get(row.kind)
            if kind == "cleanup":
                cleanups.append(Op(kind, key, row.folder))
            elif kind == "restart":
                restarts.append(Op(kind, key, row.folder))
        elif row.kind in _LAUNCH_KINDS and key not in with_session:
            issue = issues.get(key)
            if issue is not None:
                launches.append((order, -_stage(issue), Op("launch", key, None)))
    launches.sort(key=lambda item: (item[0], item[1]))
    return cleanups + restarts + [op for _, _, op in launches]


def next_backoff(prev: Backoff | None, now: datetime) -> Backoff:
    """Return the back-off after one more failure.

    Returns:
        ``failures`` one higher than ``prev`` (1 without one), retrying after
        ``BACKOFF_BASE * 2 ** (failures - 1)``, at most ``BACKOFF_MAX``.
    """
    failures = 1 if prev is None else prev.failures + 1
    exponent = min(failures - 1, _MAX_EXPONENT)  # no timedelta overflow
    delay = min(BACKOFF_BASE * 2**exponent, BACKOFF_MAX)
    return Backoff(failures, now + delay)


def find_session(
    store: Sequence[VSCodeClaudeSession], folder: str | None
) -> VSCodeClaudeSession | None:
    """Return the stored session of ``folder`` (paths compared as given or normalised)."""
    if folder is None:
        return None
    wanted = str(Path(folder))
    for session in store:
        if session["folder"] == folder or str(Path(session["folder"])) == wanted:
            return session
    return None


def has_session(store: Sequence[VSCodeClaudeSession], key: IssueKey) -> bool:
    """Tell whether the store has any session of ``key``.

    Returns:
        True when a session has the key's number and its repo, compared
        casefolded.
    """
    repo = key[0].casefold()
    return any(
        s["repo"].casefold() == repo and s["issue_number"] == key[1] for s in store
    )


def timer_op_failed(  # pylint: disable=too-many-arguments,too-many-positional-arguments
    op: Op,
    outcomes: Sequence[LaunchOutcome],
    restart_skips: Mapping[str, str],
    store: Sequence[VSCodeClaudeSession],
    at_capacity: frozenset[str],
    registry: RepoRegistry,
) -> bool:
    """Tell whether a timer run tried ``op`` and it failed.

    A restart failed when ``restart_closed_sessions`` tried and skipped its
    folder; a cleanup when its delete failed; a launch when it did not start
    although the issue had no session and its repo a free slot (as a
    requested run's ``_start``). A decision the run held (SKIP, HOLD, grace)
    is no failure.

    Args:
        op: The retried operation (planned from the snapshot).
        outcomes: The run's outcomes; a success was already handled.
        restart_skips: ``folder -> reason`` of the run's restart skips.
        store: The sessions before the run.
        at_capacity: Casefolded full names of the repos at capacity.
        registry: Maps an outcome to its canonical key.

    Returns:
        True when the operation was tried and failed.
    """
    if op.kind == "restart":
        wanted = str(Path(op.folder or ""))
        return op.folder is not None and any(
            str(Path(folder)) == wanted for folder in restart_skips
        )
    if op.kind == "cleanup":
        return any(
            o.issue is not None
            and o.kind == "skipped"
            and o.reason == DELETE_FAILED_REASON
            and registry.canonical_key(o.repo, o.issue) == op.key
            for o in outcomes
        )
    return op.key[0].casefold() not in at_capacity and not has_session(store, op.key)


_SUCCESS_KINDS = frozenset({"started", "restarted", "deleted", "removed_missing"})
"""Outcome kinds that clear an issue's back-off after a timer-run retry."""

_CAPACITY_REASON = "at capacity"
"""Prefix of the reason of a repo-level capacity ``skipped`` outcome."""


def settle_timer_backoff(  # pylint: disable=too-many-arguments,too-many-positional-arguments
    backoff: dict[IssueKey, Backoff],
    retried: Mapping[IssueKey, Op],
    outcomes: Sequence[LaunchOutcome],
    restart_skips: Mapping[str, str],
    store: Sequence[VSCodeClaudeSession],
    registry: RepoRegistry,
    now: datetime,
) -> None:
    """Update the back-off of the keys expired at ``now`` from a timer run.

    A retried key with a success outcome is cleared; one whose operation
    the run tried and that failed (``timer_op_failed``) is renewed; any
    other retried key keeps its entry, as a requested run's ``skipped``
    operation does. An expired key the run did not retry (no longer
    planned) is dropped, so it stops waking the cycle.
    """
    succeeded = {
        registry.canonical_key(o.repo, o.issue)
        for o in outcomes
        if o.issue is not None and o.kind in _SUCCESS_KINDS
    }
    at_capacity = frozenset(
        o.repo.casefold()
        for o in outcomes
        if o.issue is None
        and o.kind == "skipped"
        and o.reason.startswith(_CAPACITY_REASON)
    )
    expired = [key for key, b in backoff.items() if b.retry_at <= now]
    for key in expired:
        op = retried.get(key)
        if op is None or key in succeeded:
            del backoff[key]
        elif timer_op_failed(op, outcomes, restart_skips, store, at_capacity, registry):
            backoff[key] = next_backoff(backoff[key], now)
