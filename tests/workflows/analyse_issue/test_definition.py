"""Tests for the definition and abort guard of the analyse-issue workflow."""

from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from mcp_coder.config.label_config import (
    build_label_lookups,
    get_labels_config_path,
    load_labels_config,
)
from mcp_coder.workflow_utils.runtime import RunContext
from mcp_coder.workflows.analyse_issue import definition
from mcp_coder.workflows.analyse_issue.definition import (
    ACCEPTED_LABEL_IDS,
    ANALYSE_ISSUE,
    BUSY_AUTO_LABEL_ID,
    BUSY_LABEL_ID,
    COMMAND_SOURCE_LABEL_IDS,
    QUEUED_AUTO_LABEL_ID,
    QUEUED_LABEL_ID,
    busy_label_name,
    still_busy,
)

ISSUE_NUMBER = 42

ID_TO_NAME = build_label_lookups(load_labels_config(get_labels_config_path()))[
    "id_to_name"
]


@pytest.fixture(name="run")
def fixture_run(tmp_path: Path) -> RunContext:
    return RunContext(
        project_dir=tmp_path,
        issue_number=ISSUE_NUMBER,
        provider="claude",
        mcp_config=None,
        settings_file=None,
        update_issue_labels=True,
        post_issue_comments=True,
        start_time=0.0,
        definition=ANALYSE_ISSUE,
    )


@pytest.fixture(name="manager")
def fixture_manager(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    manager = MagicMock()
    monkeypatch.setattr(definition, "IssueManager", MagicMock(return_value=manager))
    return manager


def _issue(state: str, label_id: str) -> dict[str, Any]:
    return {"state": state, "labels": [ID_TO_NAME[label_id], "enhancement"]}


def test_busy_label_name() -> None:
    assert busy_label_name() == ID_TO_NAME[BUSY_LABEL_ID]


class TestCommandSourceLabelIds:
    def test_accepted_without_queued_and_busy(self) -> None:
        bot_ids = (
            "issue_analysis_bot",
            "issue_analysing",
            "issue_analysis_auto_bot",
            "issue_analysing_auto",
        )
        expected = tuple(i for i in ACCEPTED_LABEL_IDS if i not in bot_ids)
        assert QUEUED_LABEL_ID in ACCEPTED_LABEL_IDS
        assert expected == COMMAND_SOURCE_LABEL_IDS
        assert COMMAND_SOURCE_LABEL_IDS == (
            "created",
            "analysed_awaiting_blocker",
            "issue_your_turn",
            "issue_analysis_failed",
            "issue_analysis_timeout",
            "issue_analysis_mcp",
        )

    def test_auto_ids_accepted(self) -> None:
        assert QUEUED_AUTO_LABEL_ID in ACCEPTED_LABEL_IDS
        assert BUSY_AUTO_LABEL_ID in ACCEPTED_LABEL_IDS

    def test_ids_exist_in_bundled_labels(self) -> None:
        for label_id in (
            *COMMAND_SOURCE_LABEL_IDS,
            QUEUED_LABEL_ID,
            QUEUED_AUTO_LABEL_ID,
            BUSY_AUTO_LABEL_ID,
        ):
            assert label_id in ID_TO_NAME


class TestStillBusy:
    def test_open_and_busy(self, run: RunContext, manager: MagicMock) -> None:
        manager.get_issue_or_raise.return_value = _issue("open", BUSY_LABEL_ID)

        assert still_busy(run) is True
        manager.get_issue_or_raise.assert_called_once_with(ISSUE_NUMBER)

    def test_closed(self, run: RunContext, manager: MagicMock) -> None:
        manager.get_issue_or_raise.return_value = _issue("closed", BUSY_LABEL_ID)

        assert still_busy(run) is False

    def test_other_status(self, run: RunContext, manager: MagicMock) -> None:
        manager.get_issue_or_raise.return_value = _issue("open", "issue_your_turn")

        assert still_busy(run) is False

    def test_read_error(self, run: RunContext, manager: MagicMock) -> None:
        manager.get_issue_or_raise.side_effect = RuntimeError("boom")

        assert still_busy(run) is True


def test_definition_uses_still_busy_as_guard() -> None:
    assert ANALYSE_ISSUE.abort_report_guard is still_busy
