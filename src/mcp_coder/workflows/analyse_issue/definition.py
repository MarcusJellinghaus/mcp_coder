"""Definition, label constants and abort guard of the analyse-issue workflow.

Kept apart from the steps so ``steps.py`` and ``finish.py`` can import the
constants without an import cycle.
"""

import dataclasses
import logging

from mcp_coder.config.label_config import (
    build_label_lookups,
    get_labels_config_path,
    load_labels_config,
)
from mcp_coder.mcp_workspace_github import IssueManager
from mcp_coder.workflow_utils.runtime import RunContext, WorkflowDefinition

logger = logging.getLogger(__name__)

QUEUED_LABEL_ID = "issue_analysis_bot"
BUSY_LABEL_ID = "issue_analysing"
QUEUED_AUTO_LABEL_ID = "issue_analysis_auto_bot"
BUSY_AUTO_LABEL_ID = "issue_analysing_auto"
SUCCESS_LABEL_ID = "issue_your_turn"

ACCEPTED_LABEL_IDS: tuple[str, ...] = (
    "created",
    "analysed_awaiting_blocker",
    QUEUED_LABEL_ID,
    BUSY_LABEL_ID,
    QUEUED_AUTO_LABEL_ID,
    BUSY_AUTO_LABEL_ID,
    "issue_your_turn",
    "issue_analysis_failed",
    "issue_analysis_timeout",
    "issue_analysis_mcp",
)
"""Status label IDs a run may start from."""

_BOT_LABEL_IDS: tuple[str, ...] = (
    QUEUED_LABEL_ID,
    BUSY_LABEL_ID,
    QUEUED_AUTO_LABEL_ID,
    BUSY_AUTO_LABEL_ID,
)

COMMAND_SOURCE_LABEL_IDS: tuple[str, ...] = tuple(
    i for i in ACCEPTED_LABEL_IDS if i not in _BOT_LABEL_IDS
)
"""Status label IDs both commands accept: start statuses except queued and running."""

COMMAND_TARGET_LABEL_IDS: dict[str, str] = {
    "/analyse": QUEUED_LABEL_ID,
    "/analyse_auto": QUEUED_AUTO_LABEL_ID,
}
"""GitHub command -> status label ID it sets."""


def busy_label_name(label_id: str) -> str:
    """Return the GitHub label name of the busy label ``label_id`` from labels.json."""
    lookups = build_label_lookups(load_labels_config(get_labels_config_path()))
    return lookups["id_to_name"][label_id]


def still_busy(run: RunContext) -> bool:
    """Return True while the issue is open and still carries the run's busy label.

    Used as the abort report guard: an issue that was closed or moved to
    another status in the meantime gets no failure label and no comment. A
    failed read returns True, so the abort is reported as usual.

    Args:
        run: The run context.

    Returns:
        False only when the issue was read and is closed or not busy.
    """
    try:
        if run.issue_number is None:
            return True
        issue = IssueManager(run.project_dir).get_issue_or_raise(run.issue_number)
        busy_name = busy_label_name(run.definition.busy_label_id)
        return issue["state"] == "open" and busy_name in issue["labels"]
    except Exception:  # pylint: disable=broad-exception-caught
        logger.warning(
            "Issue #%s could not be read before reporting the abort",
            run.issue_number,
        )
        return True


ANALYSE_ISSUE = WorkflowDefinition(
    display_name="Issue analysis",
    busy_label_id=BUSY_LABEL_ID,
    failure_labels={
        "general": "issue_analysis_failed",
        "timeout": "issue_analysis_timeout",
        "mcp_unavailable": "issue_analysis_mcp",
    },
    step_texts={},
    abort_report_guard=still_busy,
)

ANALYSE_ISSUE_AUTO = dataclasses.replace(
    ANALYSE_ISSUE, busy_label_id=BUSY_AUTO_LABEL_ID
)
"""The ``--auto-approve`` mode: same workflow, its own busy label."""
