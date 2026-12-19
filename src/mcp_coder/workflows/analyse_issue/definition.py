"""Definition and label constants of the analyse-issue workflow.

Kept apart from the steps so ``steps.py`` and ``finish.py`` can import the
constants without an import cycle.
"""

from mcp_coder.workflow_utils.runtime import WorkflowDefinition

BUSY_LABEL_ID = "issue_analysing"
SUCCESS_LABEL_ID = "issue_your_turn"

ACCEPTED_LABEL_IDS: tuple[str, ...] = (
    "created",
    "analysed_awaiting_blocker",
    "issue_analysis_bot",
    "issue_analysing",
    "issue_your_turn",
    "issue_analysis_failed",
    "issue_analysis_timeout",
    "issue_analysis_mcp",
)
"""Status label IDs a run may start from."""

ANALYSE_ISSUE = WorkflowDefinition(
    display_name="Issue analysis",
    busy_label_id=BUSY_LABEL_ID,
    failure_labels={
        "general": "issue_analysis_failed",
        "timeout": "issue_analysis_timeout",
        "mcp_unavailable": "issue_analysis_mcp",
    },
    step_texts={},
)
