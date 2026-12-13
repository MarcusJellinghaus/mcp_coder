"""Tests for hub.core.assess.pr_cell: ``PrCellContributor`` and its helpers."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from typing import Any

import pytest

from mcp_coder.hub.core.assess.base import assess_row
from mcp_coder.hub.core.assess.pr_cell import (
    PR_CELL,
    PrCell,
    PrCellContributor,
    PrFlag,
    is_held,
    merge_ready,
)
from mcp_coder.hub.core.assess.status import StatusContributor
from mcp_coder.hub.core.labels import catalogue_from_config
from mcp_coder.hub.core.memory import RowMemory
from mcp_coder.hub.core.model import AssessContext, Fact, RowFacts, RowView
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.sources.pr_health import PR
from mcp_coder.mcp_workspace_github import AlertData, ConversationCommentData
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


def _label(internal_id: str, name: str, category: str) -> dict[str, Any]:
    return {
        "internal_id": internal_id,
        "name": name,
        "color": "8b5cf6",
        "description": internal_id,
        "category": category,
    }


CONFIG: dict[str, Any] = {
    "workflow_labels": [
        _label("created", S01, "human_action"),
        _label("code_review", S07, "human_action"),
        _label("pr_created", S10, "human_action"),
        _label("merge_conflict", S71, "bot_pickup"),
        _label("merged", S99, "human_action"),
        _label("merge_failed", S99F, "human_action"),
    ],
    "ignore_labels": [
        {"name": BLOCKED, "color": "000000", "description": "Do not touch"}
    ],
}
CTX = make_context(labels=catalogue_from_config(CONFIG))
BOT_ON = Settings({"launch": {"bot": True}, "repos": {"repo": {"bot": True}}})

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


def _comment(author: str) -> ConversationCommentData:
    return {
        "author": author,
        "body": "y",
        "id": 1,
        "created_at": "2026-01-01T00:00:00Z",
        "author_association": "NONE",
    }


def _facts(
    health: PrHealth | None,
    labels: Sequence[str] = (S10,),
    *,
    auto_merge: bool = False,
    state: str = "open",
) -> RowFacts:
    repo = replace(make_repo_ref("repo"), auto_merge=auto_merge)
    parts = {PR.name: Fact(health, NOW)} if health is not None else {}
    issue = make_issue(1, labels=labels, state=state)
    return make_row_facts(issue, repo=repo, parts=parts)


def _row(  # pylint: disable=too-many-arguments
    health: PrHealth | None,
    labels: Sequence[str] = (S10,),
    *,
    auto_merge: bool = False,
    selected_by: tuple[str, ...] = ("active",),
    state: str = "open",
    remembered: int | None = None,
    ctx: AssessContext = CTX,
) -> RowView:
    facts = _facts(health, labels, auto_merge=auto_merge, state=state)
    if remembered is not None:
        ctx = replace(ctx, memory={facts.key: RowMemory(last_pr_number=remembered)})
    return assess_row(
        facts,
        ctx,
        [StatusContributor(), PrCellContributor()],
        selected_by=selected_by,
        stale=frozenset(),
    )


def _kept(
    health: PrHealth | None, labels: Sequence[str], remembered: int | None
) -> RowView:
    row = _row(
        health,
        labels,
        selected_by=("kept_merged",),
        state="closed",
        remembered=remembered,
    )
    assert row.context is True
    return row


def _cell(row: RowView) -> PrCell | None:
    return row.cells.get(PR_CELL)


def test_contributor_spec() -> None:
    contributor = PrCellContributor()
    assert (contributor.name, contributor.order) == ("pr_cell", 110)


def test_green_pr_has_no_flags() -> None:
    cell = _cell(_row(GREEN))
    assert cell is not None
    assert cell.flags == ()


@pytest.mark.parametrize(
    ("changes", "labels", "auto_merge", "flag"),
    [
        (
            {"mergeable_state": "dirty"},
            (S71,),
            False,
            PrFlag("merge conflict", "GitHub mergeable_state: dirty"),
        ),
        (
            {"ci_conclusion": "failure"},
            (S10,),
            False,
            PrFlag("CI failing", "latest CI run: failure"),
        ),
        (
            {"ci_status": "in_progress", "ci_conclusion": None},
            (S10,),
            False,
            PrFlag("CI running", "latest CI run not completed"),
        ),
        (
            {"alerts": (ALERT, ALERT)},
            (S10,),
            False,
            PrFlag("code-scanning alerts", "2 open code-scanning alert(s)"),
        ),
        (
            {"trusted_feedback": True},
            (S10,),
            False,
            PrFlag(
                "review feedback",
                "trusted unresolved threads, changes requested or new comments",
            ),
        ),
        (
            {
                "untrusted_feedback": (
                    _comment("alice"),
                    _comment("bob"),
                    _comment("alice"),
                )
            },
            (S10,),
            False,
            PrFlag("untrusted feedback", "from @alice, @bob — review manually"),
        ),
        (
            {
                "pr_author": "stranger",
                "author_trusted": False,
                "alerts": None,
                "alerts_final": None,
                "trusted_feedback": None,
                "untrusted_feedback": None,
            },
            (S10,),
            False,
            PrFlag(
                "untrusted PR author",
                "@stranger: alerts and review comments not checked",
            ),
        ),
        (
            {"approved": True},
            (S10,),
            False,
            PrFlag("approved", "approved by a trusted reviewer"),
        ),
        (
            {},
            (S10,),
            True,
            PrFlag("auto-merge", "auto_merge in this machine's config.toml"),
        ),
        (
            {},
            (S99F,),
            False,
            PrFlag("merge failed", "label status-99f:merge-failed"),
        ),
        ({}, (S99,), False, PrFlag("merged", "label status-99:merged")),
    ],
    ids=[
        "merge conflict",
        "CI failing",
        "CI running",
        "alerts",
        "review feedback",
        "untrusted feedback",
        "untrusted PR author",
        "approved",
        "auto-merge",
        "merge failed",
        "merged",
    ],
)
def test_flag(
    changes: dict[str, Any],
    labels: tuple[str, ...],
    auto_merge: bool,
    flag: PrFlag,
) -> None:
    cell = _cell(_row(replace(GREEN, **changes), labels, auto_merge=auto_merge))
    assert cell is not None
    assert cell.flags == (flag,)


def test_alerts_not_final_give_no_flag() -> None:
    cell = _cell(_row(replace(GREEN, alerts=(ALERT,), alerts_final=False)))
    assert cell is not None
    assert cell.flags == ()


def test_flags_keep_table_order() -> None:
    health = replace(
        GREEN,
        mergeable_state="dirty",
        ci_conclusion="failure",
        trusted_feedback=True,
        approved=True,
    )
    cell = _cell(_row(health, (S99F,), auto_merge=True))
    assert cell is not None
    assert [flag.text for flag in cell.flags] == [
        "merge conflict",
        "CI failing",
        "review feedback",
        "approved",
        "auto-merge",
        "merge failed",
    ]


def test_all_fields_from_full_health() -> None:
    cell = _cell(_row(replace(GREEN, draft=True)))
    assert cell == PrCell(
        number=518,
        url="https://github.com/owner/repo/pull/518",
        branch="1-feature",
        head_sha="abc123",
        base_branch="main",
        draft=True,
        flags=(),
        merge_ready=False,
        mergeable_state="clean",
        escalation_target=None,
        bot_on=False,
    )


def test_context_rows_get_the_cell() -> None:
    row = _row(GREEN, selected_by=("all_open",))
    assert row.context is True
    cell = _cell(row)
    assert cell is not None
    assert cell.number == 518


def test_no_pr_ci_failing() -> None:
    health = PrHealth(
        1,
        branch="1-feature",
        branch_status="linked",
        ci_status="completed",
        ci_conclusion="failure",
    )
    assert _cell(_row(health)) == PrCell(
        branch="1-feature",
        flags=(PrFlag("CI failing", "latest CI run: failure"),),
        escalation_target="failing_ci",
    )


def test_no_pr_ci_green_gives_no_cell() -> None:
    health = PrHealth(
        1,
        branch="1-feature",
        branch_status="linked",
        ci_status="completed",
        ci_conclusion="success",
    )
    assert _cell(_row(health)) is None


@pytest.mark.parametrize(
    ("labels", "shown"),
    [((S10,), True), ((S07,), False), ((), False)],
    ids=["status-10", "status-07", "no status"],
)
@pytest.mark.parametrize("branch_status", ["ambiguous", "not_found"])
def test_branch_not_resolved(
    branch_status: str, labels: tuple[str, ...], shown: bool
) -> None:
    row = _row(PrHealth(1, branch_status=branch_status), labels)
    assert _cell(row) is None
    assert (f"no PR: branch {branch_status}" in row.why) is shown


def test_merged_without_pr_fact() -> None:
    assert _cell(_row(None, (S99,))) == PrCell(
        flags=(PrFlag("merged", "label status-99:merged"),)
    )


def test_no_pr_fact_and_no_label_flag_gives_no_cell() -> None:
    assert _cell(_row(None)) is None


MERGED_LABEL_FLAG = PrFlag("merged", "label status-99:merged")
URL_42 = "https://github.com/owner/repo/pull/42"
NO_PR = PrHealth(
    1,
    branch="1-feature",
    branch_status="linked",
    ci_status="completed",
    ci_conclusion="success",
)
"""Health of a branch without an open PR, CI green."""


def test_kept_row_with_merged_label_gets_remembered_number() -> None:
    cell = _cell(_kept(None, (S99,), 42))
    assert cell == PrCell(number=42, url=URL_42, flags=(MERGED_LABEL_FLAG,))


def test_kept_row_without_merged_label_gets_merged_flag_from_memory() -> None:
    cell = _cell(_kept(None, (S01,), 42))
    assert cell == PrCell(
        number=42,
        url=URL_42,
        flags=(PrFlag("merged", "issue closed while PR #42 was open"),),
    )


def test_kept_row_with_merged_label_and_no_remembered_number() -> None:
    assert _cell(_kept(None, (S99,), None)) == PrCell(flags=(MERGED_LABEL_FLAG,))


def test_kept_row_without_merged_label_or_number_gets_no_cell() -> None:
    assert _cell(_kept(None, (S10,), None)) is None


def test_kept_row_ignores_leftover_open_pr_fact() -> None:
    assert merge_ready(GREEN, held=False) is True
    cell = _cell(_kept(GREEN, (S10,), 42))
    assert cell is not None
    assert cell.merge_ready is False
    assert cell.number == 42
    assert cell.url == URL_42


def test_open_merged_row_without_open_pr_gets_remembered_number() -> None:
    cell = _cell(_row(NO_PR, (S99,), remembered=42))
    assert cell == PrCell(
        number=42, url=URL_42, branch="1-feature", flags=(MERGED_LABEL_FLAG,)
    )


def test_open_merged_row_with_ci_failing_keeps_the_flag() -> None:
    health = replace(NO_PR, ci_conclusion="failure")
    cell = _cell(_row(health, (S99,), remembered=42))
    assert cell is not None
    assert cell.number == 42
    assert cell.flags == (
        PrFlag("CI failing", "latest CI run: failure"),
        MERGED_LABEL_FLAG,
    )


def test_open_merged_row_without_pr_fact_gets_remembered_number() -> None:
    cell = _cell(_row(None, (S99,), remembered=42))
    assert cell == PrCell(number=42, url=URL_42, flags=(MERGED_LABEL_FLAG,))


def test_open_row_not_merged_gets_no_remembered_number() -> None:
    health = replace(NO_PR, ci_conclusion="failure")
    cell = _cell(_row(health, (S01,), remembered=42))
    assert cell is not None
    assert cell.number is None
    assert cell.url is None


def test_merge_failed_row_gets_no_remembered_number() -> None:
    cell = _cell(_row(None, (S99F,), remembered=42))
    assert cell == PrCell(
        flags=(PrFlag("merge failed", "label status-99f:merge-failed"),)
    )


def test_open_pr_number_wins_over_remembered_number() -> None:
    cell = _cell(_row(replace(GREEN, pr_number=7), remembered=42))
    assert cell is not None
    assert cell.number == 7
    assert cell.url == "https://github.com/owner/repo/pull/7"


def test_fact_without_value_gives_no_cell() -> None:
    facts = make_row_facts(
        make_issue(1, labels=[S10]), parts={PR.name: Fact(None, NOW, "boom")}
    )
    row = assess_row(
        facts,
        CTX,
        [StatusContributor(), PrCellContributor()],
        selected_by=("active",),
        stale=frozenset(),
    )
    assert _cell(row) is None


@pytest.mark.parametrize(
    ("changes", "held", "ready"),
    [
        ({}, False, True),
        ({"mergeable_state": "dirty"}, False, False),
        ({"ci_status": "in_progress", "ci_conclusion": None}, False, False),
        ({"ci_conclusion": "failure"}, False, False),
        ({"draft": True}, False, False),
        ({"mergeable_state": "behind"}, False, False),
        ({"mergeable_state": "blocked"}, False, False),
        ({"mergeable_state": "unknown"}, False, False),
        ({"lookup_error": ("feedback",)}, False, False),
        ({"alerts_final": False}, False, False),
        ({"alerts": (ALERT,)}, False, False),
        ({"trusted_feedback": True}, False, False),
        ({"trusted_feedback": None}, False, False),
        ({}, True, False),
    ],
    ids=[
        "all green",
        "conflict",
        "CI running",
        "CI failing",
        "draft",
        "behind",
        "blocked",
        "mergeable state unknown",
        "partial lookup",
        "alerts not final",
        "alerts present",
        "trusted feedback",
        "feedback unknown",
        "held",
    ],
)
def test_merge_ready(changes: dict[str, Any], held: bool, ready: bool) -> None:
    assert merge_ready(replace(GREEN, **changes), held) is ready


def test_is_held() -> None:
    assert is_held(_facts(GREEN, (S10, "Blocked")), CTX) is True
    assert is_held(_facts(GREEN, (S10,)), CTX) is False


@pytest.mark.parametrize(("labels", "ready"), [((S10,), True), ((S10, BLOCKED), False)])
def test_cell_merge_ready_respects_held(labels: tuple[str, ...], ready: bool) -> None:
    cell = _cell(_row(GREEN, labels))
    assert cell is not None
    assert cell.merge_ready is ready


def test_open_pr_cell_carries_mergeable_state() -> None:
    cell = _cell(_row(replace(GREEN, mergeable_state="dirty"), (S71,)))
    assert cell is not None
    assert cell.mergeable_state == "dirty"
    assert cell.escalation_target == "merge_conflict"


@pytest.mark.parametrize(
    ("changes", "target"),
    [
        ({"mergeable_state": "dirty"}, "merge_conflict"),
        ({"ci_conclusion": "failure"}, "failing_ci"),
        ({"alerts": (ALERT,)}, "pr_review_comments"),
        ({"trusted_feedback": True}, "pr_review_comments"),
        ({}, None),
        ({"mergeable_state": "dirty", "ci_conclusion": "failure"}, "merge_conflict"),
    ],
    ids=[
        "conflict",
        "failing CI",
        "final alerts",
        "trusted feedback",
        "clean",
        "conflict wins over failing CI",
    ],
)
def test_escalation_target(changes: dict[str, Any], target: str | None) -> None:
    cell = _cell(_row(replace(GREEN, **changes)))
    assert cell is not None
    assert cell.escalation_target == target


def test_alerts_not_final_do_not_escalate() -> None:
    cell = _cell(_row(replace(GREEN, alerts=(ALERT,), alerts_final=False)))
    assert cell is not None
    assert cell.escalation_target is None


def test_label_only_cell_has_no_escalation_target() -> None:
    cell = _cell(_row(None, (S99,)))
    assert cell is not None
    assert cell.escalation_target is None
    assert cell.mergeable_state is None


@pytest.mark.parametrize(
    ("settings", "options", "bot_on"),
    [
        (BOT_ON, HubOptions(), True),
        (Settings({}), HubOptions(), False),
        (
            Settings({"launch": {"bot": True}, "repos": {"repo": {"bot": False}}}),
            HubOptions(),
            False,
        ),
        (BOT_ON, HubOptions(no_launch=True), False),
    ],
    ids=["bot on", "bot off", "repo off", "no-launch"],
)
@pytest.mark.parametrize(
    ("health", "labels"),
    [
        (GREEN, (S10,)),
        (replace(NO_PR, ci_conclusion="failure"), (S10,)),
        (None, (S99,)),
    ],
    ids=["open PR", "no PR", "label only"],
)
def test_bot_on(
    settings: Settings,
    options: HubOptions,
    bot_on: bool,
    health: PrHealth | None,
    labels: tuple[str, ...],
) -> None:
    ctx = replace(CTX, settings=settings, options=options)
    cell = _cell(_row(health, labels, ctx=ctx))
    assert cell is not None
    assert cell.bot_on is bot_on
