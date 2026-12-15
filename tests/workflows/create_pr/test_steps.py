"""Tests for the steps of the create_pr workflow."""

import logging
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.llm.interface import LLMAuthError, LLMTimeoutError
from mcp_coder.llm.providers.claude.claude_code_cli import McpServersUnavailableError
from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflow_utils.failure_handling import WorkflowAbort
from mcp_coder.workflow_utils.runtime import RunContext
from mcp_coder.workflows.create_pr.definition import FAILURE_LABELS, PHASE_A
from mcp_coder.workflows.create_pr.pr_ops import validate_branch_issue_linkage
from mcp_coder.workflows.create_pr.steps import (
    cleanup_commit_push,
    generate_summary,
    has_pr_info,
    issue_from_pr,
    linked_issue,
    log_resume,
    open_pr_number,
    open_pull_request,
    require_clean_tree,
    require_prerequisites,
)

_STEPS = "mcp_coder.workflows.create_pr.steps"
_PR_OPS = "mcp_coder.workflows.create_pr.pr_ops"
_PRE = "mcp_coder.workflows.create_pr.pre_creation"
_PROJECT = Path("/test")
_PR = {"number": 42, "url": "https://github.com/test/repo/pull/42"}


def _run(issue_number: int | None = None, project_dir: Path = _PROJECT) -> RunContext:
    return RunContext(
        project_dir=project_dir,
        issue_number=issue_number,
        provider="claude",
        mcp_config="mcp.json",
        settings_file="settings.json",
        update_issue_labels=True,
        post_issue_comments=True,
        start_time=1000.0,
        definition=PHASE_A,
    )


def _output(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.levelno == OUTPUT]


class TestEntryPointSteps:
    """Lookups before the runtime: they never raise."""

    @pytest.mark.parametrize(
        ("issue", "level", "text"),
        [
            (7, logging.INFO, "Branch linked to issue #7"),
            (None, logging.WARNING, "Branch not linked to any issue"),
        ],
    )
    def test_linked_issue_logs_outcome(
        self,
        issue: int | None,
        level: int,
        text: str,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """The linkage result is returned and logged."""
        caplog.set_level(logging.INFO)
        with patch(
            f"{_STEPS}.validate_branch_issue_linkage", return_value=issue
        ) as mock:
            assert linked_issue(_run()) == issue

        mock.assert_called_once_with(_PROJECT)
        assert [(r.levelno, r.getMessage()) for r in caplog.records] == [(level, text)]

    def test_linked_issue_lookup_error_returns_none(self) -> None:
        """A failing linkage lookup yields None, never an exception."""
        with (
            # Undo the conftest default: the real lookup runs.
            patch(
                f"{_STEPS}.validate_branch_issue_linkage",
                validate_branch_issue_linkage,
            ),
            patch(
                f"{_PR_OPS}.get_current_branch_name",
                side_effect=RuntimeError("git down"),
            ),
        ):
            assert linked_issue(_run()) is None

    @pytest.mark.parametrize(("pr", "expected"), [(_PR, 42), (None, None)])
    def test_open_pr_number(self, pr: object, expected: int | None) -> None:
        """The open PR's number, or None without an open PR."""
        with patch(f"{_STEPS}._find_open_pr", return_value=pr) as mock:
            assert open_pr_number(_run()) == expected

        mock.assert_called_once_with(_PROJECT)

    def test_open_pr_number_lookup_error_returns_none(self) -> None:
        """A failing PR lookup yields None, never an exception."""
        with (
            patch(f"{_PRE}.get_current_branch_name", return_value="feat"),
            patch(f"{_PRE}.PullRequestManager", side_effect=RuntimeError("api down")),
        ):
            assert open_pr_number(_run()) is None

    def test_issue_from_pr(self) -> None:
        """The closing-references fallback is asked for the PR's issue."""
        with patch(f"{_STEPS}._resolve_issue_from_pr", return_value=9) as mock:
            assert issue_from_pr(_run(), 42) == 9

        mock.assert_called_once_with(_PROJECT, 42)

    def test_issue_from_pr_lookup_error_returns_none(self) -> None:
        """A failing closing-references lookup yields None, never an exception."""
        with patch(
            f"{_PR_OPS}.PullRequestManager", side_effect=RuntimeError("api down")
        ):
            assert issue_from_pr(_run(), 42) is None


class TestResumeSteps:
    """Steps of the resume path."""

    def test_log_resume(self, caplog: pytest.LogCaptureFixture) -> None:
        """The resume line names the open PR."""
        caplog.set_level(OUTPUT)

        log_resume(_run(), 42)

        assert _output(caplog) == [
            "PR creation: PR #42 already exists - resuming at post-creation checks"
        ]

    def test_has_pr_info(self, tmp_path: Path) -> None:
        """True only when pr_info/ exists."""
        run = _run(project_dir=tmp_path)
        assert has_pr_info(run) is False
        (tmp_path / "pr_info").mkdir()
        assert has_pr_info(run) is True

    def test_require_clean_tree_passes(self) -> None:
        """A clean tree passes."""
        with patch(f"{_STEPS}.check_git_clean", return_value=True) as mock:
            require_clean_tree(_run())

        mock.assert_called_once_with(_PROJECT)

    def test_require_clean_tree_aborts(self) -> None:
        """A dirty tree aborts at resume_cleanup."""
        with (
            patch(f"{_STEPS}.check_git_clean", return_value=False),
            pytest.raises(WorkflowAbort) as exc_info,
        ):
            require_clean_tree(_run())

        abort = exc_info.value
        assert (abort.reason, abort.stage, abort.message) == (
            "general",
            "resume_cleanup",
            "Working tree is not clean",
        )


class TestCleanupCommitPush:
    """cleanup_commit_push turns a failed part into an abort."""

    def test_success(self) -> None:
        """No failure → no abort."""
        with patch(f"{_STEPS}._cleanup_commit_push", return_value=None) as mock:
            cleanup_commit_push(_run())

        mock.assert_called_once_with(_PROJECT)

    @pytest.mark.parametrize(
        ("stage", "message"),
        [("cleanup", "Repository cleanup failed"), ("push", "remote rejected")],
    )
    def test_failure_aborts(self, stage: str, message: str) -> None:
        """The failed part's stage and message become the abort's."""
        with (
            patch(f"{_STEPS}._cleanup_commit_push", return_value=(stage, message)),
            pytest.raises(WorkflowAbort) as exc_info,
        ):
            cleanup_commit_push(_run())

        abort = exc_info.value
        assert (abort.reason, abort.stage, abort.message) == ("general", stage, message)


class TestRequirePrerequisites:
    """require_prerequisites logs its step line and aborts on failure."""

    def test_passes(self, caplog: pytest.LogCaptureFixture) -> None:
        """Passing prerequisites log the step line only."""
        caplog.set_level(OUTPUT)
        with patch(f"{_STEPS}.check_prerequisites", return_value=True) as mock:
            require_prerequisites(_run())

        mock.assert_called_once_with(_PROJECT)
        assert _output(caplog) == ["PR creation step 1/5: Checking prerequisites..."]

    def test_fails(self, caplog: pytest.LogCaptureFixture) -> None:
        """Failing prerequisites log an ERROR and abort."""
        caplog.set_level(OUTPUT)
        with (
            patch(f"{_STEPS}.check_prerequisites", return_value=False),
            pytest.raises(WorkflowAbort) as exc_info,
        ):
            require_prerequisites(_run())

        abort = exc_info.value
        assert (abort.reason, abort.stage, abort.message) == (
            "general",
            "prerequisites",
            "Prerequisites check failed",
        )
        errors = [r.getMessage() for r in caplog.records if r.levelno == logging.ERROR]
        assert errors == ["Prerequisites check failed"]


class TestGenerateSummary:
    """generate_summary classifies LLM failures."""

    def test_success(self, caplog: pytest.LogCaptureFixture) -> None:
        """Title and body are returned; the session params are passed on."""
        caplog.set_level(OUTPUT)
        with patch(
            f"{_STEPS}.generate_pr_summary", return_value=("Title", "Body")
        ) as mock:
            assert generate_summary(_run()) == ("Title", "Body")

        mock.assert_called_once_with(_PROJECT, "claude", "mcp.json", "settings.json")
        assert _output(caplog) == ["PR creation step 2/5: Generating PR summary..."]

    @pytest.mark.parametrize(
        ("error", "reason", "label"),
        [
            (LLMTimeoutError("timed out"), "timeout", "pr_creating_timeout"),
            (LLMAuthError("not logged in"), "auth", "pr_creating_failed"),
            (RuntimeError("LLM connection lost"), "general", "pr_creating_failed"),
        ],
    )
    def test_failure_is_classified(
        self,
        error: Exception,
        reason: str,
        label: str,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Each LLM failure aborts at summary_generation with its reason."""
        with (
            patch(f"{_STEPS}.generate_pr_summary", side_effect=error),
            pytest.raises(WorkflowAbort) as exc_info,
        ):
            generate_summary(_run())

        abort = exc_info.value
        assert (abort.reason, abort.stage, abort.message) == (
            reason,
            "summary_generation",
            str(error),
        )
        assert FAILURE_LABELS.get(abort.reason, FAILURE_LABELS["general"]) == label
        assert abort.__cause__ is error
        assert f"Failed to generate PR summary: {error}" in caplog.text

    def test_mcp_unavailable(self) -> None:
        """MCP servers unavailable → mcp_unavailable, server named in the message."""
        error = McpServersUnavailableError(
            "boom", unavailable_servers={"mcp-tools-py": "failed"}
        )
        with (
            patch(f"{_STEPS}.generate_pr_summary", side_effect=error),
            pytest.raises(WorkflowAbort) as exc_info,
        ):
            generate_summary(_run())

        abort = exc_info.value
        assert abort.reason == "mcp_unavailable"
        assert abort.stage == "summary_generation"
        assert "mcp-tools-py" in abort.message
        assert FAILURE_LABELS[abort.reason] == "pr_creating_mcp"


class TestOpenPullRequest:
    """open_pull_request creates the PR and logs its two PR lines."""

    @pytest.fixture
    def collaborators(self) -> Iterator[dict[str, MagicMock]]:
        """Branch and base lookups for the PR URL line."""
        with (
            patch(f"{_STEPS}.get_current_branch_name", return_value="5-feat") as b,
            patch(f"{_STEPS}.detect_base_branch", return_value="main") as base,
        ):
            yield {"branch": b, "base": base}

    @pytest.mark.parametrize(
        ("issue", "body"), [(5, "Body\n\nCloses #5"), (None, "Body")]
    )
    def test_closing_reference_only_with_known_issue(
        self,
        issue: int | None,
        body: str,
        collaborators: dict[str, MagicMock],
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """The body closes the issue only when it is known; the PR number is returned."""
        caplog.set_level(OUTPUT)
        with patch(f"{_STEPS}.create_pull_request", return_value=(_PR, None)) as mock:
            assert open_pull_request(_run(issue), "Title", "Body") == 42

        mock.assert_called_once_with(_PROJECT, "Title", body)
        collaborators["base"].assert_called_once_with(_PROJECT, current_branch="5-feat")
        assert _output(caplog) == [
            "PR creation step 5/5: Creating pull request...",
            "PR #42: Title",
            f"PR URL: {_PR['url']} (5-feat → main)",
        ]

    @pytest.mark.parametrize(
        ("error", "message"),
        [
            ("422 Validation Failed", "422 Validation Failed"),
            (None, "Failed to create pull request"),
        ],
    )
    def test_failure_aborts(
        self,
        error: str | None,
        message: str,
        collaborators: dict[str, MagicMock],
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """A failed creation logs an ERROR and aborts at pr_creation."""
        with (
            patch(f"{_STEPS}.create_pull_request", return_value=(None, error)),
            pytest.raises(WorkflowAbort) as exc_info,
        ):
            open_pull_request(_run(), "Title", "Body")

        abort = exc_info.value
        assert (abort.reason, abort.stage, abort.message) == (
            "general",
            "pr_creation",
            message,
        )
        errors = [r.getMessage() for r in caplog.records if r.levelno == logging.ERROR]
        assert errors == [message]
        collaborators["branch"].assert_not_called()


def test_steps_use_the_runs_definition(caplog: pytest.LogCaptureFixture) -> None:
    """Step lines come from the run's definition."""
    caplog.set_level(OUTPUT)
    definition = replace(
        PHASE_A, step_texts={**PHASE_A.step_texts, "resume": "R{number}"}
    )

    log_resume(replace(_run(), definition=definition), 7)

    assert _output(caplog) == ["R7"]
