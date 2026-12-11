"""Tests for shared workflow failure handling utilities."""

import logging
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.llm.interface import LLMTimeoutError
from mcp_coder.llm.providers.claude.claude_code_cli import McpServersUnavailableError
from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflow_utils.failure_handling import (
    WorkflowFailure,
    build_failure_comment,
    exception_summary,
    format_elapsed_time,
    format_mcp_unavailable_message,
    get_diff_stat,
    handle_workflow_failure,
    llm_failure_reason,
    log_failure_banner,
    post_issue_comment,
)


class TestLlmFailureReason:
    """Tests for llm_failure_reason()."""

    def test_timeout_maps_to_timeout_reason(self) -> None:
        """LLMTimeoutError maps to the "timeout" reason."""
        assert llm_failure_reason(LLMTimeoutError("timed out")) == "timeout"

    def test_mcp_unavailable_maps_to_mcp_unavailable_reason(self) -> None:
        """McpServersUnavailableError maps to the "mcp_unavailable" reason."""
        assert (
            llm_failure_reason(McpServersUnavailableError("no mcp"))
            == "mcp_unavailable"
        )

    def test_unrelated_exception_maps_to_none(self) -> None:
        """An unrelated exception maps to None (not an LLM failure)."""
        assert llm_failure_reason(ValueError("boom")) is None


class TestFormatMcpUnavailableMessage:
    """Tests for format_mcp_unavailable_message."""

    def test_names_servers_and_statuses_ordered(self) -> None:
        error = McpServersUnavailableError(
            "boom",
            {"mcp-tools-py": "failed", "mcp-workspace": "unknown"},
        )

        message = format_mcp_unavailable_message(error)

        # Both servers named with their statuses, deterministically ordered.
        assert "mcp-tools-py (failed)" in message
        assert "mcp-workspace (unknown)" in message
        assert message.index("mcp-tools-py") < message.index("mcp-workspace")
        assert message.startswith("MCP servers unavailable:")
        assert ".mcp.json" in message

    def test_empty_servers_says_unknown(self) -> None:
        error = McpServersUnavailableError("boom")

        message = format_mcp_unavailable_message(error)

        assert "unknown" in message
        assert message.startswith("MCP servers unavailable:")


class TestExceptionSummary:
    """Tests for exception_summary()."""

    def test_mcp_unavailable_uses_server_naming_message(self) -> None:
        """McpServersUnavailableError renders via format_mcp_unavailable_message."""
        error = McpServersUnavailableError("down", {"a": "failed"})
        assert exception_summary(error) == format_mcp_unavailable_message(error)

    def test_other_exception_delegates_to_summarize_exception(self) -> None:
        """Any other exception renders as "Type: message"."""
        assert exception_summary(RuntimeError("boom")) == "RuntimeError: boom"


class TestFormatElapsedTime:
    """Tests for format_elapsed_time."""

    def test_seconds_only(self) -> None:
        assert format_elapsed_time(45) == "45s"

    def test_minutes_and_seconds(self) -> None:
        assert format_elapsed_time(754) == "12m 34s"

    def test_hours_minutes_seconds(self) -> None:
        assert format_elapsed_time(3930) == "1h 5m 30s"

    def test_zero(self) -> None:
        assert format_elapsed_time(0) == "0s"


class TestGetDiffStat:
    """Tests for get_diff_stat."""

    @patch("mcp_coder.workflow_utils.failure_handling.git_diff")
    def test_returns_diff_stat(self, mock_diff: MagicMock) -> None:
        mock_diff.return_value = " a.py | 2 +-\n 1 file changed"
        project_dir = Path("/fake/project")

        result = get_diff_stat(project_dir)

        assert result == " a.py | 2 +-\n 1 file changed"
        mock_diff.assert_called_once_with(project_dir, ["HEAD", "--stat"])

    @patch("mcp_coder.workflow_utils.failure_handling.git_diff")
    def test_returns_empty_when_no_changes(self, mock_diff: MagicMock) -> None:
        mock_diff.return_value = "No changes found"

        result = get_diff_stat(Path("/fake/project"))

        assert result == ""

    @patch("mcp_coder.workflow_utils.failure_handling.git_diff")
    def test_returns_empty_on_error(self, mock_diff: MagicMock) -> None:
        mock_diff.side_effect = ValueError("not a git repository")

        result = get_diff_stat(Path("/fake/project"))

        assert result == ""


def test_log_failure_banner_logs_six_error_lines(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The banner is exactly six ERROR lines: rule, title, Category, Stage, Error, rule."""
    with caplog.at_level("DEBUG", logger="mcp_coder.workflow_utils.failure_handling"):
        log_failure_banner(WorkflowFailure("c", "s", "m"))

    records = [
        r
        for r in caplog.records
        if r.name == "mcp_coder.workflow_utils.failure_handling"
    ]
    assert [(r.levelno, r.getMessage()) for r in records] == [
        (logging.ERROR, "=" * 60),
        (logging.ERROR, "WORKFLOW FAILED"),
        (logging.ERROR, "Category: c"),
        (logging.ERROR, "Stage: s"),
        (logging.ERROR, "Error: m"),
        (logging.ERROR, "=" * 60),
    ]


class TestHandleWorkflowFailure:
    """Tests for handle_workflow_failure."""

    @pytest.fixture()
    def failure(self) -> WorkflowFailure:
        return WorkflowFailure(
            category="pr_creating_failed",
            stage="prerequisites",
            message="Something went wrong",
            elapsed_time=120.0,
        )

    @patch("mcp_coder.workflow_utils.failure_handling.IssueManager")
    @patch("mcp_coder.workflow_utils.failure_handling.get_current_branch_name")
    @patch("mcp_coder.workflow_utils.failure_handling.extract_issue_number_from_branch")
    def test_logs_failure_banner(
        self,
        _mock_extract: MagicMock,
        _mock_branch: MagicMock,
        _mock_issue_mgr: MagicMock,
        failure: WorkflowFailure,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        _mock_branch.return_value = None
        with caplog.at_level(
            "INFO", logger="mcp_coder.workflow_utils.failure_handling"
        ):
            handle_workflow_failure(
                failure=failure,
                comment_body="Test comment",
                project_dir=Path("/fake"),
                from_label_id="pr_creating",
            )

        assert "WORKFLOW FAILED" in caplog.text
        assert "pr_creating_failed" in caplog.text
        assert "prerequisites" in caplog.text
        assert "Something went wrong" in caplog.text

        banner = next(r for r in caplog.records if "WORKFLOW FAILED" in r.getMessage())
        assert banner.levelno == logging.ERROR

    @patch("mcp_coder.workflow_utils.failure_handling.IssueManager")
    @patch("mcp_coder.workflow_utils.failure_handling.get_current_branch_name")
    @patch("mcp_coder.workflow_utils.failure_handling.extract_issue_number_from_branch")
    def test_issue_manager_creation_failure_logs_error(
        self,
        _mock_extract: MagicMock,
        _mock_branch: MagicMock,
        mock_issue_mgr_cls: MagicMock,
        failure: WorkflowFailure,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """IssueManager creation failure aborts the handler and logs at ERROR."""
        _mock_branch.return_value = None
        mock_issue_mgr_cls.side_effect = RuntimeError("cannot create manager")

        with caplog.at_level(
            "WARNING", logger="mcp_coder.workflow_utils.failure_handling"
        ):
            handle_workflow_failure(
                failure=failure,
                comment_body="Test comment",
                project_dir=Path("/fake"),
                from_label_id="pr_creating",
                update_issue_labels=True,
            )

        record = next(
            r
            for r in caplog.records
            if "Failed to create IssueManager" in r.getMessage()
        )
        assert record.levelno == logging.ERROR

    @patch("mcp_coder.workflow_utils.failure_handling.update_workflow_label")
    @patch("mcp_coder.workflow_utils.failure_handling.IssueManager")
    @patch("mcp_coder.workflow_utils.failure_handling.get_current_branch_name")
    @patch("mcp_coder.workflow_utils.failure_handling.extract_issue_number_from_branch")
    def test_sets_label_when_update_labels_true(
        self,
        _mock_extract: MagicMock,
        _mock_branch: MagicMock,
        mock_issue_mgr_cls: MagicMock,
        mock_update_label: MagicMock,
        failure: WorkflowFailure,
    ) -> None:
        _mock_branch.return_value = None
        mock_mgr = MagicMock()
        mock_issue_mgr_cls.return_value = mock_mgr

        handle_workflow_failure(
            failure=failure,
            comment_body="Test comment",
            project_dir=Path("/fake"),
            from_label_id="pr_creating",
            update_issue_labels=True,
        )

        mock_update_label.assert_called_once_with(
            mock_mgr,
            from_label_id="pr_creating",
            to_label_id="pr_creating_failed",
            validated_issue_number=None,
            log_level=OUTPUT,
        )

    @patch("mcp_coder.workflow_utils.failure_handling.IssueManager")
    @patch("mcp_coder.workflow_utils.failure_handling.get_current_branch_name")
    @patch("mcp_coder.workflow_utils.failure_handling.extract_issue_number_from_branch")
    def test_skips_label_when_update_labels_false(
        self,
        _mock_extract: MagicMock,
        _mock_branch: MagicMock,
        mock_issue_mgr_cls: MagicMock,
        failure: WorkflowFailure,
    ) -> None:
        _mock_branch.return_value = None
        mock_mgr = MagicMock()
        mock_issue_mgr_cls.return_value = mock_mgr

        handle_workflow_failure(
            failure=failure,
            comment_body="Test comment",
            project_dir=Path("/fake"),
            from_label_id="pr_creating",
            update_issue_labels=False,
        )

        mock_mgr.update_workflow_label.assert_not_called()

    @patch("mcp_coder.workflow_utils.failure_handling.IssueManager")
    @patch("mcp_coder.workflow_utils.failure_handling.get_current_branch_name")
    @patch("mcp_coder.workflow_utils.failure_handling.extract_issue_number_from_branch")
    def test_posts_comment_when_post_issue_comments_true(
        self,
        mock_extract: MagicMock,
        mock_branch: MagicMock,
        mock_issue_mgr_cls: MagicMock,
        failure: WorkflowFailure,
    ) -> None:
        """Comment is posted when post_issue_comments=True."""
        mock_branch.return_value = "42-feature"
        mock_extract.return_value = 42
        mock_mgr = MagicMock()
        mock_issue_mgr_cls.return_value = mock_mgr

        handle_workflow_failure(
            failure=failure,
            comment_body="Failure details here",
            project_dir=Path("/fake"),
            from_label_id="pr_creating",
            update_issue_labels=False,
            post_issue_comments=True,
        )

        mock_mgr.add_comment.assert_called_once_with(42, "Failure details here")

    @patch("mcp_coder.workflow_utils.failure_handling.IssueManager")
    @patch("mcp_coder.workflow_utils.failure_handling.get_current_branch_name")
    @patch("mcp_coder.workflow_utils.failure_handling.extract_issue_number_from_branch")
    def test_posts_comment_with_provided_issue_number_when_enabled(
        self,
        mock_extract: MagicMock,
        mock_branch: MagicMock,
        mock_issue_mgr_cls: MagicMock,
        failure: WorkflowFailure,
    ) -> None:
        """When issue_number is provided and posting enabled, comment is posted."""
        mock_mgr = MagicMock()
        mock_issue_mgr_cls.return_value = mock_mgr

        handle_workflow_failure(
            failure=failure,
            comment_body="Comment body",
            project_dir=Path("/fake"),
            from_label_id="pr_creating",
            post_issue_comments=True,
            issue_number=99,
        )

        mock_mgr.add_comment.assert_called_once_with(99, "Comment body")
        # Branch extraction should not be called when issue_number is provided
        mock_extract.assert_not_called()
        mock_branch.assert_not_called()

    @patch("mcp_coder.workflow_utils.failure_handling.IssueManager")
    @patch("mcp_coder.workflow_utils.failure_handling.get_current_branch_name")
    @patch("mcp_coder.workflow_utils.failure_handling.extract_issue_number_from_branch")
    def test_extracts_issue_number_from_branch_when_not_provided(
        self,
        mock_extract: MagicMock,
        mock_branch: MagicMock,
        mock_issue_mgr_cls: MagicMock,
        failure: WorkflowFailure,
    ) -> None:
        mock_branch.return_value = "55-my-feature"
        mock_extract.return_value = 55
        mock_mgr = MagicMock()
        mock_issue_mgr_cls.return_value = mock_mgr

        handle_workflow_failure(
            failure=failure,
            comment_body="Comment body",
            project_dir=Path("/fake"),
            from_label_id="pr_creating",
            post_issue_comments=True,
        )

        mock_branch.assert_called_once_with(Path("/fake"))
        mock_extract.assert_called_once_with("55-my-feature")
        mock_mgr.add_comment.assert_called_once_with(55, "Comment body")

    @patch("mcp_coder.workflow_utils.failure_handling.update_workflow_label")
    @patch("mcp_coder.workflow_utils.failure_handling.IssueManager")
    @patch("mcp_coder.workflow_utils.failure_handling.get_current_branch_name")
    @patch("mcp_coder.workflow_utils.failure_handling.extract_issue_number_from_branch")
    def test_label_failure_does_not_raise(
        self,
        _mock_extract: MagicMock,
        _mock_branch: MagicMock,
        mock_issue_mgr_cls: MagicMock,
        mock_update_label: MagicMock,
        failure: WorkflowFailure,
    ) -> None:
        _mock_branch.return_value = None
        mock_mgr = MagicMock()
        mock_issue_mgr_cls.return_value = mock_mgr
        mock_update_label.side_effect = RuntimeError("GitHub API error")

        # Should not raise
        handle_workflow_failure(
            failure=failure,
            comment_body="Test",
            project_dir=Path("/fake"),
            from_label_id="pr_creating",
            update_issue_labels=True,
        )

    @patch("mcp_coder.workflow_utils.failure_handling.IssueManager")
    @patch("mcp_coder.workflow_utils.failure_handling.get_current_branch_name")
    @patch("mcp_coder.workflow_utils.failure_handling.extract_issue_number_from_branch")
    def test_comment_failure_does_not_raise(
        self,
        mock_extract: MagicMock,
        mock_branch: MagicMock,
        mock_issue_mgr_cls: MagicMock,
        failure: WorkflowFailure,
    ) -> None:
        mock_branch.return_value = "10-feat"
        mock_extract.return_value = 10
        mock_mgr = MagicMock()
        mock_mgr.add_comment.side_effect = RuntimeError("GitHub API error")
        mock_issue_mgr_cls.return_value = mock_mgr

        # Should not raise
        handle_workflow_failure(
            failure=failure,
            comment_body="Test",
            project_dir=Path("/fake"),
            from_label_id="pr_creating",
            post_issue_comments=True,
        )

    @patch("mcp_coder.workflow_utils.failure_handling.IssueManager")
    @patch("mcp_coder.workflow_utils.failure_handling.get_current_branch_name")
    @patch("mcp_coder.workflow_utils.failure_handling.extract_issue_number_from_branch")
    def test_skips_comment_when_post_issue_comments_false(
        self,
        mock_extract: MagicMock,
        mock_branch: MagicMock,
        mock_issue_mgr_cls: MagicMock,
        failure: WorkflowFailure,
    ) -> None:
        """Comment is NOT posted when post_issue_comments=False."""
        mock_branch.return_value = "42-feature"
        mock_extract.return_value = 42
        mock_mgr = MagicMock()
        mock_issue_mgr_cls.return_value = mock_mgr

        handle_workflow_failure(
            failure=failure,
            comment_body="Failure details here",
            project_dir=Path("/fake"),
            from_label_id="pr_creating",
            post_issue_comments=False,
        )

        mock_mgr.add_comment.assert_not_called()

    @patch("mcp_coder.workflow_utils.failure_handling.IssueManager")
    @patch("mcp_coder.workflow_utils.failure_handling.get_current_branch_name")
    @patch("mcp_coder.workflow_utils.failure_handling.extract_issue_number_from_branch")
    def test_skips_comment_when_post_issue_comments_default(
        self,
        mock_extract: MagicMock,
        mock_branch: MagicMock,
        mock_issue_mgr_cls: MagicMock,
        failure: WorkflowFailure,
    ) -> None:
        """Comment is NOT posted when post_issue_comments defaults to False."""
        mock_branch.return_value = "42-feature"
        mock_extract.return_value = 42
        mock_mgr = MagicMock()
        mock_issue_mgr_cls.return_value = mock_mgr

        handle_workflow_failure(
            failure=failure,
            comment_body="Failure details here",
            project_dir=Path("/fake"),
            from_label_id="pr_creating",
        )

        mock_mgr.add_comment.assert_not_called()

    @patch("mcp_coder.workflow_utils.failure_handling.IssueManager")
    @patch("mcp_coder.workflow_utils.failure_handling.get_current_branch_name")
    @patch("mcp_coder.workflow_utils.failure_handling.extract_issue_number_from_branch")
    def test_no_issue_manager_when_both_flags_false(
        self,
        mock_extract: MagicMock,
        mock_branch: MagicMock,
        mock_issue_mgr_cls: MagicMock,
        failure: WorkflowFailure,
    ) -> None:
        """IssueManager is not created when both flags are False and no issue."""
        mock_branch.return_value = None

        handle_workflow_failure(
            failure=failure,
            comment_body="Test",
            project_dir=Path("/fake"),
            from_label_id="pr_creating",
            update_issue_labels=False,
            post_issue_comments=False,
        )

        mock_issue_mgr_cls.assert_not_called()


class TestPostIssueComment:
    """Tests for post_issue_comment."""

    @patch("mcp_coder.workflow_utils.failure_handling.IssueManager")
    def test_posts_comment(self, mock_issue_mgr_cls: MagicMock) -> None:
        post_issue_comment(Path("/fake"), 42, "Body")

        mock_issue_mgr_cls.assert_called_once_with(Path("/fake"))
        mock_issue_mgr_cls.return_value.add_comment.assert_called_once_with(42, "Body")

    @patch("mcp_coder.workflow_utils.failure_handling.IssueManager")
    def test_manager_creation_failure_logs_warning(
        self, mock_issue_mgr_cls: MagicMock, caplog: pytest.LogCaptureFixture
    ) -> None:
        mock_issue_mgr_cls.side_effect = RuntimeError("no token")

        with caplog.at_level(
            "WARNING", logger="mcp_coder.workflow_utils.failure_handling"
        ):
            post_issue_comment(Path("/fake"), 42, "Body")

        record = next(
            r for r in caplog.records if "Failed to post comment" in r.getMessage()
        )
        assert record.levelno == logging.WARNING
        assert "no token" in record.getMessage()

    @patch("mcp_coder.workflow_utils.failure_handling.IssueManager")
    def test_add_comment_failure_logs_warning(
        self, mock_issue_mgr_cls: MagicMock, caplog: pytest.LogCaptureFixture
    ) -> None:
        mock_issue_mgr_cls.return_value.add_comment.side_effect = RuntimeError(
            "GitHub API error"
        )

        with caplog.at_level(
            "WARNING", logger="mcp_coder.workflow_utils.failure_handling"
        ):
            post_issue_comment(Path("/fake"), 42, "Body")

        assert "GitHub API error" in caplog.text

    @patch("mcp_coder.workflow_utils.failure_handling.IssueManager")
    def test_url_target_uses_repo_url(self, mock_issue_mgr_cls: MagicMock) -> None:
        post_issue_comment("https://github.com/o/r", 5, "x")

        mock_issue_mgr_cls.assert_called_once_with(repo_url="https://github.com/o/r")
        mock_issue_mgr_cls.return_value.add_comment.assert_called_once_with(5, "x")


class TestBuildFailureCommentUrlTarget:
    """Tests for build_failure_comment with a repo-URL target."""

    @patch("mcp_coder.workflow_utils.failure_handling.get_current_branch_name")
    @patch("mcp_coder.workflow_utils.failure_handling._branch_head")
    def test_url_target_skips_branch_head(
        self,
        mock_branch_head: MagicMock,
        mock_branch_name: MagicMock,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.delenv("BUILD_URL", raising=False)

        body = build_failure_comment(
            "https://github.com/o/r",
            title="Auto-merge",
            kind="Failed",
            fields=[("Branch", "b @ 1234567"), ("PR", "#7")],
        )

        mock_branch_head.assert_not_called()
        mock_branch_name.assert_not_called()
        assert body.startswith("## ❌ Auto-merge Failed")
        assert body.count("**Branch:** b @ 1234567") == 1
        assert body.count("**Branch:**") == 1
        assert "**PR:** #7" in body
