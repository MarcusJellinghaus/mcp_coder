"""Tests for the shared ``require_formatter_config`` workflow step."""

from pathlib import Path
from unittest.mock import patch

import pytest

from mcp_coder.workflow_steps.commit import require_formatter_config
from mcp_coder.workflow_utils.failure_handling import WorkflowAbort
from mcp_coder.workflow_utils.runtime import RunContext, WorkflowDefinition

_CHECK = "mcp_coder.workflow_steps.commit.check_formatter_config"


def _run(project_dir: Path) -> RunContext:
    definition = WorkflowDefinition(
        display_name="Test",
        busy_label_id="busy",
        failure_labels={"general": "x"},
        step_texts={},
    )
    return RunContext(
        project_dir=project_dir,
        issue_number=1,
        provider="claude",
        mcp_config=None,
        settings_file=None,
        update_issue_labels=False,
        post_issue_comments=False,
        start_time=0.0,
        definition=definition,
    )


def test_valid_config_does_not_abort(tmp_path: Path) -> None:
    with patch(_CHECK, return_value=None) as check:
        require_formatter_config(
            _run(tmp_path), reason="config", stage="Formatter config"
        )

    check.assert_called_once_with(tmp_path, warn_legacy_key=True)


def test_config_error_raises_workflow_abort(tmp_path: Path) -> None:
    with (
        patch(_CHECK, return_value="No formatter declared") as check,
        pytest.raises(WorkflowAbort) as excinfo,
    ):
        require_formatter_config(
            _run(tmp_path), reason="config", stage="Formatter config"
        )

    check.assert_called_once_with(tmp_path, warn_legacy_key=True)
    assert excinfo.value.reason == "config"
    assert excinfo.value.stage == "Formatter config"
    assert excinfo.value.message == "No formatter declared"
