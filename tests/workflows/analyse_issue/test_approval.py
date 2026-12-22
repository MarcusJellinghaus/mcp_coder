"""Tests for the pure approval decision of the analyse-issue auto mode."""

import dataclasses

import pytest

from mcp_coder.config.label_config import catalogue_from_config
from mcp_coder.workflows.analyse_issue import approval as approval_module
from mcp_coder.workflows.analyse_issue.approval import (
    ApprovalDecision,
    ApprovalFacts,
    approval_line,
    approval_targets,
    decide_approval,
)
from mcp_coder.workflows.analyse_issue.definition import SUCCESS_LABEL_ID
from tests.label_data import minimal_labels_config

TO_ID = "awaiting_planning"
BLOCKED_ID = "analysed_awaiting_blocker"

GOOD = ApprovalFacts(
    status_unchanged=True,
    dismissed=True,
    no_open_questions=True,
    answers_unchanged=True,
    title_unchanged=True,
    is_epic=False,
    blocked_by_open=0,
    author_trusted=True,
    checkout_changed=False,
    other_base_branch=False,
)


def test_all_good_without_blockers_goes_to_awaiting_planning() -> None:
    decision = decide_approval(GOOD, TO_ID, BLOCKED_ID)
    assert decision == ApprovalDecision(label_id=TO_ID, approved=True, reason=None)


def test_all_good_with_blockers_is_parked() -> None:
    facts = dataclasses.replace(GOOD, blocked_by_open=2)
    decision = decide_approval(facts, TO_ID, BLOCKED_ID)
    assert decision == ApprovalDecision(label_id=BLOCKED_ID, approved=True, reason=None)


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"dismissed": False}, "the review did not end with dismiss"),
        ({"no_open_questions": False}, "open questions remain"),
        ({"answers_unchanged": None}, "the comments could not be read again"),
        (
            {"answers_unchanged": False},
            "new or edited answers arrived during the run",
        ),
        ({"title_unchanged": False}, "the title changed during the run"),
        ({"is_epic": True}, "the issue is an Epic"),
        ({"blocked_by_open": None}, "the blocker state could not be read"),
        ({"author_trusted": False}, "the issue author is not trusted"),
        (
            {"checkout_changed": True},
            "the checkout changed during the analysis or could not be checked",
        ),
        ({"other_base_branch": True}, "the issue sets another base branch"),
    ],
)
def test_single_failing_condition_returns_your_turn_with_reason(
    changes: dict[str, object], reason: str
) -> None:
    facts = dataclasses.replace(GOOD, **changes)  # type: ignore[arg-type]
    decision = decide_approval(facts, TO_ID, BLOCKED_ID)
    assert decision == ApprovalDecision(
        label_id=SUCCESS_LABEL_ID, approved=False, reason=reason
    )


def test_first_failing_condition_wins() -> None:
    facts = dataclasses.replace(GOOD, no_open_questions=False, is_epic=True)
    decision = decide_approval(facts, TO_ID, BLOCKED_ID)
    assert decision.reason == "open questions remain"


def test_status_changed_sets_no_label_and_no_reason() -> None:
    facts = dataclasses.replace(
        GOOD, status_unchanged=False, dismissed=False, blocked_by_open=None
    )
    decision = decide_approval(facts, TO_ID, BLOCKED_ID)
    assert decision == ApprovalDecision(label_id=None, approved=False, reason=None)


def test_approval_targets_reads_promotions_of_your_turn() -> None:
    assert approval_targets() == (
        "awaiting_planning",
        "analysed_awaiting_blocker",
    )


def test_approval_targets_without_blocked_target_raises(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = minimal_labels_config()
    config["workflow_labels"].append(
        {
            "internal_id": SUCCESS_LABEL_ID,
            "name": "status-01y:your-turn",
            "color": "10b981",
            "description": "Your turn",
            "category": "human_action",
            "promotes_to": "status-02:awaiting-planning",
        }
    )
    monkeypatch.setattr(
        approval_module, "load_label_catalogue", lambda: catalogue_from_config(config)
    )
    with pytest.raises(ValueError, match="status-01y:your-turn has no"):
        approval_targets()


def test_approval_line_approved_without_blockers() -> None:
    decision = ApprovalDecision(label_id=TO_ID, approved=True, reason=None)
    line = approval_line(decision, "status-02:awaiting-planning", None)
    assert line == (
        "Approved automatically: status set to `status-02:awaiting-planning`."
    )


def test_approval_line_approved_with_blockers() -> None:
    decision = ApprovalDecision(label_id=BLOCKED_ID, approved=True, reason=None)
    line = approval_line(decision, "status-01b:analysed-awaiting-blocker", "#12, #34")
    assert line == (
        "Approved automatically: status set to "
        "`status-01b:analysed-awaiting-blocker`. Open blockers: #12, #34."
    )


def test_approval_line_not_approved() -> None:
    decision = ApprovalDecision(
        label_id=SUCCESS_LABEL_ID, approved=False, reason="open questions remain"
    )
    line = approval_line(decision, "status-11q:issue-your-turn", None)
    assert line == (
        "Not approved automatically: open questions remain; the issue is back with you."
    )


def test_approval_line_status_changed_is_none() -> None:
    decision = ApprovalDecision(label_id=None, approved=False, reason=None)
    assert approval_line(decision, "status-11q:issue-your-turn", "#1") is None
