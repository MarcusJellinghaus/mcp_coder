"""``jenkins_mismatch`` contributor: label / build mismatch (M1–M3) and wait lines.

Collects the rule inputs of a row from the resolved status, the row memory,
the ``JENKINS`` part and the ``EXECUTORS`` global fact, and applies
``check_label_mismatch``. M1–M3 raise a dark red attention with the reason; a
``bot_pickup`` row with nothing running or queued gets why-lines only. An
unnamed running build of the repo's executor job (waiting for an agent) counts
as the row's step queued for M1 and the wait lines (``BUILD_LIST``). No rule
applies to a repo without ``executor_job_path`` or while Jenkins is not
configured or unreachable.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from typing import Any

from mcp_coder.config.workflow_mapping import (
    BUSY_OF_STEP,
    DISPATCH_OF_STEP,
    STEP_OF_LABEL,
)
from mcp_coder.jenkins_operations.builds import build_end
from mcp_coder.jenkins_operations.executor import is_unnamed, parse_build
from mcp_coder.jenkins_operations.label_mismatch import (
    MismatchFacts,
    MismatchResult,
    StepBuild,
    check_label_mismatch,
)
from mcp_coder.jenkins_operations.models import BuildInfo

from ..cycles.base import cycle_repos
from ..model import AssessContext, Attention, CellKey, Fact, PartKey, RowFacts
from ..sources.jenkins import (
    BUILD_LIST,
    EXECUTORS,
    JENKINS,
    BuildList,
    JenkinsExecutors,
    JenkinsPart,
)
from .base import RowDraft

LAUNCH_BOT_OFF = "Launch bot off: dispatch only by the scheduled job"

_QUEUE_SENSITIVE = ("M1", "waiting")
"""Rules a waiting executor build can silence: it may be the step's next build."""

MISMATCH: CellKey[MismatchResult] = CellKey("mismatch")
"""The fired rule (M1, M2, M3 or waiting) and its reason; unset when no rule fires."""


def _step_build(build: BuildInfo, step: str) -> StepBuild:
    """Return ``build`` as the rule input of a build of ``step``."""
    return StepBuild(
        step=step,
        number=build.number,
        start=build.timestamp,
        end=build_end(build),
        result=build.status,
        busy_label=BUSY_OF_STEP.get(step),
        waiting=build.status == "running"
        and is_unnamed(build.display_name, build.number),
    )


def _running(part: JenkinsPart | None) -> StepBuild | None:
    """Return the newest running build of the part; unparsable names are skipped."""
    if part is None or part.running is None:
        return None
    build = part.running
    parsed = parse_build(build)
    if parsed is None:
        return None
    return _step_build(build, parsed.step)


def mismatch_facts(
    facts: RowFacts, ctx: AssessContext, status: str, category: str | None
) -> MismatchFacts | None:
    """Rule inputs of one row; None when the rules do not apply.

    Args:
        facts: The row's facts.
        ctx: The assess context (memory, ``EXECUTORS``, clock).
        status: Resolved status label of the row.
        category: Category of ``status``.

    Returns:
        The inputs of ``check_label_mismatch``; None for a repo without
        ``executor_job_path`` and while ``EXECUTORS`` is missing, failed or
        ``None`` (Jenkins not configured).
    """
    if not facts.repo.executor_job_path:
        return None
    executors: Fact[JenkinsExecutors] | None = ctx.global_facts.get(EXECUTORS)
    if executors is None or executors.error is not None or executors.value is None:
        return None

    memory = ctx.memory.get(facts.key)
    pair = memory.status_first_seen_at if memory is not None else None
    first_seen = pair[1] if pair is not None and pair[0] == status else ctx.now
    reads = [
        t
        for t in (
            memory.refreshed_at if memory is not None else None,
            facts.issue.fetched_at,
        )
        if t is not None
    ]

    fact = facts.get(JENKINS)
    part = fact.value if fact is not None and fact.error is None else None
    step = STEP_OF_LABEL.get(status)
    return MismatchFacts(
        status=status,
        category=category,
        step=step,
        dispatch_label=DISPATCH_OF_STEP.get(step) if step else None,
        busy_label=BUSY_OF_STEP.get(step) if step else None,
        running=_running(part),
        queued_steps=part.queued if part is not None else frozenset(),
        finished=(
            {s: _step_build(b, s) for s, b in part.finished_by_step.items()}
            if part is not None
            else {}
        ),
        reachable=True,
        executors=executors.value.summary,
        status_first_seen_at=first_seen,
        issue_read_at=max(reads, default=None),
        now=ctx.now,
        capacity=executors.value.capacity,
    )


def waiting_on_job(
    global_facts: Mapping[PartKey[Any], Fact[Any]], job_path: str | None
) -> bool:
    """Return whether an unnamed running build of ``job_path`` waits for an agent.

    Shared by the mismatch contributor (WX-35) and the watch's follow-up timer.

    Args:
        global_facts: The global facts of an assess context or a snapshot;
            reads ``BUILD_LIST``.
        job_path: The executor job path to look at; ``None`` or ``""`` for none.

    Returns:
        True when the poll's build list holds a running build of ``job_path``
        without a display name of its own; False without a job path or when
        the fact is missing or failed.
    """
    fact: Fact[BuildList] | None = global_facts.get(BUILD_LIST)
    if not job_path or fact is None or fact.error is not None or fact.value is None:
        return False
    return any(
        build.job_path == job_path
        and build.status == "running"
        and is_unnamed(build.display_name, build.number)
        for build in fact.value.builds
    )


class JenkinsMismatchContributor:
    """Warns when the status label and the issue's Jenkins builds disagree."""

    name = "jenkins_mismatch"
    order = 200

    def contribute(self, facts: RowFacts, ctx: AssessContext, draft: RowDraft) -> None:
        """Raise dark red with the reason (M1–M3), or append the wait why-lines."""
        if draft.status is None:
            return
        inputs = mismatch_facts(facts, ctx, draft.status.name, draft.category)
        if inputs is None:
            return
        result = check_label_mismatch(inputs)
        if (
            result is not None
            and result.kind in _QUEUE_SENSITIVE
            and inputs.step
            and waiting_on_job(ctx.global_facts, facts.repo.executor_job_path)
        ):
            # An agentless build may be this step's next build: count it as queued.
            result = check_label_mismatch(
                replace(inputs, queued_steps=inputs.queued_steps | {inputs.step})
            )
        if result is None:
            return
        draft.set_cell(MISMATCH, result)
        if result.kind == "waiting":
            draft.why.append(result.reason)
            bot_repos = cycle_repos("bot", ctx.repos, ctx.settings, ctx.options)
            if facts.repo.name not in bot_repos:
                draft.why.append(LAUNCH_BOT_OFF)
            return
        draft.raise_attention(Attention.DARK_RED, result.reason)
