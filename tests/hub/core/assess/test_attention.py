"""Tests for hub.core.assess.attention: ``AttentionContributor``."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from typing import Any

import pytest

from mcp_coder.config.label_config import catalogue_from_config
from mcp_coder.hub.core.assess.attention import AttentionContributor
from mcp_coder.hub.core.assess.base import RowContributor, RowDraft, assess_row
from mcp_coder.hub.core.assess.pr_cell import PrCellContributor
from mcp_coder.hub.core.assess.status import NO_STATUS_REASON, StatusContributor
from mcp_coder.hub.core.model import (
    AssessContext,
    Attention,
    Fact,
    RowFacts,
    RowView,
)
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.sources.pr_health import PR
from mcp_coder.mcp_workspace_github import AlertData, ConversationCommentData
from mcp_coder.workflows.pr_health.assess import PrHealth
from tests.hub.builders import (
    NOW,
    FnContributor,
    make_context,
    make_issue,
    make_row_facts,
)

S07 = "status-07:code-review"
S10 = "status-10:pr-created"
S71 = "status-71:merge-conflict"
S82 = "status-82:fixing-ci"
S91 = "status-91:pr-review-comments"
S99F = "status-99f:merge-failed"
BLOCKED = "blocked"


def _label(
    internal_id: str, name: str, category: str, attention: str | None = None
) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "internal_id": internal_id,
        "name": name,
        "color": "8b5cf6",
        "description": internal_id,
        "category": category,
    }
    if attention is not None:
        entry["attention"] = attention
    return entry


def _config(code_review: str | None = None) -> dict[str, Any]:
    return {
        "workflow_labels": [
            {**_label("created", "status-01:created", "human_action"), "default": True},
            _label("code_review", S07, "human_action", code_review),
            _label("pr_created", S10, "human_action"),
            _label("merge_conflict", S71, "bot_pickup", "yellow"),
            _label("fixing_ci", S82, "bot_busy", "yellow"),
            _label("pr_review_comments", S91, "human_action", "red"),
            _label("merge_failed", S99F, "human_action", "dark_red"),
        ],
        "ignore_labels": [
            {"name": BLOCKED, "color": "000000", "description": "Do not touch"}
        ],
    }


BOT_ON = Settings({"launch": {"bot": True}, "repos": {"repo": {"bot": True}}})
CTX = make_context(labels=catalogue_from_config(_config()), settings=BOT_ON)
"""Launch bot on: the coordinator escalates automated problems."""
BOT_OFF_CTX = make_context(labels=catalogue_from_config(_config()))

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
"""A PR without any problem."""


def _comment(author: str) -> ConversationCommentData:
    return {
        "author": author,
        "body": "y",
        "id": 1,
        "created_at": "2026-01-01T00:00:00Z",
        "author_association": "NONE",
    }


def _facts(health: PrHealth | None, labels: Sequence[str]) -> RowFacts:
    parts = {PR.name: Fact(health, NOW)} if health is not None else {}
    return make_row_facts(make_issue(1, labels=labels), parts=parts)


def _row(
    health: PrHealth | None,
    labels: Sequence[str] = (S10,),
    *,
    ctx: AssessContext = CTX,
    extra: Sequence[RowContributor] = (),
    selected_by: tuple[str, ...] = ("active",),
) -> RowView:
    return assess_row(
        _facts(health, labels),
        ctx,
        [StatusContributor(), PrCellContributor(), AttentionContributor(), *extra],
        selected_by=selected_by,
        stale=frozenset(),
    )


def test_contributor_spec() -> None:
    contributor = AttentionContributor()
    assert (contributor.name, contributor.order) == ("attention", 120)


@pytest.mark.parametrize(
    ("label", "level", "reason"),
    [
        (S71, Attention.YELLOW, f"{S71}: the bot is fixing it"),
        (S91, Attention.RED, f"{S91}: needs you; a process covers it"),
        (S99F, Attention.DARK_RED, f"{S99F}: no process covers it; take a look"),
    ],
    ids=["yellow", "red", "dark_red"],
)
def test_label_level(label: str, level: Attention, reason: str) -> None:
    row = _row(None, (label,))
    assert row.attention is level
    assert row.attention_reasons == (reason,)


def test_label_without_attention_gives_none() -> None:
    row = _row(None, (S07,))
    assert row.attention is Attention.NONE
    assert not row.attention_reasons


def test_label_level_follows_config() -> None:
    ctx = make_context(labels=catalogue_from_config(_config(code_review="red")))
    row = _row(None, (S07,), ctx=ctx)
    assert row.attention is Attention.RED
    assert row.attention_reasons == (f"{S07}: needs you; a process covers it",)


@pytest.mark.parametrize(
    ("health", "labels", "level", "reasons"),
    [
        (
            replace(GREEN, mergeable_state="dirty"),
            (S10,),
            Attention.YELLOW,
            ("PR #518: merge conflict — the coordinator escalates it automatically",),
        ),
        (
            replace(GREEN, ci_conclusion="failure"),
            (S10,),
            Attention.YELLOW,
            ("PR #518: CI failing — the coordinator escalates it automatically",),
        ),
        (
            replace(GREEN, mergeable_state="dirty"),
            (S10, BLOCKED),
            Attention.RED,
            ("held: automation won't handle merge conflict",),
        ),
        (
            replace(GREEN, ci_conclusion="failure"),
            (S10, BLOCKED),
            Attention.RED,
            ("held: automation won't handle CI failing",),
        ),
        (
            replace(GREEN, trusted_feedback=True),
            (S10,),
            Attention.RED,
            ("PR #518: review feedback not yet escalated",),
        ),
        (
            replace(GREEN, alerts=(ALERT,)),
            (S10,),
            Attention.RED,
            ("PR #518: code-scanning alerts not yet escalated",),
        ),
        (
            replace(GREEN, alerts=(ALERT,), alerts_final=False),
            (S10,),
            Attention.NONE,
            (),
        ),
        (
            replace(GREEN, ci_conclusion="failure"),
            (S82, BLOCKED),
            Attention.RED,
            (
                f"{S82}: the bot is fixing it",
                "held: automation won't handle CI failing",
            ),
        ),
        (
            PrHealth(1, branch_status="not_found"),
            (S10,),
            Attention.DARK_RED,
            ("status-10 but branch not_found",),
        ),
        (
            PrHealth(1, branch_status="ambiguous"),
            (S10,),
            Attention.DARK_RED,
            ("status-10 but branch ambiguous",),
        ),
        (
            replace(
                GREEN,
                pr_author="stranger",
                author_trusted=False,
                alerts=None,
                alerts_final=None,
                trusted_feedback=None,
                untrusted_feedback=None,
            ),
            (S10,),
            Attention.DARK_RED,
            ("untrusted PR author @stranger",),
        ),
        (
            replace(
                GREEN,
                untrusted_feedback=(
                    _comment("alice"),
                    _comment("bob"),
                    _comment("alice"),
                ),
            ),
            (S10,),
            Attention.DARK_RED,
            ("untrusted PR feedback from @alice, @bob",),
        ),
        (
            replace(
                GREEN,
                pr_author="stranger",
                author_trusted=False,
                alerts=None,
                alerts_final=None,
                trusted_feedback=None,
                untrusted_feedback=None,
            ),
            (S07,),
            Attention.DARK_RED,
            ("untrusted PR author @stranger",),
        ),
        (
            replace(
                GREEN,
                untrusted_feedback=(
                    _comment("alice"),
                    _comment("bob"),
                    _comment("alice"),
                ),
            ),
            (S07,),
            Attention.DARK_RED,
            ("untrusted PR feedback from @alice, @bob",),
        ),
        (
            replace(
                GREEN,
                mergeable_state="dirty",
                ci_conclusion="failure",
                alerts=(ALERT,),
                trusted_feedback=True,
            ),
            (S07, BLOCKED),
            Attention.NONE,
            (),
        ),
        (
            replace(GREEN, mergeable_state="dirty", ci_conclusion="failure"),
            (S07,),
            Attention.NONE,
            (),
        ),
        (PrHealth(1, branch_status="not_found"), (S07,), Attention.NONE, ()),
        (PrHealth(1, branch_status="ambiguous"), (S07,), Attention.NONE, ()),
        (
            replace(
                GREEN,
                mergeable_state="dirty",
                ci_conclusion="failure",
                alerts=(ALERT,),
                trusted_feedback=True,
            ),
            (BLOCKED,),
            Attention.YELLOW,
            (NO_STATUS_REASON,),
        ),
        (GREEN, (S10,), Attention.NONE, ()),
    ],
    ids=[
        "status-10 conflict",
        "status-10 CI failing",
        "held conflict",
        "held CI failing",
        "trusted feedback",
        "final alerts",
        "non-final alerts",
        "held status-82 CI failing",
        "branch not_found",
        "branch ambiguous",
        "untrusted author",
        "untrusted feedback",
        "status-07 untrusted author",
        "status-07 untrusted feedback",
        "status-07 held problems ignored",
        "status-07 automated problems not escalated",
        "status-07 branch not_found",
        "status-07 branch ambiguous",
        "no status held problems ignored",
        "green",
    ],
)
def test_pr_rule(
    health: PrHealth,
    labels: tuple[str, ...],
    level: Attention,
    reasons: tuple[str, ...],
) -> None:
    row = _row(health, labels)
    assert row.attention is level
    assert row.attention_reasons == reasons


@pytest.mark.parametrize(
    ("health", "reason"),
    [
        (
            replace(GREEN, mergeable_state="dirty"),
            "PR #518: merge conflict — Launch bot is off",
        ),
        (
            replace(GREEN, ci_conclusion="failure"),
            "PR #518: CI failing — Launch bot is off",
        ),
        (
            replace(GREEN, mergeable_state="dirty", ci_conclusion="failure"),
            "PR #518: merge conflict, CI failing — Launch bot is off",
        ),
    ],
    ids=["conflict", "CI failing", "both"],
)
def test_status_10_automated_problem_with_launch_bot_off_is_red(
    health: PrHealth, reason: str
) -> None:
    row = _row(health, ctx=BOT_OFF_CTX)
    assert row.attention is Attention.RED
    assert row.attention_reasons == (reason,)
    assert not any("escalates it automatically" in r for r in row.attention_reasons)


def test_status_10_review_feedback_with_launch_bot_off_is_unchanged() -> None:
    row = _row(replace(GREEN, trusted_feedback=True), ctx=BOT_OFF_CTX)
    assert row.attention is Attention.RED
    assert row.attention_reasons == ("PR #518: review feedback not yet escalated",)


def test_held_conflict_with_launch_bot_off_keeps_held_reason() -> None:
    row = _row(replace(GREEN, mergeable_state="dirty"), (S10, BLOCKED), ctx=BOT_OFF_CTX)
    assert row.attention is Attention.RED
    assert row.attention_reasons == ("held: automation won't handle merge conflict",)


def test_no_pr_ci_failing_has_no_pr_number() -> None:
    health = PrHealth(
        1,
        branch="1-feature",
        branch_status="linked",
        ci_status="completed",
        ci_conclusion="failure",
    )
    row = _row(health)
    assert row.attention is Attention.YELLOW
    assert len(row.attention_reasons) == 1
    assert row.attention_reasons[0].startswith("CI failing")
    assert "PR #" not in row.attention_reasons[0]


def test_status_10_without_pr_fact_gives_none() -> None:
    row = _row(None)
    assert row.attention is Attention.NONE
    assert not row.attention_reasons


def test_fact_without_value_gives_none() -> None:
    facts = make_row_facts(
        make_issue(1, labels=[S10]), parts={PR.name: Fact(None, NOW, "boom")}
    )
    row = assess_row(
        facts,
        CTX,
        [StatusContributor(), PrCellContributor(), AttentionContributor()],
        selected_by=("active",),
        stale=frozenset(),
    )
    assert row.attention is Attention.NONE


def test_partial_health_uses_checked_verdicts_only() -> None:
    health = replace(
        GREEN,
        ci_status=None,
        ci_conclusion=None,
        mergeable_state="dirty",
        alerts=None,
        alerts_final=None,
        trusted_feedback=None,
        untrusted_feedback=None,
        lookup_error=("ci",),
    )
    row = _row(health)
    assert row.attention is Attention.YELLOW
    assert row.attention_reasons == (
        "PR #518: merge conflict — the coordinator escalates it automatically",
    )


def test_context_row_gets_its_level() -> None:
    row = _row(None, (S99F,), selected_by=("all_open",))
    assert row.context is True
    assert row.attention is Attention.DARK_RED


def test_highest_level_wins() -> None:
    def yellow(_facts: RowFacts, _ctx: AssessContext, draft: RowDraft) -> None:
        draft.raise_attention(Attention.YELLOW, "later yellow")

    row = _row(None, (S99F,), extra=[FnContributor("yellow", 200, yellow)])
    assert row.attention is Attention.DARK_RED
    assert row.attention_reasons == (
        f"{S99F}: no process covers it; take a look",
        "later yellow",
    )
