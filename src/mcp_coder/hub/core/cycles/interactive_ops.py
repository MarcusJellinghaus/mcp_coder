"""Per-operation helpers of the interactive_launch cycle's requested run."""

from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from mcp_coder.mcp_workspace_github import IssueData
from mcp_coder.workflows.vscodeclaude.assessment import (
    build_assessments,
    occupied_count,
)
from mcp_coder.workflows.vscodeclaude.detection import launch_grace_end
from mcp_coder.workflows.vscodeclaude.eligible_launch import process_eligible_issues
from mcp_coder.workflows.vscodeclaude.session_restart import restart_closed_sessions
from mcp_coder.workflows.vscodeclaude.types import (
    LaunchOutcome,
    SessionAssessment,
    VSCodeClaudeConfig,
    VSCodeClaudeSession,
    record_outcome,
)

from ..detection_lock import DETECTION_LOCK
from ..repos import RepoRef
from .base import CycleContext
from .interactive_plan import Op, has_session

NOT_STARTED_REASON = "session not started — see hub.log"

OpResult = Literal["done", "failed", "skipped", "capacity"]
"""How one operation of a requested run ended.

``done``: it acted; ``failed``: it tried and did not act (backs the issue
off); ``skipped``: nothing to do any more; ``capacity``: no free slot.
"""


@dataclass
class _Batch:
    """Running state of a requested run's operations."""

    occupied: int
    acted: bool = False


def _restart(
    session: VSCodeClaudeSession,
    assessment: SessionAssessment,
    cache: dict[str, dict[int, IssueData]],
    outcomes: list[LaunchOutcome],
) -> OpResult:
    """Restart one session; a session not restarted records its skip reason.

    Returns:
        ``"done"`` when it restarted, else ``"failed"``.
    """
    restarted: list[VSCodeClaudeSession] = []
    reasons: dict[str, str] = {}
    restart_closed_sessions(
        {session["folder"]: assessment},
        dict(cache),  # restart replaces top-level entries
        restarted=restarted,
        outcomes=outcomes,
        skip_reasons=reasons,
    )
    if restarted:
        return "done"
    record_outcome(
        outcomes,
        session["repo"],
        session["issue_number"],
        "skipped",
        reasons.get(session["folder"], "not restarted"),
    )
    return "failed"


def _start(
    ref: RepoRef,
    issue: IssueData,
    config: VSCodeClaudeConfig,
    occupied: int,
    outcomes: list[LaunchOutcome],
) -> OpResult:
    """Start one issue's session through G2's per-issue launch path.

    Returns:
        ``"done"`` when a session started, else ``"failed"`` (with a
        ``skipped`` outcome).
    """
    started: list[LaunchOutcome] = []
    try:
        process_eligible_issues(
            repo_name=ref.name,
            repo_config={"repo_url": ref.repo_url},
            vscodeclaude_config=config,
            max_sessions=config["max_sessions"],
            current_count=occupied,
            all_cached_issues=[issue],
            skip_github_install=False,
            log_level=logging.DEBUG,
            outcomes=started,
        )
    finally:
        outcomes.extend(started)
    if any(outcome.kind == "started" for outcome in started):
        return "done"
    record_outcome(
        outcomes, ref.full_name, issue["number"], "skipped", NOT_STARTED_REASON
    )
    return "failed"


def _grace_wakes(
    store: Sequence[VSCodeClaudeSession],
    now: datetime,
    assessments: Mapping[str, SessionAssessment] | None = None,
) -> list[datetime]:
    """Return the launch-grace ends of the stored sessions still in grace.

    ``inactive_since`` is stamped only outside grace, and a session that went
    inactive during grace keeps its decided kind when grace ends, so no change
    of the signature requests the run that stamps it. Waking at grace end
    starts that run.

    Args:
        store: The stored sessions.
        now: Current time.
        assessments: When given, only sessions assessed inactive count.

    Returns:
        One grace end per counted session still in grace.
    """
    wakes: list[datetime] = []
    for session in store:
        if assessments is not None:
            assessment = assessments.get(session["folder"])
            if assessment is None or assessment.verdict.active:
                continue
        end = launch_grace_end(session, now)
        if end is not None:
            wakes.append(end)
    return wakes


def _launch_op(  # pylint: disable=too-many-arguments,too-many-positional-arguments
    op: Op,
    ctx: CycleContext,
    config: VSCodeClaudeConfig,
    cache: dict[str, dict[int, IssueData]],
    store: list[VSCodeClaudeSession],
    batch: _Batch,
    outcomes: list[LaunchOutcome],
) -> OpResult:
    """Launch the op's issue unless it has a session or no slot is free.

    The caller holds ``SESSIONS_LOCK``. The occupied slots are recounted
    over a fresh assessment of every stored session (``DETECTION_LOCK``
    held only for that), so a session started since the batch began, by
    an Open-session action or the CLI, takes a slot; ``batch.occupied``
    never drops below the batch's own count.

    Returns:
        ``"capacity"`` at capacity (with one repo-level ``skipped``
        outcome), ``"skipped"`` with a session or without the issue,
        else the start's result.
    """
    if has_session(store, op.key):
        return "skipped"
    with DETECTION_LOCK:
        fresh = build_assessments(
            store, cache, fetch_missing=False, decision_log_level=logging.DEBUG
        )
    batch.occupied = max(batch.occupied, occupied_count(fresh))
    occupied = batch.occupied
    max_sessions = config["max_sessions"]
    if occupied >= max_sessions:
        record_outcome(
            outcomes,
            op.key[0],
            None,
            "skipped",
            f"at capacity ({occupied}/{max_sessions})",
        )
        return "capacity"
    ref = ctx.registry.by_full_name(op.key[0])
    issue = ctx.snapshot.issues.get(op.key)
    if ref is None or issue is None:
        return "skipped"
    return _start(ref, issue, config, occupied, outcomes)
