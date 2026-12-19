"""Tests for the end sequence of the analyse-issue workflow."""

import dataclasses
import logging
from pathlib import Path
from typing import Any, cast
from unittest.mock import MagicMock

import pytest

from mcp_coder.config.label_config import (
    build_label_lookups,
    get_labels_config_path,
    load_labels_config,
)
from mcp_coder.mcp_workspace_github import (
    BodyTrust,
    BodyTrustResult,
    CommentData,
    GitHubRateLimitError,
    IssueData,
)
from mcp_coder.workflow_utils.failure_handling import WorkflowAbort
from mcp_coder.workflow_utils.runtime import RunContext
from mcp_coder.workflows.analyse_issue import finish
from mcp_coder.workflows.analyse_issue.comments import (
    RERUN_MARKER,
    RunSummary,
    summary_comment,
)
from mcp_coder.workflows.analyse_issue.definition import (
    ANALYSE_ISSUE,
    ANALYSE_ISSUE_AUTO,
    BUSY_AUTO_LABEL_ID,
    BUSY_LABEL_ID,
    SUCCESS_LABEL_ID,
)

ISSUE_NUMBER = 42
START_BODY = "line one\nline two"
NEW_BODY = "new one\nnew two"

_LOOKUPS = build_label_lookups(load_labels_config(get_labels_config_path()))
ID_TO_NAME = _LOOKUPS["id_to_name"]
BUSY_NAME = ID_TO_NAME[BUSY_LABEL_ID]
BUSY_AUTO_NAME = ID_TO_NAME[BUSY_AUTO_LABEL_ID]


def _issue(**overrides: Any) -> IssueData:
    data: dict[str, Any] = {
        "number": ISSUE_NUMBER,
        "title": "Issue title",
        "body": START_BODY,
        "state": "open",
        "labels": [BUSY_NAME],
        "assignees": [],
        "user": "alice",
        "created_at": None,
        "updated_at": None,
        "url": f"https://github.com/owner/repo/issues/{ISSUE_NUMBER}",
        "locked": False,
        "author_association": "OWNER",
    }
    data.update(overrides)
    return cast(IssueData, data)


def _comment(comment_id: int) -> CommentData:
    return CommentData(
        id=comment_id,
        body="text",
        user="bot",
        created_at=None,
        updated_at=None,
        url="",
        author_association=None,
    )


def _summary() -> RunSummary:
    return RunSummary(
        answer_urls=[],
        comments_read=0,
        last_read_id=None,
        open_questions=1,
        questions_left_out=0,
        unreadable_links=[],
        unlisted_links=[],
        blockers_unreadable=False,
        checkout_changed=False,
        other_base_branch=None,
    )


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


@pytest.fixture(name="auto_run")
def fixture_auto_run(run: RunContext) -> RunContext:
    return dataclasses.replace(run, definition=ANALYSE_ISSUE_AUTO)


@pytest.fixture(name="manager")
def fixture_manager(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    manager = MagicMock()
    monkeypatch.setattr(finish, "IssueManager", MagicMock(return_value=manager))
    return manager


@pytest.fixture(name="trust")
def fixture_trust(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    mock = MagicMock(return_value=BodyTrustResult(status=BodyTrust.TRUSTED, reason=""))
    monkeypatch.setattr(finish, "evaluate_body_trust", mock)
    return mock


# --- write_body --------------------------------------------------------------


class TestWriteBody:
    @pytest.mark.parametrize(
        "fresh",
        [
            _issue(state="closed"),
            _issue(labels=[ID_TO_NAME["issue_your_turn"]]),
        ],
        ids=["closed", "other_label"],
    )
    def test_closed_or_moved(
        self,
        run: RunContext,
        manager: MagicMock,
        trust: MagicMock,
        fresh: IssueData,
    ) -> None:
        manager.get_issue_or_raise.return_value = fresh

        outcome, last = finish.write_body(run, _issue(), NEW_BODY)

        assert outcome is finish.WriteOutcome.CLOSED_OR_MOVED
        assert last is fresh
        manager.edit_issue.assert_not_called()
        trust.assert_not_called()

    @pytest.mark.parametrize(
        "fresh_body",
        ["line one\nline two changed", "line one\r\nline two"],
        ids=["text", "crlf_only"],
    )
    def test_body_changed(
        self,
        run: RunContext,
        manager: MagicMock,
        trust: MagicMock,
        fresh_body: str,
    ) -> None:
        fresh = _issue(body=fresh_body)
        manager.get_issue_or_raise.return_value = fresh

        outcome, last = finish.write_body(run, _issue(), NEW_BODY)

        assert outcome is finish.WriteOutcome.BODY_CHANGED
        assert last is fresh
        manager.edit_issue.assert_not_called()
        trust.assert_not_called()

    def test_first_read_fails(self, run: RunContext, manager: MagicMock) -> None:
        manager.get_issue_or_raise.side_effect = RuntimeError("SECRET")

        with pytest.raises(WorkflowAbort) as info:
            finish.write_body(run, _issue(), NEW_BODY)

        assert info.value.message == "Could not read the issue before writing"
        manager.edit_issue.assert_not_called()

    def test_untrusted(
        self, run: RunContext, manager: MagicMock, trust: MagicMock
    ) -> None:
        manager.get_issue_or_raise.return_value = _issue()
        trust.return_value = BodyTrustResult(status=BodyTrust.UNTRUSTED, reason="x")

        with pytest.raises(WorkflowAbort):
            finish.write_body(run, _issue(), NEW_BODY)

        manager.edit_issue.assert_not_called()

    def test_trust_rate_limit(
        self, run: RunContext, manager: MagicMock, trust: MagicMock
    ) -> None:
        manager.get_issue_or_raise.return_value = _issue()
        trust.side_effect = GitHubRateLimitError("rate limited")

        with pytest.raises(WorkflowAbort):
            finish.write_body(run, _issue(), NEW_BODY)

        manager.edit_issue.assert_not_called()

    def test_written_with_empty_edit_result_and_crlf_reread(
        self, run: RunContext, manager: MagicMock, trust: MagicMock
    ) -> None:
        read_back = _issue(body=NEW_BODY.replace("\n", "\r\n"), title="New title")
        manager.get_issue_or_raise.side_effect = [_issue(), read_back]
        manager.edit_issue.return_value = {}

        outcome, last = finish.write_body(run, _issue(), NEW_BODY)

        assert outcome is finish.WriteOutcome.WRITTEN
        assert last is read_back
        manager.edit_issue.assert_called_once_with(ISSUE_NUMBER, body=NEW_BODY)
        trust.assert_called_once()

    def test_reread_differs(
        self, run: RunContext, manager: MagicMock, trust: MagicMock
    ) -> None:
        manager.get_issue_or_raise.side_effect = [_issue(), _issue()]

        with pytest.raises(WorkflowAbort) as info:
            finish.write_body(run, _issue(), NEW_BODY)

        assert "may already be updated" in info.value.message

    def test_reread_fails(
        self, run: RunContext, manager: MagicMock, trust: MagicMock
    ) -> None:
        manager.get_issue_or_raise.side_effect = [_issue(), RuntimeError("SECRET")]

        with pytest.raises(WorkflowAbort) as info:
            finish.write_body(run, _issue(), NEW_BODY)

        assert "may already be updated" in info.value.message
        assert "SECRET" not in info.value.message

    def test_edit_raises(
        self, run: RunContext, manager: MagicMock, trust: MagicMock
    ) -> None:
        manager.get_issue_or_raise.return_value = _issue()
        manager.edit_issue.side_effect = RuntimeError("SECRET")

        with pytest.raises(WorkflowAbort) as info:
            finish.write_body(run, _issue(), NEW_BODY)

        assert "may already be updated" in info.value.message

    def test_auto_run_at_normal_busy_is_moved(
        self, auto_run: RunContext, manager: MagicMock, trust: MagicMock
    ) -> None:
        manager.get_issue_or_raise.return_value = _issue(labels=[BUSY_NAME])

        outcome, _ = finish.write_body(auto_run, _issue(), NEW_BODY)

        assert outcome is finish.WriteOutcome.CLOSED_OR_MOVED
        manager.edit_issue.assert_not_called()

    def test_auto_run_at_auto_busy_is_written(
        self, auto_run: RunContext, manager: MagicMock, trust: MagicMock
    ) -> None:
        manager.get_issue_or_raise.side_effect = [
            _issue(labels=[BUSY_AUTO_NAME]),
            _issue(labels=[BUSY_AUTO_NAME], body=NEW_BODY),
        ]

        outcome, _ = finish.write_body(auto_run, _issue(), NEW_BODY)

        assert outcome is finish.WriteOutcome.WRITTEN
        manager.edit_issue.assert_called_once_with(ISSUE_NUMBER, body=NEW_BODY)


# --- post_summary ------------------------------------------------------------


class TestPostSummary:
    def test_posts_summary_comment(self, run: RunContext, manager: MagicMock) -> None:
        manager.add_comment.return_value = _comment(7)

        finish.post_summary(run, _summary())

        manager.add_comment.assert_called_once_with(
            ISSUE_NUMBER, summary_comment(_summary())
        )

    def test_id_zero_aborts(self, run: RunContext, manager: MagicMock) -> None:
        manager.add_comment.return_value = _comment(0)

        with pytest.raises(WorkflowAbort) as info:
            finish.post_summary(run, _summary())

        assert "summary comment could not be posted" in info.value.message

    def test_exception_aborts(self, run: RunContext, manager: MagicMock) -> None:
        manager.add_comment.side_effect = RuntimeError("SECRET")

        with pytest.raises(WorkflowAbort) as info:
            finish.post_summary(run, _summary())

        assert "SECRET" not in info.value.message


# --- post_rerun_notice -------------------------------------------------------


class TestPostRerunNotice:
    def test_posts_rerun_comment(self, run: RunContext, manager: MagicMock) -> None:
        manager.add_comment.return_value = _comment(9)

        finish.post_rerun_notice(run)

        number, body = manager.add_comment.call_args.args
        assert number == ISSUE_NUMBER
        assert RERUN_MARKER in body

    def test_id_zero_only_logs(
        self,
        run: RunContext,
        manager: MagicMock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        manager.add_comment.return_value = _comment(0)

        with caplog.at_level(logging.WARNING):
            finish.post_rerun_notice(run)

        assert "rerun notice could not be posted" in caplog.text

    def test_exception_only_logs(
        self,
        run: RunContext,
        manager: MagicMock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        manager.add_comment.side_effect = RuntimeError("boom")

        with caplog.at_level(logging.WARNING):
            finish.post_rerun_notice(run)

        assert "rerun notice could not be posted" in caplog.text


# --- finish ------------------------------------------------------------------


@pytest.mark.parametrize("rc", [0, 1])
def test_finish_returns_final_label_rc(
    run: RunContext, monkeypatch: pytest.MonkeyPatch, rc: int
) -> None:
    apply = MagicMock(return_value=rc)
    monkeypatch.setattr(finish, "apply_final_label", apply)

    assert finish.finish(run) == rc
    apply.assert_called_once_with(
        run.project_dir, BUSY_LABEL_ID, SUCCESS_LABEL_ID, ISSUE_NUMBER
    )


def test_finish_uses_definition_busy_label(
    auto_run: RunContext, monkeypatch: pytest.MonkeyPatch
) -> None:
    apply = MagicMock(return_value=0)
    monkeypatch.setattr(finish, "apply_final_label", apply)

    assert finish.finish(auto_run) == 0
    apply.assert_called_once_with(
        auto_run.project_dir, BUSY_AUTO_LABEL_ID, SUCCESS_LABEL_ID, ISSUE_NUMBER
    )


def test_finish_passes_target_label(
    auto_run: RunContext, monkeypatch: pytest.MonkeyPatch
) -> None:
    apply = MagicMock(return_value=0)
    monkeypatch.setattr(finish, "apply_final_label", apply)

    assert finish.finish(auto_run, "awaiting_planning") == 0
    apply.assert_called_once_with(
        auto_run.project_dir, BUSY_AUTO_LABEL_ID, "awaiting_planning", ISSUE_NUMBER
    )
