"""Dispatch records of the ``launch_bot`` cycle.

Every collected ``DispatchRecord`` becomes one log line on ``mcp_coder.hub.bot``
and, when its label swap resolves, a replacement issue mirroring the
coordinator's cache patch.
"""

from __future__ import annotations

import copy
import logging
from collections.abc import Sequence
from datetime import datetime

from mcp_coder.config.label_config import Promotion, load_label_catalogue
from mcp_coder.config.workflow_mapping import WORKFLOW_MAPPING
from mcp_coder.mcp_workspace_github import IssueData
from mcp_coder.workflows.coordinator.core import DispatchResult
from mcp_coder.workflows.coordinator.cycle import DispatchRecord

from ..model import Fact, IssueKey
from .base import CycleContext
from .bot_summary import LOGGER_NAME

logger = logging.getLogger(LOGGER_NAME)

LabelPair = tuple[str, str]  # (old label, new label)


def _label_pair(
    record: DispatchRecord, issue: IssueData, promotions: Sequence[Promotion]
) -> LabelPair | None:
    """Return the label swap the coordinator applied for ``record``.

    dispatch: the issue's ``WORKFLOW_MAPPING`` label -> its ``next_label``;
    park: the ``promotes_to`` label on the issue -> its ``promotes_to_when_blocked``.

    Returns:
        ``(old, new)``, or None when the issue carries no matching label.
    """
    labels = issue["labels"]
    if record.kind == "park":
        for _current, target, blocked in promotions:
            if blocked and target in labels:
                return (target, blocked)
        return None
    for label in labels:
        if label in WORKFLOW_MAPPING:
            return (label, WORKFLOW_MAPPING[label]["next_label"])
    return None


def _swap(issue: IssueData, old: str, new: str) -> IssueData:
    """Return a copy of ``issue`` with ``old`` replaced by ``new``.

    The input dict and its labels list are never mutated: they are shared with
    the snapshot.
    """
    swapped = copy.copy(issue)
    labels = [label for label in issue["labels"] if label != old]
    swapped["labels"] = labels if new in labels else [*labels, new]
    return swapped


def _log_record(record: DispatchRecord, pair: LabelPair | None) -> None:
    """Log one line on ``mcp_coder.hub.bot``: ``<repo>#<n> <kind>[: reason]``.

    Park lines and ``started`` are INFO; any other dispatch result is WARNING.
    """
    if record.kind == "park":
        if pair is None:
            logger.info("%s#%d parked", record.repo, record.issue)
        else:
            logger.info("%s#%d parked: %s", record.repo, record.issue, pair[1])
        return
    result = record.result
    kind = result.value if result is not None else record.kind
    level = logging.INFO if result is DispatchResult.STARTED else logging.WARNING
    if pair is None:
        logger.log(level, "%s#%d %s", record.repo, record.issue, kind)
    else:
        workflow = WORKFLOW_MAPPING[pair[0]]["workflow"]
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
    not succeed).
    The promotions are read only when a park record exists.

    Returns:
        Replacement issue facts keyed by the registry's issue key.

    Raises:
        ValueError: The bundled labels file breaks a rule (park records only).
    """  # noqa: DOC502 - raised by load_label_catalogue
    promotions: tuple[Promotion, ...] = ()
    if any(record.kind == "park" for record in records):
        promotions = load_label_catalogue().promotions()
    current: dict[IssueKey, IssueData] = {}
    out: dict[IssueKey, Fact[IssueData]] = {}
    for record in records:
        key = ctx.registry.canonical_key(record.repo, record.issue)
        issue: IssueData | None = None
        if key is not None:
            issue = current[key] if key in current else ctx.snapshot.issues.get(key)
        pair = _label_pair(record, issue, promotions) if issue is not None else None
        _log_record(record, pair)
        if (
            key is None
            or issue is None
            or pair is None
            or record.result is DispatchResult.STARTED_LABEL_NOT_UPDATED
        ):
            continue
        current[key] = _swap(issue, *pair)
        out[key] = Fact(current[key], _fetched_at(record, ctx))
    return out
