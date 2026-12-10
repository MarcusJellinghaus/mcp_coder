"""Pure planner of the interactive reconciler: per-issue operations and back-off.

``plan_ops`` turns the published ``STATUS_ROWS`` into ``cleanup`` / ``restart``
/ ``launch`` operations; ``next_backoff`` computes the per-issue exponential
back-off after a failed operation. No Qt, no IO.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal, NamedTuple

from mcp_coder.mcp_workspace_github import IssueData
from mcp_coder.workflow_utils.issue_helpers import get_issue_status
from mcp_coder.workflows.vscodeclaude.types import SessionAction, StatusRow

from ..model import IssueKey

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
