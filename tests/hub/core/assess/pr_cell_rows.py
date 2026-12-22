"""Constants and row helpers shared by the ``PrCellContributor`` tests."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from typing import Any

from mcp_coder.config.label_config import catalogue_from_config
from mcp_coder.hub.core.assess.base import assess_row
from mcp_coder.hub.core.assess.pr_cell import PR_CELL, PrCell, PrCellContributor
from mcp_coder.hub.core.assess.status import StatusContributor
from mcp_coder.hub.core.memory import RowMemory
from mcp_coder.hub.core.model import AssessContext, Fact, RowFacts, RowView
from mcp_coder.hub.core.sources.pr_health import PR
from mcp_coder.mcp_workspace_github import AlertData
from mcp_coder.workflows.pr_health.assess import PrHealth
from tests.hub.builders import (
    NOW,
    make_context,
    make_issue,
    make_repo_ref,
    make_row_facts,
)

S01 = "status-01:created"
S07 = "status-07:code-review"
S10 = "status-10:pr-created"
S71 = "status-71:merge-conflict"
S99 = "status-99:merged"
S99F = "status-99f:merge-failed"
BLOCKED = "blocked"


def label_entry(internal_id: str, name: str, category: str) -> dict[str, Any]:
    """Return one ``workflow_labels`` entry of a labels config."""
    return {
        "internal_id": internal_id,
        "name": name,
        "color": "8b5cf6",
        "description": internal_id,
        "category": category,
    }


CONFIG: dict[str, Any] = {
    "workflow_labels": [
        {**label_entry("created", S01, "human_action"), "default": True},
        label_entry("code_review", S07, "human_action"),
        label_entry("pr_created", S10, "human_action"),
        label_entry("merge_conflict", S71, "bot_pickup"),
        label_entry("merged", S99, "human_action"),
        label_entry("merge_failed", S99F, "human_action"),
    ],
    "ignore_labels": [
        {"name": BLOCKED, "color": "000000", "description": "Do not touch"}
    ],
}
CTX = make_context(labels=catalogue_from_config(CONFIG))

ALERT: AlertData = {
    "number": 51,
    "rule_id": "py/sql-injection",
    "rule_description": "SQL injection",
    "message": "This query depends on user input",
    "path": "src/x.py",
    "line": 1,
}

GREEN = PrHealth(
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
"""A merge-ready PR without any flag."""

NO_PR = PrHealth(
    1,
    branch="1-feature",
    branch_status="linked",
    ci_status="completed",
    ci_conclusion="success",
)
"""Health of a branch without an open PR, CI green."""


def pr_facts(
    health: PrHealth | None,
    labels: Sequence[str] = (S10,),
    *,
    auto_merge: bool = False,
    state: str = "open",
) -> RowFacts:
    """Return the facts of issue #1 with the given ``PR`` fact value."""
    repo = replace(make_repo_ref("repo"), auto_merge=auto_merge)
    parts = {PR.name: Fact(health, NOW)} if health is not None else {}
    issue = make_issue(1, labels=labels, state=state)
    return make_row_facts(issue, repo=repo, parts=parts)


def pr_row(  # pylint: disable=too-many-arguments
    health: PrHealth | None,
    labels: Sequence[str] = (S10,),
    *,
    auto_merge: bool = False,
    selected_by: tuple[str, ...] = ("active",),
    state: str = "open",
    remembered: int | None = None,
    ctx: AssessContext = CTX,
) -> RowView:
    """Return the row assessed by the status and PR cell contributors."""
    facts = pr_facts(health, labels, auto_merge=auto_merge, state=state)
    if remembered is not None:
        ctx = replace(ctx, memory={facts.key: RowMemory(last_pr_number=remembered)})
    return assess_row(
        facts,
        ctx,
        [StatusContributor(), PrCellContributor()],
        selected_by=selected_by,
        stale=frozenset(),
    )


def kept_row(
    health: PrHealth | None, labels: Sequence[str], remembered: int | None
) -> RowView:
    """Return a closed row kept by ``kept_merged`` (a context row)."""
    row = pr_row(
        health,
        labels,
        selected_by=("kept_merged",),
        state="closed",
        remembered=remembered,
    )
    assert row.context is True
    return row


def pr_cell_of(row: RowView) -> PrCell | None:
    """Return the row's PR cell."""
    return row.cells.get(PR_CELL)
