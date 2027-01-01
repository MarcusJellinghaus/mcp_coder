"""Bot workflow per status label (pure data) and its derived lookups.

This module defines the workflow state machine configuration:
- WorkflowConfig: TypedDict describing workflow execution parameters
- WORKFLOW_MAPPING: Maps status labels to workflow configurations
- STEP_OF_LABEL, DISPATCH_OF_STEP, BUSY_OF_STEP: lookups between status
  labels and workflow steps, derived from WORKFLOW_MAPPING
- ISSUE_ANALYSIS_STEPS, ISSUE_ANALYSIS_DISPATCH_LABELS: the issue-analysis
  steps and their dispatch labels
- first_workflow_label: the first label of a list that has a workflow

The workflow mapping connects GitHub issue status labels to:
- The workflow type to execute (create-plan, implement, create-pr,
  review-plan, review-implementation, fix-conflict, fix-ci, analyse-issue,
  analyse-issue-auto)
- The branch strategy (main for planning and issue analysis, from_issue for
  the workflows that run on the issue's branch)
- The next status label to apply after dispatch

Label names must match those defined in config/labels.json.
Uses GitHub API label names directly (not internal_ids) for simpler code.
"""

from collections.abc import Iterable
from typing import TypedDict


class WorkflowConfig(TypedDict):
    """Configuration for a single workflow stage.

    Attributes:
        workflow: Workflow type to execute ("create-plan", "implement", "create-pr")
        branch_strategy: How to determine branch ("main" or "from_issue")
        next_label: Status label to apply after successful dispatch
    """

    workflow: str
    branch_strategy: str
    next_label: str


__all__ = [
    "WorkflowConfig",
    "WORKFLOW_MAPPING",
    "STEP_OF_LABEL",
    "DISPATCH_OF_STEP",
    "BUSY_OF_STEP",
    "ISSUE_ANALYSIS_STEPS",
    "ISSUE_ANALYSIS_DISPATCH_LABELS",
    "first_workflow_label",
]

# Workflow configuration mapping
# IMPORTANT: Label names must match those defined in config/labels.json
# Uses GitHub API label names directly (not internal_ids) for simpler code
WORKFLOW_MAPPING: dict[str, WorkflowConfig] = {
    "status-02:awaiting-planning": {
        "workflow": "create-plan",
        "branch_strategy": "main",
        "next_label": "status-03:planning",
    },
    "status-05:plan-ready": {
        "workflow": "implement",
        "branch_strategy": "from_issue",
        "next_label": "status-06:implementing",
    },
    "status-08:ready-pr": {
        "workflow": "create-pr",
        "branch_strategy": "from_issue",
        "next_label": "status-09:pr-creating",
    },
    "status-14:plan-review-bot": {
        "workflow": "review-plan",
        "branch_strategy": "from_issue",
        "next_label": "status-14i:plan-reviewing",
    },
    "status-17:code-review-bot": {
        "workflow": "review-implementation",
        "branch_strategy": "from_issue",
        "next_label": "status-17i:code-reviewing",
    },
    "status-71:merge-conflict": {
        "workflow": "fix-conflict",
        "branch_strategy": "from_issue",
        "next_label": "status-72:fixing-merge-conflict",
    },
    "status-81:failing-ci": {
        "workflow": "fix-ci",
        "branch_strategy": "from_issue",
        "next_label": "status-82:fixing-ci",
    },
    "status-11:issue-analysis-bot": {
        "workflow": "analyse-issue",
        "branch_strategy": "main",
        "next_label": "status-11i:issue-analysing",
    },
    "status-11a:issue-analysis-auto-bot": {
        "workflow": "analyse-issue-auto",
        "branch_strategy": "main",
        "next_label": "status-11ai:issue-analysing-auto",
    },
}

STEP_OF_LABEL: dict[str, str] = {
    **{label: config["workflow"] for label, config in WORKFLOW_MAPPING.items()},
    **{
        config["next_label"]: config["workflow"] for config in WORKFLOW_MAPPING.values()
    },
}
"""Dispatch label and busy label -> workflow step."""

DISPATCH_OF_STEP: dict[str, str] = {
    config["workflow"]: label for label, config in WORKFLOW_MAPPING.items()
}
"""Workflow step -> dispatch label."""

BUSY_OF_STEP: dict[str, str] = {
    config["workflow"]: config["next_label"] for config in WORKFLOW_MAPPING.values()
}
"""Workflow step -> busy label (``next_label``)."""

ISSUE_ANALYSIS_STEPS: tuple[str, ...] = ("analyse-issue", "analyse-issue-auto")
"""Workflow steps that analyse an issue (``/analyse`` and ``/analyse_auto``)."""

ISSUE_ANALYSIS_DISPATCH_LABELS: frozenset[str] = frozenset(
    DISPATCH_OF_STEP[step] for step in ISSUE_ANALYSIS_STEPS
)
"""Dispatch labels of the issue-analysis steps."""


def first_workflow_label(labels: Iterable[str]) -> str | None:
    """Return the first label that is a key of WORKFLOW_MAPPING, or None."""
    return next((label for label in labels if label in WORKFLOW_MAPPING), None)
