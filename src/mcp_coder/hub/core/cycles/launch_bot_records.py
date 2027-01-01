"""Dispatch records of the ``launch_bot`` cycle.

Every collected ``DispatchRecord`` becomes one log line on ``mcp_coder.hub.bot``
and, when its label swap resolves, a replacement issue mirroring the
coordinator's cache patch.
"""

from __future__ import annotations

import logging
from datetime import datetime

from mcp_coder.config.workflow_mapping import WORKFLOW_MAPPING
from mcp_coder.mcp_workspace_github import IssueData
from mcp_coder.workflow_utils.issue_helpers import swap_label
from mcp_coder.workflows.coordinator.core import DispatchResult
from mcp_coder.workflows.coordinator.cycle import DispatchRecord

from ..model import Fact, IssueKey
from .base import CycleContext
from .bot_summary import LOGGER_NAME

logger = logging.getLogger(LOGGER_NAME)


def _log_record(record: DispatchRecord) -> None:
    """Log one line on ``mcp_coder.hub.bot``: ``<repo>#<n> <kind>[: reason]``.

    Park lines and ``started`` are INFO; any other dispatch result is WARNING.
    """
    if record.kind == "park":
        logger.info("%s#%d parked: %s", record.repo, record.issue, record.new_label)
        return
    result = record.result
    kind = result.value if result is not None else record.kind
    level = logging.INFO if result is DispatchResult.STARTED else logging.WARNING
    workflow = WORKFLOW_MAPPING[record.old_label]["workflow"]
    logger.log(level, "%s#%d %s: %s", record.repo, record.issue, kind, workflow)


def _fetched_at(record: DispatchRecord, ctx: CycleContext) -> datetime | None:
    """Return the snapshot's read time of the record's repo; never ``now``.

    The next ``issue_cache`` poll must win the newer-read merge.
    """
    ref = ctx.registry.by_full_name(record.repo)
    state = ctx.snapshot.repos.get(ref.name) if ref is not None else None
    return state.last_fetched if state is not None else None


def _apply_records(
    records: list[DispatchRecord], ctx: CycleContext
) -> dict[IssueKey, Fact[IssueData]]:
    """Log every record; return the replacement issues (cache patches mirrored).

    Records apply in order, each on the issue as left by the previous ones.
    ``STARTED_LABEL_NOT_UPDATED`` gets no replacement (the label update did
    not succeed), and so does an issue without the record's old label: a
    stale snapshot must not end up with two status labels.

    Returns:
        Replacement issue facts keyed by the registry's issue key.
    """
    current: dict[IssueKey, IssueData] = {}
    out: dict[IssueKey, Fact[IssueData]] = {}
    for record in records:
        key = ctx.registry.canonical_key(record.repo, record.issue)
        issue: IssueData | None = None
        if key is not None:
            issue = current[key] if key in current else ctx.snapshot.issues.get(key)
        _log_record(record)
        if (
            key is None
            or issue is None
            or record.old_label not in issue["labels"]
            or record.result is DispatchResult.STARTED_LABEL_NOT_UPDATED
        ):
            continue
        current[key] = swap_label(issue, record.old_label, record.new_label)
        out[key] = Fact(current[key], _fetched_at(record, ctx))
    return out
