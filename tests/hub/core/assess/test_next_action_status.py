"""Tests for hub.core.assess.next_action: status, hold, bot, launch and turn rows."""

from __future__ import annotations

from dataclasses import replace

import pytest

from mcp_coder.hub.core.assess.base import RowDraft
from mcp_coder.hub.core.assess.jenkins_mismatch import (
    LAUNCH_BOT_OFF,
)
from mcp_coder.hub.core.assess.next_action import (
    ANSWER_OR_APPROVE,
    CLOSE_EPIC,
    MERGE_FAILED_READY_WHY,
    NO_ACTION,
    NO_STATUS_ACTION,
    PR_NOT_CHECKED_WHY,
    READY_TO_MERGE,
    REANALYSIS_WHY,
    REVIEW_FOLLOW_UP,
    WAITS_FOR_BOT_WHY,
)
from mcp_coder.hub.core.assess.status import NO_STATUS_REASON
from mcp_coder.hub.core.assess.turn import TURN_CELL, TURN_HOLD, TURN_ME, TURN_OTHERS
from mcp_coder.hub.core.assess.unowned import UNOWNED_REASON
from mcp_coder.hub.core.columns.basic import NEXT_ACTION_COLUMN
from mcp_coder.hub.core.cycles.interactive_launch import (
    LAUNCH_CAPACITY,
    LaunchCapacity,
)
from mcp_coder.hub.core.model import (
    AssessContext,
    Attention,
    Fact,
    IssueKey,
    LinkIndex,
    RowFacts,
)
from mcp_coder.hub.core.settings import Settings
from mcp_coder.workflows.pr_health.assess import PrHealth
from mcp_coder.workflows.vscodeclaude.types import (
    StatusRowKind,
)
from tests.hub.builders import (
    DEFAULT_REPO,
    NOW,
    FnContributor,
    make_context,
)
from tests.hub.core.assess.next_action_rows import (
    BLOCKER,
    BOT_ON,
    BUSY,
    CATALOGUE,
    KEY,
    OFF,
    ON,
    OTHER_BLOCKER,
    PR_GREEN,
    S01B,
    S02,
    S03,
    S04,
    S10,
    S11Q,
    S71,
    S81,
    S99,
    S99F,
    SUMMARY_OK,
    _ctx,
    _facts,
    _part,
    _row,
    _sessions,
)


@pytest.mark.parametrize(
    "labels", [("status-99:mystery",), (S02, S04)], ids=["unknown", "two"]
)
def test_fix_status_labels(labels: tuple[str, ...]) -> None:
    row = _row(_facts(labels))
    assert row.next_action == "fix status labels"
    assert row.attention is Attention.DARK_RED


@pytest.mark.parametrize(
    "labels", [(), ("bug",), ("wait",)], ids=["none", "other label", "held"]
)
def test_no_status_label(labels: tuple[str, ...]) -> None:
    row = _row(_facts(labels))
    assert row.next_action == NO_STATUS_ACTION
    assert row.attention is Attention.YELLOW
    assert NO_STATUS_REASON in row.attention_reasons


def test_held_by_label() -> None:
    row = _row(_facts((S04, "wait")))
    assert row.next_action == "on hold: label wait"
    assert row.attention is Attention.NONE


@pytest.mark.parametrize(
    ("blocker", "text"),
    [
        (BLOCKER, "on hold: blocked by #2"),
        (OTHER_BLOCKER, "on hold: blocked by #5 (owner/x)"),
    ],
    ids=["same repo", "other repo"],
)
def test_held_by_blocker(blocker: IssueKey, text: str) -> None:
    row = _row(_facts(blocked_by_open=1), _ctx(blockers=(blocker,)))
    assert row.next_action == text
    assert REANALYSIS_WHY not in row.why


def test_held_by_blocker_count_only() -> None:
    assert _row(_facts(blocked_by_open=2)).next_action == "on hold: blocked by 2"


def test_held_by_more_than_three_blockers_names_three_and_counts_the_rest() -> None:
    blockers = tuple((DEFAULT_REPO, n) for n in (2, 3, 4, 5, 6))
    row = _row(_facts(blocked_by_open=5), _ctx(blockers=blockers))
    assert row.next_action == "on hold: blocked by #2, #3, #4 +2"


def test_held_by_known_blockers_plus_count_only_remainder() -> None:
    blockers = ((DEFAULT_REPO, 2), (DEFAULT_REPO, 3))
    row = _row(_facts(blocked_by_open=4), _ctx(blockers=blockers))
    assert row.next_action == "on hold: blocked by #2, #3 +2"


def test_held_by_many_known_blockers_plus_remainder_counts_both() -> None:
    blockers = tuple((DEFAULT_REPO, n) for n in (2, 3, 4, 5))
    row = _row(_facts(blocked_by_open=6), _ctx(blockers=blockers))
    assert row.next_action == "on hold: blocked by #2, #3, #4 +3"


def test_awaiting_blocker_held_by_blocker_adds_reanalysis_why() -> None:
    row = _row(_facts((S01B,), blocked_by_open=1), _ctx(blockers=(BLOCKER,)))
    assert row.next_action == "on hold: blocked by #2"
    assert REANALYSIS_WHY in row.why


def test_awaiting_blocker_held_by_label_only_has_no_reanalysis_why() -> None:
    row = _row(_facts((S01B, "wait")))
    assert row.next_action == "on hold: label wait"
    assert REANALYSIS_WHY not in row.why


@pytest.mark.parametrize(
    ("assignees", "blocked_by_open", "extra", "text", "turn"),
    [
        (("me",), 0, (), ANSWER_OR_APPROVE, TURN_ME),
        ((), 0, (), ANSWER_OR_APPROVE, TURN_ME),
        (("alice",), 0, (), "waiting for @alice", TURN_OTHERS),
        (("me",), 1, (), ANSWER_OR_APPROVE, TURN_ME),
        (("me",), 0, ("wait",), "on hold: label wait", TURN_HOLD),
        (("me",), 1, ("wait",), "on hold: blocked by #2", TURN_HOLD),
    ],
    ids=["me", "nobody", "other", "me, open blocker", "wait", "wait and blocker"],
)
def test_issue_your_turn(
    assignees: tuple[str, ...],
    blocked_by_open: int,
    extra: tuple[str, ...],
    text: str,
    turn: str,
) -> None:
    row = _row(
        _facts((S11Q, *extra), assignees=assignees, blocked_by_open=blocked_by_open),
        _ctx(blockers=(BLOCKER,) if blocked_by_open else ()),
    )
    assert row.next_action == text
    assert row.cells.get(TURN_CELL) == turn


def test_issue_your_turn_with_one_live_session_keeps_session_text() -> None:
    row = _row(_facts((S11Q,), sessions=_sessions(_part())))
    assert row.next_action == "continue in VS Code"


def test_merged() -> None:
    assert _row(_facts((S99,), assignees=("other",))).next_action == "merged"


@pytest.mark.parametrize(
    ("label", "text"),
    [(S03, "bot: create-plan running"), (BUSY, "bot: running")],
    ids=["with step", "without step"],
)
def test_bot_running(label: str, text: str) -> None:
    assert _row(_facts((label,))).next_action == text


@pytest.mark.parametrize(
    ("settings", "why", "absent"),
    [
        (OFF, LAUNCH_BOT_OFF, WAITS_FOR_BOT_WHY),
        (BOT_ON, WAITS_FOR_BOT_WHY, LAUNCH_BOT_OFF),
    ],
    ids=["launch bot off", "launch bot on"],
)
def test_bot_queued(settings: Settings, why: str, absent: str) -> None:
    row = _row(_facts((S02,)), _ctx(settings=settings))
    assert row.next_action == "bot: queued"
    assert why in row.why
    assert absent not in row.why


def test_bot_queued_names_launch_bot_off_once() -> None:
    def waiting(_facts: RowFacts, _ctx: AssessContext, draft: RowDraft) -> None:
        draft.why.extend(["waiting for an executor", LAUNCH_BOT_OFF])

    row = _row(_facts((S02,)), extra=[FnContributor("jenkins_mismatch", 200, waiting)])
    assert row.next_action == "bot: queued"
    assert row.why.count(LAUNCH_BOT_OFF) == 1


CONFLICT = replace(PR_GREEN, mergeable_state="dirty")
FAILING = replace(PR_GREEN, ci_conclusion="failure")


@pytest.mark.parametrize(
    ("health", "text"),
    [
        (CONFLICT, "bot will resolve merge conflict"),
        (FAILING, "bot will fix failing CI"),
    ],
    ids=["conflict", "failing CI"],
)
def test_status_10_bot_fix_with_launch_bot_on(health: PrHealth, text: str) -> None:
    row = _row(_facts((S10,), pr=health), _ctx(settings=BOT_ON))
    assert row.next_action == text
    assert row.attention is Attention.YELLOW
    assert not any(line.startswith(LAUNCH_BOT_OFF) for line in row.why)


@pytest.mark.parametrize(
    ("health", "text", "label"),
    [
        (CONFLICT, "resolve merge conflict — Launch bot is off", S71),
        (FAILING, "fix failing CI — Launch bot is off", S81),
    ],
    ids=["conflict", "failing CI"],
)
def test_status_10_bot_fix_with_launch_bot_off(
    health: PrHealth, text: str, label: str
) -> None:
    row = _row(_facts((S10,), pr=health), _ctx(settings=OFF))
    assert row.next_action == text
    assert row.attention is Attention.RED
    lines = [line for line in row.why if line.startswith(LAUNCH_BOT_OFF)]
    assert len(lines) == 1
    assert label in lines[0]


@pytest.mark.parametrize("settings", [BOT_ON, OFF], ids=["bot on", "bot off"])
def test_status_10_review_feedback(settings: Settings) -> None:
    row = _row(
        _facts((S10,), pr=replace(PR_GREEN, trusted_feedback=True)),
        _ctx(settings=settings),
    )
    assert row.next_action == REVIEW_FOLLOW_UP
    assert row.attention is Attention.RED


def test_status_10_merge_ready() -> None:
    row = _row(_facts((S10,), pr=PR_GREEN))
    assert row.next_action == READY_TO_MERGE
    assert row.attention is Attention.NONE


def test_merge_failed_merge_ready() -> None:
    row = _row(_facts((S99F,), pr=PR_GREEN))
    assert row.next_action == READY_TO_MERGE
    assert MERGE_FAILED_READY_WHY in row.why
    assert row.attention is Attention.DARK_RED


@pytest.mark.parametrize("health", [CONFLICT, None], ids=["conflict", "no PR fact"])
def test_merge_failed_not_merge_ready_falls_through(health: PrHealth | None) -> None:
    row = _row(_facts((S99F,), pr=health))
    assert row.next_action != READY_TO_MERGE
    assert MERGE_FAILED_READY_WHY not in row.why


def test_held_merge_failed_keeps_hold_text() -> None:
    row = _row(_facts((S99F, "wait"), pr=PR_GREEN))
    assert row.next_action == "on hold: label wait"


def test_merge_failed_with_one_live_session_keeps_session_text() -> None:
    row = _row(_facts((S99F,), pr=PR_GREEN, sessions=_sessions(_part())))
    assert row.next_action == "continue in VS Code"


@pytest.mark.parametrize(
    ("health", "why"),
    [
        (replace(PR_GREEN, ci_status="in_progress", ci_conclusion=None), "CI running"),
        (
            replace(PR_GREEN, mergeable_state="unknown"),
            "GitHub is still computing mergeability",
        ),
        (replace(PR_GREEN, draft=True), "PR is a draft"),
        (
            replace(PR_GREEN, mergeable_state="blocked"),
            "PR not merge-ready (mergeable state: blocked)",
        ),
        (
            PrHealth(1, branch="1-feature", branch_status="linked", ci_status="none"),
            "no open PR",
        ),
        (
            PrHealth(1, branch_status="not_found"),
            "no open PR",
        ),
        (None, PR_NOT_CHECKED_WHY),
    ],
    ids=[
        "CI running",
        "unknown",
        "draft",
        "blocked",
        "no PR",
        "checked, no branch",
        "no PR fact",
    ],
)
def test_status_10_waiting_for_merge(health: PrHealth | None, why: str) -> None:
    row = _row(_facts((S10,), assignees=("alice",), pr=health))
    assert row.next_action == "waiting for merge"
    assert why in row.why
    if health is None:
        assert "no open PR" not in row.why


BEHIND = replace(PR_GREEN, mergeable_state="behind")


@pytest.mark.parametrize(
    ("health", "settings", "text", "attention"),
    [
        (BEHIND, OFF, "behind base — update branch", Attention.RED),
        (
            replace(BEHIND, ci_status="in_progress", ci_conclusion=None),
            OFF,
            "behind base — update branch",
            Attention.RED,
        ),
        (
            replace(BEHIND, ci_conclusion="failure"),
            BOT_ON,
            "bot will fix failing CI",
            Attention.YELLOW,
        ),
    ],
    ids=["behind", "behind, CI running", "behind, failing CI"],
)
def test_status_10_behind_base(
    health: PrHealth, settings: Settings, text: str, attention: Attention
) -> None:
    row = _row(_facts((S10,), pr=health), _ctx(settings=settings))
    assert row.next_action == text
    assert row.attention is attention
    behind_reason = "PR #518: behind base" in row.attention_reasons
    assert behind_reason is (text == "behind base — update branch")


def test_held_status_10_with_conflict_keeps_hold_text() -> None:
    row = _row(_facts((S10, "wait"), pr=CONFLICT), _ctx(settings=BOT_ON))
    assert row.next_action == "on hold: label wait"


def test_status_10_with_one_live_session_keeps_session_text() -> None:
    row = _row(
        _facts((S10,), pr=CONFLICT, sessions=_sessions(_part())),
        _ctx(settings=BOT_ON),
    )
    assert row.next_action == "continue in VS Code"


@pytest.mark.parametrize(
    ("kind", "text", "attention"),
    [
        ("needs_branch", "link a branch", Attention.YELLOW),
        (
            "create_untrusted",
            "your turn: review only (untrusted body)",
            Attention.YELLOW,
        ),
    ],
)
def test_launch_row_kinds(kind: StatusRowKind, text: str, attention: Attention) -> None:
    row = _row(_facts(), _ctx(kind=kind))
    assert row.next_action == text
    assert row.attention is attention


@pytest.mark.parametrize(
    ("settings", "capacity", "text"),
    [
        (ON, None, "your turn: /x — session starts"),
        (ON, LaunchCapacity(3, 3), "queued: no free session slot"),
        (OFF, None, "your turn: /x"),
    ],
    ids=["on", "queued", "off"],
)
def test_create(settings: Settings, capacity: LaunchCapacity | None, text: str) -> None:
    global_facts = dict(SUMMARY_OK)
    if capacity is not None:
        global_facts[LAUNCH_CAPACITY] = Fact(capacity, NOW)
    row = _row(
        _facts(), _ctx(kind="create", settings=settings, global_facts=global_facts)
    )
    assert row.next_action == text
    assert row.attention is Attention.NONE


def test_assign_to_a_human() -> None:
    row = _row(_facts(assignees=()))
    assert row.next_action == "assign to a human"
    assert row.attention is Attention.YELLOW
    assert UNOWNED_REASON in row.attention_reasons


def test_your_turn() -> None:
    assert _row(_facts((S04,))).next_action == "your turn: /x"


def test_waiting_for_others() -> None:
    row = _row(_facts(assignees=["alice", "bob"]))
    assert row.next_action == "waiting for @alice, @bob"


def _epic_ctx(links: LinkIndex) -> AssessContext:
    return make_context(labels=CATALOGUE, global_facts=SUMMARY_OK, links=links)


@pytest.mark.parametrize(
    "links",
    [
        LinkIndex(is_parent=frozenset({KEY}), progress={KEY: (2, 5)}),
        LinkIndex(is_parent=frozenset({KEY})),
    ],
    ids=["open sub-issues", "no progress entry"],
)
def test_ignore_status_parent_with_open_sub_issues_has_no_action(
    links: LinkIndex,
) -> None:
    row = _row(_facts(("Epic", S04)), _epic_ctx(links))
    assert row.next_action == NO_ACTION
    assert row.attention is Attention.NONE


def test_ignore_status_parent_with_all_sub_issues_closed_says_close_the_epic() -> None:
    links = LinkIndex(is_parent=frozenset({KEY}), progress={KEY: (5, 5)})
    row = _row(_facts(("Epic", S04)), _epic_ctx(links))
    assert row.next_action == CLOSE_EPIC
    assert row.attention is Attention.YELLOW
    assert "all sub-issues closed" in row.attention_reasons


def test_ignore_status_non_parent_keeps_the_hold_text() -> None:
    row = _row(_facts(("Epic", S04)), _epic_ctx(LinkIndex()))
    assert row.next_action == "on hold: label Epic"


def test_ignore_status_context_row_gets_no_next_action() -> None:
    links = LinkIndex(is_parent=frozenset({KEY}), progress={KEY: (5, 5)})
    row = _row(_facts(("Epic", S04)), _epic_ctx(links), selected_by=("all_open",))
    assert row.context is True
    assert row.next_action == ""


def test_context_rows_get_no_next_action() -> None:
    row = _row(_facts(sessions=_sessions(_part())), selected_by=("all_open",))
    assert row.context is True
    assert row.next_action == ""
    assert row.why == ()


def test_why_lines() -> None:
    part = _part()
    row = _row(_facts(sessions=_sessions(part)))
    assert list(row.why) == part.assessment.to_explain().splitlines()


def test_next_action_tooltip_has_no_session_lines() -> None:
    row = _row(_facts(sessions=_sessions(_part())))
    tooltip = NEXT_ACTION_COLUMN.tooltip(row)
    assert tooltip is not None
    assert "Folder:" not in tooltip
    assert "VS Code:" not in tooltip
