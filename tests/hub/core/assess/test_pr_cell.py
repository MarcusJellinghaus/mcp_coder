"""Tests for hub.core.assess.pr_cell: ``PrCellContributor`` and its helpers."""

from __future__ import annotations

import inspect
from dataclasses import replace
from typing import Any

import pytest

from mcp_coder.hub.core.assess.base import assess_row
from mcp_coder.hub.core.assess.pr_cell import (
    PrCell,
    PrCellContributor,
    PrFlag,
    health_flags,
    is_held,
    merge_ready,
)
from mcp_coder.hub.core.assess.status import StatusContributor
from mcp_coder.hub.core.model import Fact
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.sources.pr_health import PR
from mcp_coder.mcp_workspace_github import ConversationCommentData
from mcp_coder.workflows.pr_health.assess import PrHealth
from tests.hub.builders import NOW, make_issue, make_row_facts
from tests.hub.core.assess.pr_cell_rows import (
    ALERT,
    BLOCKED,
    CTX,
    GREEN,
    NO_PR,
    S07,
    S10,
    S71,
    S99,
    S99F,
    pr_cell_of,
    pr_facts,
    pr_row,
)

BOT_ON = Settings({"launch": {"bot": True}, "repos": {"repo": {"bot": True}}})


def _comment(author: str) -> ConversationCommentData:
    return {
        "author": author,
        "body": "y",
        "id": 1,
        "created_at": "2026-01-01T00:00:00Z",
        "author_association": "NONE",
    }


def test_contributor_spec() -> None:
    contributor = PrCellContributor()
    assert (contributor.name, contributor.order) == ("pr_cell", 110)


CI_PASSED = PrFlag("CI passed", "CI runs on the head: success")
CI_RUNNING = {"ci_status": "in_progress", "ci_conclusion": None}
CI_FAILURE = {"ci_conclusion": "failure"}
NEWER = "trusted, newer than the last review round"
WATERMARK = "2024-06-01T00:00:00+00:00"


def test_green_pr_has_only_ci_passed() -> None:
    cell = pr_cell_of(pr_row(GREEN))
    assert cell is not None
    assert cell.flags == (CI_PASSED,)


@pytest.mark.parametrize(
    ("changes", "labels", "flags"),
    [
        (
            {"mergeable_state": "dirty"},
            (S71,),
            (
                PrFlag("merge conflict", "GitHub mergeable_state: dirty", "conflict"),
                CI_PASSED,
            ),
        ),
        (
            CI_FAILURE,
            (S10,),
            (PrFlag("CI failing", "CI runs on the head: failure"),),
        ),
        (
            CI_RUNNING,
            (S10,),
            (PrFlag("CI running", "CI runs on the head: not all completed"),),
        ),
        (
            {"mergeable_state": "behind"},
            (S10,),
            (
                PrFlag(
                    "behind base",
                    "GitHub mergeable_state: behind — the head is out of date"
                    " with the base",
                ),
                CI_PASSED,
            ),
        ),
        (
            {"mergeable_state": "blocked"},
            (S10,),
            (
                PrFlag(
                    "blocked",
                    "branch protection: a required review or check is missing",
                ),
                CI_PASSED,
            ),
        ),
        (
            {"mergeable_state": "unstable"},
            (S10,),
            (PrFlag("unstable", "a non-required check is not passing"), CI_PASSED),
        ),
        (
            {"mergeable_state": "unknown"},
            (S10,),
            (
                PrFlag(
                    "mergeability pending", "GitHub is still computing mergeability"
                ),
                CI_PASSED,
            ),
        ),
        (
            {"draft": True},
            (S10,),
            (PrFlag("draft", "draft pull request"), CI_PASSED),
        ),
        (
            {"alerts": (ALERT, ALERT)},
            (S10,),
            (
                PrFlag(
                    "code-scanning alerts", "2 open code-scanning alert(s)", "2 alerts"
                ),
                CI_PASSED,
            ),
        ),
        (
            {"trusted_threads": 2},
            (S10,),
            (PrFlag("unresolved threads", "2 trusted", "2 threads"), CI_PASSED),
        ),
        (
            {"trusted_changes_requested": 1, "review_watermark": WATERMARK},
            (S10,),
            (
                PrFlag("changes requested", f"1 {NEWER}", "1 changes requested"),
                CI_PASSED,
            ),
        ),
        (
            {"trusted_comments": 4, "review_watermark": WATERMARK},
            (S10,),
            (PrFlag("comments", f"4 {NEWER}", "4 comments"), CI_PASSED),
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
            (
                PrFlag("untrusted feedback", "from @alice, @bob — review manually"),
                CI_PASSED,
            ),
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
            (
                PrFlag(
                    "untrusted PR author",
                    "@stranger: alerts and review comments not checked",
                ),
                CI_PASSED,
            ),
        ),
        (
            {"approved": True},
            (S10,),
            (CI_PASSED, PrFlag("approved", "approved by a trusted reviewer")),
        ),
        (
            {},
            (S99F,),
            (PrFlag("merge failed", "label status-99f:merge-failed"), CI_PASSED),
        ),
        ({}, (S99,), (PrFlag("merged", "label status-99:merged"), CI_PASSED)),
    ],
    ids=[
        "merge conflict",
        "CI failing",
        "CI running",
        "behind base",
        "blocked",
        "unstable",
        "mergeability pending",
        "draft",
        "alerts",
        "unresolved threads",
        "changes requested",
        "comments",
        "untrusted feedback",
        "untrusted PR author",
        "approved",
        "merge failed",
        "merged",
    ],
)
def test_flag(
    changes: dict[str, Any],
    labels: tuple[str, ...],
    flags: tuple[PrFlag, ...],
) -> None:
    cell = pr_cell_of(pr_row(replace(GREEN, **changes), labels))
    assert cell is not None
    assert cell.flags == flags


@pytest.mark.parametrize("state", ["blocked", "unstable"])
@pytest.mark.parametrize("ci", [CI_RUNNING, CI_FAILURE], ids=["running", "failing"])
def test_blocked_and_unstable_shown_while_ci_busy(
    state: str, ci: dict[str, Any]
) -> None:
    health = replace(GREEN, mergeable_state=state, **ci)
    assert state in [flag.text for flag in health_flags(health)]


@pytest.mark.parametrize(
    ("count", "runs"),
    [
        (1, "1 CI run on the head"),
        (3, "3 CI runs on the head"),
        (None, "CI runs on the head"),
    ],
    ids=["one", "three", "unknown"],
)
@pytest.mark.parametrize(
    ("ci", "text", "verdict"),
    [
        ({}, "CI passed", "success"),
        (CI_FAILURE, "CI failing", "failure"),
        (CI_RUNNING, "CI running", "not all completed"),
    ],
    ids=["passed", "failing", "running"],
)
def test_ci_sources_count_the_runs(
    count: int | None, runs: str, ci: dict[str, Any], text: str, verdict: str
) -> None:
    health = replace(GREEN, ci_run_count=count, **ci)
    sources = {flag.text: flag.source for flag in health_flags(health)}
    assert sources[text] == f"{runs}: {verdict}"


@pytest.mark.parametrize(
    ("state", "text"),
    [("behind", "behind base"), ("blocked", "blocked"), ("unstable", "unstable")],
)
def test_state_flags_hidden_on_a_draft(state: str, text: str) -> None:
    texts = [flag.text for flag in health_flags(replace(GREEN, mergeable_state=state))]
    assert text in texts
    draft = replace(GREEN, mergeable_state=state, draft=True)
    assert [flag.text for flag in health_flags(draft)] == ["draft", "CI passed"]


def test_mergeability_pending_shows_on_a_draft() -> None:
    health = replace(GREEN, mergeable_state="unknown", draft=True)
    assert [flag.text for flag in health_flags(health)] == [
        "draft",
        "mergeability pending",
        "CI passed",
    ]


@pytest.mark.parametrize(
    ("watermark", "dated"),
    [(WATERMARK, NEWER), (None, "trusted")],
    ids=["watermark", "no-watermark"],
)
def test_review_counts_split_into_three_flags(
    watermark: str | None, dated: str
) -> None:
    """Only a watermark makes the counts "newer than the last review round"."""
    health = replace(
        GREEN,
        trusted_feedback=True,
        trusted_threads=3,
        trusted_changes_requested=1,
        trusted_comments=2,
        review_watermark=watermark,
    )
    assert health_flags(health)[:-1] == [
        PrFlag("changes requested", f"1 {dated}", "1 changes requested"),
        PrFlag("unresolved threads", "3 trusted", "3 threads"),
        PrFlag("comments", f"2 {dated}", "2 comments"),
    ]


def test_pr_row_comments_say_newer_than_marked_handled() -> None:
    """Without an issue the watermark is the handled mark; it filters comments only."""
    health = replace(
        GREEN,
        issue_number=None,
        trusted_feedback=True,
        trusted_changes_requested=1,
        trusted_comments=2,
        review_watermark=WATERMARK,
    )
    assert health_flags(health)[:-1] == [
        PrFlag("changes requested", "1 trusted", "1 changes requested"),
        PrFlag("comments", "2 trusted, newer than marked handled", "2 comments"),
    ]


@pytest.mark.parametrize("counts", [(0, 0, 0), (None, None, None)])
def test_no_review_flags_without_counts(counts: tuple[int | None, ...]) -> None:
    threads, changes, comments = counts
    health = replace(
        GREEN,
        trusted_feedback=True,
        trusted_threads=threads,
        trusted_changes_requested=changes,
        trusted_comments=comments,
    )
    assert health_flags(health) == [CI_PASSED]


def test_no_auto_merge_flag() -> None:
    cell = pr_cell_of(pr_row(GREEN, auto_merge=True))
    assert cell is not None
    assert cell.flags == (CI_PASSED,)
    assert len(inspect.signature(health_flags).parameters) == 1


def test_alerts_not_final_give_no_flag() -> None:
    cell = pr_cell_of(pr_row(replace(GREEN, alerts=(ALERT,), alerts_final=False)))
    assert cell is not None
    assert cell.flags == (CI_PASSED,)


def test_flags_keep_table_order() -> None:
    health = replace(
        GREEN,
        mergeable_state="dirty",
        ci_conclusion="failure",
        trusted_feedback=True,
        trusted_threads=1,
        trusted_changes_requested=1,
        trusted_comments=1,
        approved=True,
    )
    cell = pr_cell_of(pr_row(health, (S99F,), auto_merge=True))
    assert cell is not None
    assert [flag.text for flag in cell.flags] == [
        "merge failed",
        "merge conflict",
        "CI failing",
        "changes requested",
        "unresolved threads",
        "comments",
        "approved",
    ]


def test_full_flag_order() -> None:
    health = replace(
        GREEN,
        mergeable_state="unknown",
        draft=True,
        alerts=(ALERT,),
        trusted_threads=1,
        trusted_changes_requested=1,
        trusted_comments=1,
        untrusted_feedback=(_comment("eve"),),
        author_trusted=False,
        approved=True,
    )
    assert [flag.text for flag in health_flags(health)] == [
        "untrusted PR author",
        "untrusted feedback",
        "code-scanning alerts",
        "changes requested",
        "unresolved threads",
        "comments",
        "draft",
        "mergeability pending",
        "CI passed",
        "approved",
    ]


def test_all_fields_from_full_health() -> None:
    cell = pr_cell_of(pr_row(replace(GREEN, draft=True)))
    assert cell == PrCell(
        number=518,
        url="https://github.com/owner/repo/pull/518",
        branch="1-feature",
        head_sha="abc123",
        base_branch="main",
        draft=True,
        flags=(PrFlag("draft", "draft pull request"), CI_PASSED),
        merge_ready=False,
        mergeable_state="clean",
        escalation_target=None,
        bot_on=False,
    )


def test_context_rows_get_the_cell() -> None:
    row = pr_row(GREEN, selected_by=("all_open",))
    assert row.context is True
    cell = pr_cell_of(row)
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
    assert pr_cell_of(pr_row(health)) == PrCell(
        branch="1-feature",
        flags=(PrFlag("CI failing", "CI runs on the head: failure"),),
        escalation_target="failing_ci",
    )


def test_no_pr_ci_running() -> None:
    health = PrHealth(
        1,
        branch="1-feature",
        branch_status="linked",
        ci_status="in_progress",
    )
    assert pr_cell_of(pr_row(health)) == PrCell(
        branch="1-feature",
        flags=(PrFlag("CI running", "CI runs on the head: not all completed"),),
    )


def test_no_pr_ci_green_gives_no_cell() -> None:
    health = PrHealth(
        1,
        branch="1-feature",
        branch_status="linked",
        ci_status="completed",
        ci_conclusion="success",
    )
    assert pr_cell_of(pr_row(health)) is None


@pytest.mark.parametrize(
    ("labels", "shown"),
    [((S10,), True), ((S07,), False), ((), False)],
    ids=["status-10", "status-07", "no status"],
)
@pytest.mark.parametrize("branch_status", ["ambiguous", "not_found"])
def test_branch_not_resolved(
    branch_status: str, labels: tuple[str, ...], shown: bool
) -> None:
    row = pr_row(PrHealth(1, branch_status=branch_status), labels)
    assert pr_cell_of(row) is None
    assert (f"no PR: branch {branch_status}" in row.why) is shown


def test_merged_without_pr_fact() -> None:
    assert pr_cell_of(pr_row(None, (S99,))) == PrCell(
        flags=(PrFlag("merged", "label status-99:merged"),)
    )


def test_no_pr_fact_and_no_label_flag_gives_no_cell() -> None:
    assert pr_cell_of(pr_row(None)) is None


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
    assert pr_cell_of(row) is None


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
    assert is_held(pr_facts(GREEN, (S10, "Blocked")), CTX) is True
    assert is_held(pr_facts(GREEN, (S10,)), CTX) is False


@pytest.mark.parametrize(("labels", "ready"), [((S10,), True), ((S10, BLOCKED), False)])
def test_cell_merge_ready_respects_held(labels: tuple[str, ...], ready: bool) -> None:
    cell = pr_cell_of(pr_row(GREEN, labels))
    assert cell is not None
    assert cell.merge_ready is ready


def test_open_pr_cell_carries_mergeable_state() -> None:
    cell = pr_cell_of(pr_row(replace(GREEN, mergeable_state="dirty"), (S71,)))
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
    cell = pr_cell_of(pr_row(replace(GREEN, **changes)))
    assert cell is not None
    assert cell.escalation_target == target


def test_alerts_not_final_do_not_escalate() -> None:
    cell = pr_cell_of(pr_row(replace(GREEN, alerts=(ALERT,), alerts_final=False)))
    assert cell is not None
    assert cell.escalation_target is None


def test_label_only_cell_has_no_escalation_target() -> None:
    cell = pr_cell_of(pr_row(None, (S99,)))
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
    cell = pr_cell_of(pr_row(health, labels, ctx=ctx))
    assert cell is not None
    assert cell.bot_on is bot_on
