"""Constants and row helpers shared by the ``NextActionContributor`` tests."""

from __future__ import annotations

import copy
from collections.abc import Sequence
from dataclasses import replace
from typing import Any

from mcp_coder.config.label_config import LabelCatalogue, catalogue_from_config
from mcp_coder.hub.core.assess import CONTRIBUTORS
from mcp_coder.hub.core.assess.base import assess_row
from mcp_coder.hub.core.model import (
    AssessContext,
    Fact,
    IssueKey,
    LinkIndex,
    PartKey,
    RowFacts,
    RowView,
)
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.sources.pr_health import PR
from mcp_coder.hub.core.sources.sessions import (
    SESSIONS,
    SESSIONS_SUMMARY,
    SessionPart,
)
from mcp_coder.workflows.pr_health.assess import PrHealth
from mcp_coder.workflows.vscodeclaude.types import (
    Decision,
    DirtyReason,
    IssueState,
    LivenessRule,
    LivenessVerdict,
    SessionAction,
    SessionAssessment,
    StatusRow,
    StatusRowKind,
    Transition,
)
from tests.hub.builders import (
    DEFAULT_REPO,
    NOW,
    FnContributor,
    make_context,
    make_issue,
    make_row_facts,
)
from tests.hub.catalogue_config import CATALOGUE_CONFIG
from tests.hub.session_fixtures import make_assessment, make_session

KEY: IssueKey = (DEFAULT_REPO, 1)
S01B = "status-01b:analysed-awaiting-blocker"
S02 = "status-02:awaiting-planning"
S03 = "status-03:planning"
S04 = "status-04:plan-review"
S10 = "status-10:pr-created"
S11Q = "status-11q:issue-your-turn"
S71 = "status-71:merge-conflict"
S81 = "status-81:failing-ci"
S99 = "status-99:merged"
S99F = "status-99f:merge-failed"
BUSY = "status-0x:busy"
SUMMARY_OK: dict[PartKey[Any], Fact[Any]] = {SESSIONS_SUMMARY: Fact(1, NOW)}
ON = Settings(
    {"launch": {"interactive": True}, "repos": {"repo": {"interactive": True}}}
)
OFF = Settings({})
BOT_ON = Settings({"launch": {"bot": True}, "repos": {"repo": {"bot": True}}})
BLOCKER: IssueKey = (DEFAULT_REPO, 2)
OTHER_BLOCKER: IssueKey = ("owner/x", 5)
PR_GREEN = PrHealth(
    issue_number=1,
    branch="1-feature",
    branch_status="linked",
    pr_number=518,
    pr_author="me",
    head_sha="abc123",
    draft=False,
    base_branch="main",
    mergeable_state="clean",
    ci_status="completed",
    ci_conclusion="success",
    author_trusted=True,
    alerts=(),
    alerts_final=True,
    trusted_feedback=False,
    untrusted_feedback=(),
)
"""An open PR without any problem: merge-ready."""


def _catalogue() -> LabelCatalogue:
    """Fixture catalogue plus statuses 10, 11q, 99, 99f and bot statuses."""
    config = copy.deepcopy(CATALOGUE_CONFIG)
    config["workflow_labels"].extend(
        [
            {
                "internal_id": "issue_your_turn",
                "name": S11Q,
                "color": "34d399",
                "description": "Issue analysed: the author's turn",
                "category": "human_action",
                "vscodeclaude": {
                    "emoji": "🙋",
                    "display_name": "ISSUE YOUR TURN",
                    "stage_short": "turn",
                },
            },
            {
                "internal_id": "pr_created",
                "name": S10,
                "color": "aaaaaa",
                "description": "PR created",
                "category": "human_action",
            },
            {
                "internal_id": "merged",
                "name": S99,
                "color": "0e8a16",
                "description": "Merged",
                "category": "human_action",
            },
            {
                "internal_id": "merge_failed",
                "name": S99F,
                "color": "b60205",
                "description": "Merge failed",
                "category": "human_action",
                "failure": True,
                "attention": "dark_red",
                "vscodeclaude": {
                    "emoji": "x",
                    "display_name": "X",
                    "stage_short": "x",
                    "commands": ["/check_branch_status"],
                },
            },
            {
                "internal_id": "busy",
                "name": BUSY,
                "color": "bbbbbb",
                "description": "Bot busy without a known step",
                "category": "bot_busy",
            },
            {
                "internal_id": "merge_conflict",
                "name": S71,
                "color": "fda4af",
                "description": "Merge conflict",
                "category": "bot_pickup",
            },
            {
                "internal_id": "failing_ci",
                "name": S81,
                "color": "fda4af",
                "description": "Failing CI",
                "category": "bot_pickup",
            },
        ]
    )
    return catalogue_from_config(config)


CATALOGUE = _catalogue()


def _assessment(  # pylint: disable=too-many-arguments
    *,
    active: bool = False,
    git: str = "Clean",
    action: SessionAction = SessionAction.SKIP,
    reason: str = "",
    is_open: bool = True,
    eligible: bool = True,
    stale: bool = False,
    dependency_blocked: bool = False,
    dirty_reason: DirtyReason | None = None,
    is_ineligible: bool = False,
    unknown: bool = False,
    no_status_label: bool = False,
    inactive_seconds: float | None = None,
) -> SessionAssessment:
    base = make_assessment("C:/w/repo_1")
    return replace(
        base,
        verdict=(
            base.verdict
            if active
            else LivenessVerdict(active=False, rule=LivenessRule.NO_MATCH)
        ),
        issue_state=IssueState(
            is_open=is_open,
            is_stale=stale,
            is_blocked=False,
            is_unassigned=False,
            is_eligible=eligible,
            stale_target="status-01:created" if stale else None,
            dependency_blocked=dependency_blocked,
            unknown=unknown,
            is_ineligible=is_ineligible,
            no_status_label=no_status_label,
        ),
        transition=Transition(
            flipped_to_inactive=False,
            prior_last_active=True,
            inactive_seconds=inactive_seconds,
        ),
        decision=Decision(action=action, reason=reason, destructive=False),
        git_status=git,
        dirty_reason=dirty_reason,
    )


def _part(
    assessment: SessionAssessment | None = None,
    *,
    folder: str = "C:/w/repo_1",
    tbd: bool = False,
) -> SessionPart:
    return SessionPart(
        make_session(1, folder=folder),
        assessment if assessment is not None else _assessment(active=True),
        tbd,
    )


def _sessions(
    *parts: SessionPart, error: str | None = None
) -> Fact[tuple[SessionPart, ...]]:
    return Fact(parts, NOW, error=error)


def _status_row(kind: SessionAction | StatusRowKind, folder: str | None) -> StatusRow:
    return StatusRow(
        repo_full_name=DEFAULT_REPO,
        number=1,
        folder=folder,
        kind=kind,
        status=S04,
        git="-",
        vscode="-",
        action="-",
    )


def _facts(
    labels: Sequence[str] = (S04,),
    *,
    assignees: Sequence[str] = ("me",),
    sessions: Fact[tuple[SessionPart, ...]] | None = None,
    blocked_by_open: int = 0,
    pr: PrHealth | None = None,
) -> RowFacts:
    parts: dict[str, Fact[Any]] = {}
    if sessions is not None:
        parts[SESSIONS.name] = sessions
    if pr is not None:
        parts[PR.name] = Fact(pr, NOW)
    issue = make_issue(1, labels=labels, assignees=assignees)
    issue["blocked_by_open"] = blocked_by_open
    return make_row_facts(issue, parts=parts)


def _ctx(  # pylint: disable=too-many-arguments
    *,
    kind: SessionAction | StatusRowKind | None = None,
    folder: str | None = None,
    settings: Settings = OFF,
    global_facts: dict[PartKey[Any], Fact[Any]] | None = None,
    blockers: tuple[IssueKey, ...] = (),
    no_launch: bool = False,
) -> AssessContext:
    return make_context(
        labels=CATALOGUE,
        status_rows={KEY: _status_row(kind, folder)} if kind is not None else {},
        settings=settings,
        global_facts=SUMMARY_OK if global_facts is None else global_facts,
        links=LinkIndex(open_blockers={KEY: blockers} if blockers else {}),
        options=HubOptions(no_launch=no_launch),
    )


def _row(
    facts: RowFacts,
    ctx: AssessContext | None = None,
    *,
    extra: Sequence[FnContributor] = (),
    selected_by: tuple[str, ...] = ("active",),
) -> RowView:
    return assess_row(
        facts,
        ctx or _ctx(),
        [*CONTRIBUTORS, *extra],
        selected_by=selected_by,
        stale=frozenset(),
    )
