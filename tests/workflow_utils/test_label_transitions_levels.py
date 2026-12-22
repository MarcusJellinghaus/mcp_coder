"""Level of the shared ``Successfully updated issue #N label:`` line.

``update_workflow_label`` logs at INFO by default; the workflows' final label
(``apply_final_label``) and failure label (``handle_workflow_failure``) raise it
to OUTPUT so it shows in the short run log.
"""

import logging
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.config.label_config import catalogue_from_config
from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflow_utils.failure_handling import (
    WorkflowFailure,
    handle_workflow_failure,
)
from mcp_coder.workflow_utils.label_transitions import (
    apply_final_label,
    update_workflow_label,
)

LABEL_TRANSITIONS = "mcp_coder.workflow_utils.label_transitions"
FAILURE_HANDLING = "mcp_coder.workflow_utils.failure_handling"

MOCK_LABELS_CONFIG: dict[str, Any] = {
    "workflow_labels": [
        {
            "internal_id": "implementing",
            "name": "status-06:implementing",
            "color": "bfdbfe",
            "description": "Code being written",
            "category": "bot_busy",
            "default": True,
        },
        {
            "internal_id": "code_review",
            "name": "status-07:code-review",
            "color": "f59e0b",
            "description": "Implementation complete",
            "category": "human_action",
        },
        {
            "internal_id": "implementing_failed",
            "name": "status-u1:implementing-failed",
            "color": "f87171",
            "description": "Implementation failed",
            "category": "human_action",
            "failure": True,
        },
    ],
    "ignore_labels": [],
}

EXPECTED_SUCCESS = (
    "Successfully updated issue #5 label: status-06:implementing → "
    "status-07:code-review"
)
EXPECTED_FAILURE = (
    "Successfully updated issue #5 label: status-06:implementing → "
    "status-u1:implementing-failed"
)


@pytest.fixture
def issue_manager() -> Iterator[MagicMock]:
    """IssueManager mock whose label transition succeeds, with fixed labels."""
    manager = MagicMock()
    manager.project_dir = None
    manager.transition_issue_label.return_value = True
    with patch(
        f"{LABEL_TRANSITIONS}.load_label_catalogue",
        return_value=catalogue_from_config(MOCK_LABELS_CONFIG),
    ):
        yield manager


def _label_records(caplog: pytest.LogCaptureFixture) -> list[logging.LogRecord]:
    return [
        r
        for r in caplog.records
        if r.getMessage().startswith("Successfully updated issue #")
    ]


class TestLabelLineLevel:
    """The success line's level follows the caller."""

    def test_default_level_is_info(
        self, issue_manager: MagicMock, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Without ``log_level`` the line is logged at INFO."""
        caplog.set_level(logging.DEBUG)

        result = update_workflow_label(
            issue_manager, "implementing", "code_review", validated_issue_number=5
        )

        assert result is True
        records = _label_records(caplog)
        assert len(records) == 1
        assert records[0].levelno == logging.INFO
        assert records[0].getMessage() == EXPECTED_SUCCESS

    def test_explicit_level_is_used(
        self, issue_manager: MagicMock, caplog: pytest.LogCaptureFixture
    ) -> None:
        """``log_level=OUTPUT`` logs the same text at OUTPUT."""
        caplog.set_level(logging.DEBUG)

        update_workflow_label(
            issue_manager,
            "implementing",
            "code_review",
            validated_issue_number=5,
            log_level=OUTPUT,
        )

        records = _label_records(caplog)
        assert len(records) == 1
        assert records[0].levelno == OUTPUT
        assert records[0].getMessage() == EXPECTED_SUCCESS

    def test_apply_final_label_logs_at_output(
        self,
        issue_manager: MagicMock,
        tmp_path: Path,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """The workflows' final label line is logged at OUTPUT."""
        caplog.set_level(logging.DEBUG)

        with patch(f"{LABEL_TRANSITIONS}.IssueManager", return_value=issue_manager):
            rc = apply_final_label(tmp_path, "implementing", "code_review", 5)

        assert rc == 0
        records = _label_records(caplog)
        assert len(records) == 1
        assert records[0].levelno == OUTPUT
        assert records[0].getMessage() == EXPECTED_SUCCESS

    def test_handle_workflow_failure_logs_at_output(
        self,
        issue_manager: MagicMock,
        tmp_path: Path,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """The failure label line is logged at OUTPUT."""
        caplog.set_level(logging.DEBUG)
        failure = WorkflowFailure(
            category="implementing_failed", stage="task", message="boom"
        )

        with patch(f"{FAILURE_HANDLING}.IssueManager", return_value=issue_manager):
            handle_workflow_failure(
                failure,
                "comment",
                tmp_path,
                from_label_id="implementing",
                update_issue_labels=True,
                issue_number=5,
            )

        records = _label_records(caplog)
        assert len(records) == 1
        assert records[0].levelno == OUTPUT
        assert records[0].getMessage() == EXPECTED_FAILURE
