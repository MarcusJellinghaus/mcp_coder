"""Definitions of the create_pr workflow: labels, step texts and phase A's result."""

from dataclasses import dataclass, replace

from mcp_coder.workflow_utils.runtime import WorkflowDefinition
from mcp_coder.workflows.create_pr.helpers import PR_CREATION_LABEL

FAILURE_LABELS = {
    "general": "pr_creating_failed",
    "timeout": "pr_creating_timeout",
    "mcp_unavailable": "pr_creating_mcp",
}

STEP_TEXTS = {
    "resume": (
        f"{PR_CREATION_LABEL}: PR #{{number}} already exists"
        " - resuming at post-creation checks"
    ),
    "prerequisites": f"{PR_CREATION_LABEL} step 1/5: Checking prerequisites...",
    "summary": f"{PR_CREATION_LABEL} step 2/5: Generating PR summary...",
    "create": f"{PR_CREATION_LABEL} step 5/5: Creating pull request...",
    "post_creation": f"{PR_CREATION_LABEL}: post-creation checks",
}


@dataclass(frozen=True)
class PhaseAResult:
    """Result of phase A, handed to phase B.

    Not an ``int``, so the runtime treats it as success.

    Attributes:
        issue_number: Issue the PR closes, if known; phase B labels it.
    """

    issue_number: int | None


PHASE_A = WorkflowDefinition(
    display_name="PR Creation",
    busy_label_id="pr_creating",
    failure_labels=FAILURE_LABELS,
    step_texts=STEP_TEXTS,
)
"""Phase A (prerequisites → PR creation): a crash sets ``pr_creating_failed``."""

PHASE_B = replace(PHASE_A, crash_label_id="pr_created")
"""Phase B (post-creation checks): the PR exists, so a crash sets ``pr_created``."""
