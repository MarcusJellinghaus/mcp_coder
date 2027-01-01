"""Tests for config.workflow_mapping: ``WORKFLOW_MAPPING`` and its lookups."""

from mcp_coder.config.workflow_mapping import (
    BUSY_OF_STEP,
    DISPATCH_OF_STEP,
    ISSUE_ANALYSIS_DISPATCH_LABELS,
    ISSUE_ANALYSIS_STEPS,
    STEP_OF_LABEL,
    WORKFLOW_MAPPING,
    first_workflow_label,
)

PLAN_READY = "status-05:plan-ready"
IMPLEMENTING = "status-06:implementing"
CODE_REVIEW = "status-07:code-review"


def test_step_tables_from_workflow_mapping() -> None:
    assert STEP_OF_LABEL[PLAN_READY] == "implement"
    assert STEP_OF_LABEL[IMPLEMENTING] == "implement"
    assert DISPATCH_OF_STEP["implement"] == PLAN_READY
    assert BUSY_OF_STEP["implement"] == IMPLEMENTING
    assert CODE_REVIEW not in STEP_OF_LABEL


def test_analyse_issue_entry() -> None:
    assert WORKFLOW_MAPPING["status-11:issue-analysis-bot"] == {
        "workflow": "analyse-issue",
        "branch_strategy": "main",
        "next_label": "status-11i:issue-analysing",
    }
    assert DISPATCH_OF_STEP["analyse-issue"] == "status-11:issue-analysis-bot"
    assert BUSY_OF_STEP["analyse-issue"] == "status-11i:issue-analysing"
    assert STEP_OF_LABEL["status-11i:issue-analysing"] == "analyse-issue"


def test_analyse_issue_auto_entry() -> None:
    assert WORKFLOW_MAPPING["status-11a:issue-analysis-auto-bot"] == {
        "workflow": "analyse-issue-auto",
        "branch_strategy": "main",
        "next_label": "status-11ai:issue-analysing-auto",
    }
    assert DISPATCH_OF_STEP["analyse-issue-auto"] == (
        "status-11a:issue-analysis-auto-bot"
    )
    assert BUSY_OF_STEP["analyse-issue-auto"] == "status-11ai:issue-analysing-auto"
    assert STEP_OF_LABEL["status-11a:issue-analysis-auto-bot"] == ("analyse-issue-auto")
    assert STEP_OF_LABEL["status-11ai:issue-analysing-auto"] == "analyse-issue-auto"


def test_issue_analysis_steps_and_dispatch_labels() -> None:
    assert ISSUE_ANALYSIS_STEPS == ("analyse-issue", "analyse-issue-auto")
    assert sorted(ISSUE_ANALYSIS_DISPATCH_LABELS) == [
        "status-11:issue-analysis-bot",
        "status-11a:issue-analysis-auto-bot",
    ]


def test_every_mapping_label_maps_to_its_step() -> None:
    for label, config in WORKFLOW_MAPPING.items():
        step = config["workflow"]
        assert STEP_OF_LABEL[label] == step
        assert STEP_OF_LABEL[config["next_label"]] == step
        assert DISPATCH_OF_STEP[step] == label
        assert BUSY_OF_STEP[step] == config["next_label"]


def test_lookups_cover_exactly_the_mapping() -> None:
    steps = {config["workflow"] for config in WORKFLOW_MAPPING.values()}
    labels = set(WORKFLOW_MAPPING) | {
        config["next_label"] for config in WORKFLOW_MAPPING.values()
    }
    assert set(STEP_OF_LABEL) == labels
    assert set(DISPATCH_OF_STEP) == steps
    assert set(BUSY_OF_STEP) == steps


def test_first_workflow_label_follows_input_order() -> None:
    assert first_workflow_label(["status-08:ready-pr", PLAN_READY]) == (
        "status-08:ready-pr"
    )
    assert first_workflow_label([PLAN_READY, "status-08:ready-pr"]) == PLAN_READY


def test_first_workflow_label_skips_other_labels() -> None:
    assert first_workflow_label(["bug", IMPLEMENTING, PLAN_READY]) == PLAN_READY


def test_first_workflow_label_without_match() -> None:
    assert first_workflow_label(["bug", CODE_REVIEW]) is None
    assert first_workflow_label([]) is None
