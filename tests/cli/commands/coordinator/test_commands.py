"""Tests for coordinator commands.py functions.

This module contains tests for:
- Job output formatting (format_job_output)
- Coordinator routing and argument checks (execute_coordinator)
- Coordinator test execution (execute_coordinator_test)
- Coordinator run execution (execute_coordinator_run)
"""

import argparse
import logging
from collections.abc import Iterator
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.cli.commands.coordinator.commands import (
    execute_coordinator,
    execute_coordinator_run,
    execute_coordinator_test,
    format_job_output,
)
from mcp_coder.jenkins_operations.client_base import JenkinsError
from mcp_coder.jenkins_operations.models import JobStatus
from mcp_coder.mcp_workspace_github import GithubException, GitHubRateLimitError
from mcp_coder.workflows.coordinator import DEFAULT_TEST_COMMAND, DispatchResult
from tests.github_factories import make_issue_data

COMMANDS_LOGGER = "mcp_coder.cli.commands.coordinator.commands"
CYCLE_LOGGER = "mcp_coder.workflows.coordinator.cycle"
_DRY_RUN = "mcp_coder.workflows.coordinator.dry_run"
EXECUTOR_JOB_URL = "https://jenkins.example.com/job/MCP_Coder/job/executor-test/"

# A realistic step-4 diagnosis: the remedy text is the payload the operator needs,
# and it must reach the console without a traceback wrapped around it.
JENKINS_DIAGNOSIS = (
    "Failed to start job 'MCP/test-job': 403 Forbidden on /crumbIssuer/api/json - "
    '"Access Denied". The API user is authenticated but not authorized; Jenkins '
    "requires Overall/Read for any REST call. Grant it in the global authorization "
    "matrix (it cannot be granted per-job). See docs/repository-setup/jenkins.md"
)


class TestFormatJobOutput:
    """Tests for format_job_output function."""

    def test_format_job_output_with_url(self) -> None:
        """Test formatting output when job URL is available."""
        # Execute
        result = format_job_output(
            "MCP_Coder/test-job",
            12345,
            "https://jenkins.example.com/job/MCP_Coder/job/test-job/42/",
        )

        # Verify
        assert "Job triggered: MCP_Coder/test-job - test - queue: 12345" in result
        assert "https://jenkins.example.com/job/MCP_Coder/job/test-job/42/" in result

    def test_format_job_output_without_url(self) -> None:
        """Test formatting output when job URL is not yet available."""
        # Execute
        result = format_job_output("MCP_Coder/test-job", 12345, None)

        # Verify
        assert "Job triggered: MCP_Coder/test-job - test - queue: 12345" in result
        assert "will be available once build starts" in result


def _coordinator_args(**overrides: object) -> argparse.Namespace:
    """Namespace as parsed for `mcp-coder coordinator`, with overrides."""
    values: dict[str, object] = {
        "command": "coordinator",
        "dry_run": False,
        "repo": None,
        "branch_name": None,
        "all": False,
        "coordinator_log_level": "DEBUG",
        "log_level": "INFO",
    }
    values.update(overrides)
    return argparse.Namespace(**values)


class TestExecuteCoordinator:
    """Tests for execute_coordinator routing and argument checks."""

    HINT = "Try 'mcp-coder coordinator --help' for more information."

    @patch(f"{COMMANDS_LOGGER}.execute_coordinator_test")
    def test_dry_run_without_repo_returns_1(
        self, mock_test: MagicMock, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Dry-run without --repo logs the error and the hint, exit 1."""
        args = _coordinator_args(dry_run=True, branch_name="feature-x")
        with caplog.at_level(logging.DEBUG, logger=COMMANDS_LOGGER):
            result = execute_coordinator(args)

        assert result == 1
        mock_test.assert_not_called()
        errors = [r for r in caplog.records if r.levelno == logging.ERROR]
        assert [r.getMessage() for r in errors] == ["--dry-run requires --repo NAME"]
        assert self.HINT in caplog.text

    @patch(f"{COMMANDS_LOGGER}.execute_coordinator_test")
    def test_dry_run_without_branch_name_returns_1(
        self, mock_test: MagicMock, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Dry-run without --branch-name logs the error and the hint, exit 1."""
        args = _coordinator_args(dry_run=True, repo="mcp_coder")
        with caplog.at_level(logging.DEBUG, logger=COMMANDS_LOGGER):
            result = execute_coordinator(args)

        assert result == 1
        mock_test.assert_not_called()
        errors = [r for r in caplog.records if r.levelno == logging.ERROR]
        assert [r.getMessage() for r in errors] == [
            "--dry-run requires --branch-name BRANCH"
        ]
        assert self.HINT in caplog.text

    @patch(f"{COMMANDS_LOGGER}.execute_coordinator_test")
    def test_dry_run_maps_args_and_calls_test(self, mock_test: MagicMock) -> None:
        """Dry-run maps repo -> repo_name, coordinator_log_level -> log_level."""
        mock_test.return_value = 0
        args = _coordinator_args(
            dry_run=True,
            repo="mcp_coder",
            branch_name="feature-x",
            coordinator_log_level="WARNING",
        )

        result = execute_coordinator(args)

        assert result == 0
        mock_test.assert_called_once_with(args)
        assert vars(args)["repo_name"] == "mcp_coder"
        assert args.log_level == "WARNING"

    @patch(f"{COMMANDS_LOGGER}.execute_coordinator_run")
    def test_run_without_all_or_repo_returns_1(
        self, mock_run: MagicMock, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Run mode without --all and --repo logs the error and the hint, exit 1."""
        with caplog.at_level(logging.DEBUG, logger=COMMANDS_LOGGER):
            result = execute_coordinator(_coordinator_args())

        assert result == 1
        mock_run.assert_not_called()
        errors = [r for r in caplog.records if r.levelno == logging.ERROR]
        assert [r.getMessage() for r in errors] == [
            "Either --all or --repo must be specified"
        ]
        assert self.HINT in caplog.text

    @patch(f"{COMMANDS_LOGGER}.execute_coordinator_run")
    def test_run_with_all_calls_run(self, mock_run: MagicMock) -> None:
        """Run mode with --all calls execute_coordinator_run, args unchanged."""
        mock_run.return_value = 0
        args = _coordinator_args(all=True)

        result = execute_coordinator(args)

        assert result == 0
        mock_run.assert_called_once_with(args)
        assert args.log_level == "INFO"
        assert not hasattr(args, "repo_name")


class TestExecuteCoordinatorTest:
    """Tests for execute_coordinator_test command function."""

    @patch(f"{_DRY_RUN}.JenkinsClient")
    @patch(f"{_DRY_RUN}.get_jenkins_credentials")
    @patch(f"{_DRY_RUN}.load_repo_config")
    @patch("mcp_coder.cli.commands.coordinator.commands.create_default_config")
    def test_execute_coordinator_test_success(
        self,
        mock_create_config: MagicMock,
        mock_load_repo: MagicMock,
        mock_get_creds: MagicMock,
        mock_jenkins_class: MagicMock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Test successful command execution."""
        # Setup
        args = argparse.Namespace(
            repo_name="mcp_coder", branch_name="feature-x", log_level="DEBUG"
        )

        # Config already exists
        mock_create_config.return_value = False

        # Repo config is valid
        mock_load_repo.return_value = {
            "repo_url": "https://github.com/user/repo.git",
            "executor_job_path": "MCP/test-job",
            "github_credentials_id": "github-pat",
            "executor_os": "linux",
        }

        # Jenkins credentials available
        mock_get_creds.return_value = ("http://jenkins:8080", "user", "token")

        # Mock Jenkins client
        mock_client = MagicMock()
        mock_jenkins_class.return_value = mock_client
        mock_client.start_job.return_value = 12345

        # Mock job status with URL
        mock_client.get_job_status.return_value = JobStatus(
            status="queued",
            build_number=None,
            duration_ms=None,
            url="https://jenkins:8080/queue/item/12345/",
        )

        # Execute
        with caplog.at_level(logging.DEBUG):
            result = execute_coordinator_test(args)

        # Verify
        assert result == 0

        # Verify JenkinsClient created with credentials
        mock_jenkins_class.assert_called_once_with(
            "http://jenkins:8080", "user", "token"
        )

        # Verify job started with correct params
        mock_client.start_job.assert_called_once_with(
            "MCP/test-job",
            {
                "REPO_URL": "https://github.com/user/repo.git",
                "BRANCH_NAME": "feature-x",
                "COMMAND": DEFAULT_TEST_COMMAND.format(log_level="DEBUG"),
                "GITHUB_CREDENTIALS_ID": "github-pat",
                "LABEL": "mcp_coder - feature-x - test",
            },
        )

        # Verify output logged
        assert "Job triggered: MCP/test-job - test - queue: 12345" in caplog.text
        assert "https://jenkins:8080/queue/item/12345/" in caplog.text

    @patch(f"{_DRY_RUN}.JenkinsClient")
    @patch(f"{_DRY_RUN}.get_jenkins_credentials")
    @patch(f"{_DRY_RUN}.load_repo_config")
    @patch("mcp_coder.cli.commands.coordinator.commands.create_default_config")
    def test_coordinator_test_error_logged_without_traceback(
        self,
        mock_create_config: MagicMock,
        mock_load_repo: MagicMock,
        mock_get_creds: MagicMock,
        mock_jenkins_class: MagicMock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Test the handler logs the diagnosis without attaching a traceback."""
        # Setup
        args = argparse.Namespace(
            repo_name="mcp_coder", branch_name="feature-x", log_level="INFO"
        )
        mock_create_config.return_value = False
        mock_load_repo.return_value = {
            "repo_url": "https://github.com/user/repo.git",
            "executor_job_path": "MCP/test-job",
            "github_credentials_id": "github-pat",
            "executor_os": "linux",
        }
        mock_get_creds.return_value = ("http://jenkins:8080", "user", "token")

        mock_client = MagicMock()
        mock_jenkins_class.return_value = mock_client
        mock_client.start_job.side_effect = JenkinsError(JENKINS_DIAGNOSIS)

        # Execute - this handler re-raises after logging
        with caplog.at_level(logging.DEBUG):
            with pytest.raises(JenkinsError):
                execute_coordinator_test(args)

        # Verify - the remedy reached the log
        records = [r for r in caplog.records if r.name == COMMANDS_LOGGER]
        assert any(JENKINS_DIAGNOSIS in r.getMessage() for r in records)

        # Verify - no record carries exc_info (asserting on caplog.text would pass
        # even with exc_info=True, since the fixture does not always render it)
        assert all(r.exc_info is None for r in records)


class TestExecuteCoordinatorRun:
    """Tests for execute_coordinator_run function."""

    @patch("mcp_coder.workflows.coordinator.cycle.update_issue_labels_in_cache")
    @patch("mcp_coder.workflows.coordinator.cycle.IssueManager")
    @patch("mcp_coder.workflows.coordinator.cycle.IssueBranchManager")
    @patch("mcp_coder.cli.commands.coordinator.commands.JenkinsClient")
    @patch("mcp_coder.cli.commands.coordinator.commands.get_jenkins_credentials")
    @patch("mcp_coder.workflows.coordinator.cycle.load_repo_config")
    @patch("mcp_coder.workflows.coordinator.cycle.get_all_cached_issues")
    @patch("mcp_coder.workflows.coordinator.cycle.dispatch_workflow")
    @patch("mcp_coder.cli.commands.coordinator.commands.create_default_config")
    def test_execute_coordinator_run_single_repo_success(
        self,
        mock_create_config: MagicMock,
        mock_dispatch_workflow: MagicMock,
        mock_get_cached_issues: MagicMock,
        mock_load_repo: MagicMock,
        mock_get_creds: MagicMock,
        mock_jenkins_class: MagicMock,
        mock_branch_mgr_class: MagicMock,
        mock_issue_mgr_class: MagicMock,
        mock_update_cache: MagicMock,
    ) -> None:
        """Test successful execution for single repository using cache."""
        # Setup - Mock args for single repository mode
        args = argparse.Namespace(
            command="coordinator",
            repo="mcp_coder",
            all=False,
            log_level="INFO",
            force_refresh=False,
        )

        # Setup - Config already exists
        mock_create_config.return_value = False

        # Setup - Valid repository configuration
        mock_load_repo.return_value = {
            "repo_url": "https://github.com/user/mcp_coder.git",
            "executor_job_path": "MCP_Coder/executor-test",
            "github_credentials_id": "github-pat-123",
            "executor_os": "linux",
        }

        # Setup - Jenkins credentials available
        mock_get_creds.return_value = (
            "https://jenkins.example.com",
            "jenkins_user",
            "jenkins_token_123",
        )

        # Setup - Mock Jenkins client
        mock_jenkins = MagicMock()
        mock_jenkins_class.return_value = mock_jenkins
        mock_jenkins.get_job_url.return_value = EXECUTOR_JOB_URL
        mock_jenkins.get_recent_builds.return_value = []

        # Setup - Mock IssueManager and IssueBranchManager
        mock_issue_mgr = MagicMock()
        mock_branch_mgr = MagicMock()
        mock_issue_mgr_class.return_value = mock_issue_mgr
        mock_branch_mgr_class.return_value = mock_branch_mgr

        # Setup - Mock 2 eligible issues from cache
        mock_get_cached_issues.return_value = [
            make_issue_data(
                number=124,
                title="Create PR for feature",
                body="Ready for PR",
                labels=["status-08:ready-pr"],
                url="https://github.com/user/mcp_coder/issues/124",
            ),
            make_issue_data(
                number=123,
                title="Implement feature",
                body="Plan ready",
                labels=["status-05:plan-ready"],
                url="https://github.com/user/mcp_coder/issues/123",
            ),
        ]

        # Setup - Mock dispatch_workflow succeeds (no exception)
        mock_dispatch_workflow.return_value = DispatchResult.STARTED

        # Execute
        result = execute_coordinator_run(args)

        # Verify - Exit code 0 (success)
        assert result == 0

        # Verify - get_all_cached_issues was called with correct parameters
        mock_get_cached_issues.assert_called_once()
        identifier = mock_get_cached_issues.call_args.args[0]
        assert identifier.full_name == "user/mcp_coder"
        call_args = mock_get_cached_issues.call_args.kwargs
        assert call_args["issue_manager"] == mock_issue_mgr
        assert call_args["force_refresh"] is False

        # Verify - dispatch_workflow was called twice (once for each issue)
        assert mock_dispatch_workflow.call_count == 2
        for call in mock_dispatch_workflow.call_args_list:
            assert call.kwargs["repo_name"] == "mcp_coder"

        # Verify - the dispatch cache updates use the identifier the fetch used
        assert mock_update_cache.call_count == 2
        assert all(c.args[0] is identifier for c in mock_update_cache.call_args_list)

    @patch("mcp_coder.workflows.coordinator.cycle.IssueManager")
    @patch("mcp_coder.workflows.coordinator.cycle.IssueBranchManager")
    @patch("mcp_coder.cli.commands.coordinator.commands.JenkinsClient")
    @patch("mcp_coder.cli.commands.coordinator.commands.get_jenkins_credentials")
    @patch("mcp_coder.workflows.coordinator.cycle.load_repo_config")
    @patch("mcp_coder.workflows.coordinator.cycle.get_all_cached_issues")
    @patch("mcp_coder.workflows.coordinator.cycle.dispatch_workflow")
    @patch("mcp_coder.cli.commands.coordinator.commands.create_default_config")
    def test_coordinator_run_error_logged_without_traceback(
        self,
        mock_create_config: MagicMock,
        mock_dispatch_workflow: MagicMock,
        mock_get_cached_issues: MagicMock,
        mock_load_repo: MagicMock,
        mock_get_creds: MagicMock,
        mock_jenkins_class: MagicMock,
        mock_branch_mgr_class: MagicMock,
        mock_issue_mgr_class: MagicMock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Test the per-issue handler logs without a traceback and fails fast."""
        # Setup
        args = argparse.Namespace(
            command="coordinator",
            repo="mcp_coder",
            all=False,
            log_level="INFO",
            force_refresh=False,
        )
        mock_create_config.return_value = False
        mock_load_repo.return_value = {
            "repo_url": "https://github.com/user/mcp_coder.git",
            "executor_job_path": "MCP_Coder/executor-test",
            "github_credentials_id": "github-pat-123",
            "executor_os": "linux",
        }
        mock_get_creds.return_value = (
            "https://jenkins.example.com",
            "jenkins_user",
            "jenkins_token_123",
        )
        mock_jenkins_class.return_value.get_job_url.return_value = EXECUTOR_JOB_URL
        mock_jenkins_class.return_value.get_recent_builds.return_value = []
        mock_get_cached_issues.return_value = [
            make_issue_data(
                number=123,
                title="Implement feature",
                body="Plan ready",
                labels=["status-05:plan-ready"],
                url="https://github.com/user/mcp_coder/issues/123",
            ),
        ]

        # Setup - dispatch fails with a step-4 diagnosis
        mock_dispatch_workflow.side_effect = JenkinsError(JENKINS_DIAGNOSIS)

        # Execute
        with caplog.at_level(logging.DEBUG):
            result = execute_coordinator_run(args)

        # Verify - fail-fast exit code
        assert result == 1

        # Verify - the remedy reached the log
        records = [r for r in caplog.records if r.name == CYCLE_LOGGER]
        assert any(JENKINS_DIAGNOSIS in r.getMessage() for r in records)

        # Verify - no record carries exc_info (asserting on caplog.text would pass
        # even with exc_info=True, since the fixture does not always render it)
        assert all(r.exc_info is None for r in records)

    @patch("mcp_coder.cli.commands.coordinator.commands.create_default_config")
    def test_execute_coordinator_run_creates_config_if_missing(
        self, mock_create_config: MagicMock, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Test config file is auto-created on first run."""
        # Setup
        args = argparse.Namespace(repo="mcp_coder", branch_name="feature-x")
        mock_create_config.return_value = True  # Config was created

        # Execute
        with caplog.at_level(logging.DEBUG):
            result = execute_coordinator_test(args)

        # Verify
        assert result == 1  # Exit to let user configure
        mock_create_config.assert_called_once()

        # Verify message logged
        assert "Created default config file" in caplog.text


def _rest_rate_limit() -> GithubException:
    return GithubException(
        403,
        {"message": "API rate limit exceeded"},
        headers={"x-ratelimit-remaining": "0", "x-ratelimit-reset": "1900000000"},
    )


def _reset_lines(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if "reset" in r.getMessage()]


_COMMANDS = "mcp_coder.cli.commands.coordinator.commands"
_CYCLE = "mcp_coder.workflows.coordinator.cycle"


class TestExecuteCoordinatorRunRateLimit:
    """A GitHub rate limit stops the coordinator run with exit 0 (one log line)."""

    @pytest.fixture
    def mocks(self) -> Iterator[dict[str, MagicMock]]:
        """Patch everything around execute_coordinator_run for two repos.

        Yields:
            The patched callables keyed by name.
        """
        repo_config = {
            "repo_url": "https://github.com/user/mcp_coder.git",
            "executor_job_path": "MCP_Coder/executor-test",
            "github_credentials_id": "github-pat-123",
            "executor_os": "linux",
        }
        with (
            patch(f"{_COMMANDS}.create_default_config", return_value=False),
            patch(
                f"{_COMMANDS}.load_config",
                return_value={"coordinator": {"repos": {"repo_a": {}, "repo_b": {}}}},
            ),
            patch(
                f"{_COMMANDS}.get_jenkins_credentials",
                return_value=("https://jenkins.example.com", "u", "t"),
            ),
            patch(f"{_COMMANDS}.JenkinsClient") as jenkins_cls,
            patch(f"{_CYCLE}.load_repo_config", return_value=repo_config) as load_repo,
            patch(f"{_CYCLE}.IssueManager") as issue_mgr_cls,
            patch(f"{_CYCLE}.IssueBranchManager") as branch_mgr_cls,
            patch(f"{_CYCLE}.get_all_cached_issues") as get_cached,
            patch(f"{_CYCLE}.get_eligible_issues") as get_eligible,
            patch(f"{_CYCLE}.update_issue_labels_in_cache") as update_cache,
        ):
            jenkins = jenkins_cls.return_value
            jenkins.base_url = "https://jenkins.example.com"
            jenkins.get_job_status.return_value = MagicMock(url=None)
            jenkins.get_job_url.return_value = EXECUTOR_JOB_URL
            jenkins.get_recent_builds.return_value = []
            branch_mgr_cls.return_value.get_branch_with_pr_fallback.return_value = (
                "feature/issue-123"
            )
            get_cached.return_value = [
                make_issue_data(
                    number=123,
                    title="Implement feature",
                    labels=["status-05:plan-ready"],
                    url="https://github.com/user/mcp_coder/issues/123",
                )
            ]
            yield {
                "jenkins": jenkins,
                "load_repo": load_repo,
                "issue_mgr_cls": issue_mgr_cls,
                "branch_mgr": branch_mgr_cls.return_value,
                "get_cached": get_cached,
                "get_eligible": get_eligible,
                "update_cache": update_cache,
            }

    @staticmethod
    def _args() -> argparse.Namespace:
        return argparse.Namespace(
            command="coordinator",
            repo=None,
            all=True,
            log_level="INFO",
            force_refresh=False,
        )

    def test_cached_issues_rate_limit_stops_run(
        self, mocks: dict[str, MagicMock], caplog: pytest.LogCaptureFixture
    ) -> None:
        mocks["get_cached"].side_effect = GitHubRateLimitError("limited")

        with caplog.at_level(logging.DEBUG):
            result = execute_coordinator_run(self._args())

        assert result == 0
        mocks["get_eligible"].assert_not_called()
        assert mocks["load_repo"].call_count == 1  # second repo not processed
        assert len(_reset_lines(caplog)) == 1

    def test_branch_lookup_rate_limit_skips_start_job(
        self, mocks: dict[str, MagicMock], caplog: pytest.LogCaptureFixture
    ) -> None:
        mocks["branch_mgr"].get_branch_with_pr_fallback.side_effect = _rest_rate_limit()

        with caplog.at_level(logging.DEBUG):
            result = execute_coordinator_run(self._args())

        assert result == 0
        mocks["jenkins"].start_job.assert_not_called()
        assert len(_reset_lines(caplog)) == 1

    @pytest.mark.parametrize(
        "transition",
        [{"return_value": False}, {"side_effect": _rest_rate_limit()}],
        ids=["update-fails", "rate-limit"],
    )
    def test_partial_dispatch_returns_1_without_cache_update(
        self,
        transition: dict[str, object],
        mocks: dict[str, MagicMock],
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        issue_mgr = mocks["issue_mgr_cls"].return_value
        issue_mgr.transition_issue_label.configure_mock(**transition)

        with caplog.at_level(logging.DEBUG):
            result = execute_coordinator_run(self._args())

        assert result == 1
        mocks["jenkins"].start_job.assert_called_once()
        mocks["update_cache"].assert_not_called()
        errors = [r.getMessage() for r in caplog.records if r.levelno == logging.ERROR]
        assert len(errors) == 1
        assert "#123" in errors[0]
        assert "status-05:plan-ready" in errors[0]
        assert "status-06:implementing" in errors[0]

    def test_fallback_fetch_raw_rate_limit_exits_0(
        self, mocks: dict[str, MagicMock], caplog: pytest.LogCaptureFixture
    ) -> None:
        mocks["get_cached"].side_effect = RuntimeError("cache broken")
        mocks["get_eligible"].side_effect = _rest_rate_limit()

        with caplog.at_level(logging.DEBUG):
            result = execute_coordinator_run(self._args())

        assert result == 0
        assert len(_reset_lines(caplog)) == 1

    def test_repo_setup_raw_rate_limit_exits_0(
        self, mocks: dict[str, MagicMock], caplog: pytest.LogCaptureFixture
    ) -> None:
        mocks["issue_mgr_cls"].side_effect = _rest_rate_limit()

        with caplog.at_level(logging.DEBUG):
            result = execute_coordinator_run(self._args())

        assert result == 0
        mocks["get_cached"].assert_not_called()
        assert len(_reset_lines(caplog)) == 1

    def test_value_error_wrapping_rate_limit_exits_0(
        self, mocks: dict[str, MagicMock], caplog: pytest.LogCaptureFixture
    ) -> None:
        def _raise_wrapped(*_args: object, **_kwargs: object) -> None:
            try:
                raise _rest_rate_limit()
            except GithubException as e:
                raise ValueError("could not get user") from e

        mocks["issue_mgr_cls"].side_effect = _raise_wrapped

        with caplog.at_level(logging.DEBUG):
            result = execute_coordinator_run(self._args())

        assert result == 0
        assert len(_reset_lines(caplog)) == 1

    def test_plain_value_error_still_exits_1(
        self, mocks: dict[str, MagicMock], caplog: pytest.LogCaptureFixture
    ) -> None:
        mocks["issue_mgr_cls"].side_effect = ValueError("bad config")

        with caplog.at_level(logging.DEBUG):
            result = execute_coordinator_run(self._args())

        assert result == 1
        assert not _reset_lines(caplog)

    def test_plain_runtime_error_still_raised(
        self, mocks: dict[str, MagicMock]
    ) -> None:
        mocks["issue_mgr_cls"].side_effect = RuntimeError("boom")

        with pytest.raises(RuntimeError, match="boom"):
            execute_coordinator_run(self._args())


class TestRunRepoAlertsFlag:
    """The CLI coordinator is the only driver that logs repo security alerts."""

    def test_run_passes_check_repo_alerts_true(self) -> None:
        args = argparse.Namespace(
            command="coordinator",
            repo="repo_a",
            all=False,
            log_level="INFO",
            force_refresh=False,
        )
        with (
            patch(f"{COMMANDS_LOGGER}.create_default_config", return_value=False),
            patch(
                f"{COMMANDS_LOGGER}.get_jenkins_credentials",
                return_value=("https://jenkins.example.com", "u", "t"),
            ),
            patch(f"{COMMANDS_LOGGER}.JenkinsClient"),
            patch(f"{COMMANDS_LOGGER}.run_dispatch_cycle") as cycle,
        ):
            cycle.return_value.lock_skipped = False
            cycle.return_value.failed = False
            cycle.return_value.started = 0

            assert execute_coordinator_run(args) == 0

        assert cycle.call_args.kwargs["check_repo_alerts"] is True
