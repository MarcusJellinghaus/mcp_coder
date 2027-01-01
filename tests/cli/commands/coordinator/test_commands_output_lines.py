"""OUTPUT-level lines of a coordinator run: dispatch, busy executor, end line."""

import argparse
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.cli.commands.coordinator.commands import execute_coordinator_run
from mcp_coder.cli.main import main
from mcp_coder.jenkins_operations.executor import find_waiting_build
from mcp_coder.jenkins_operations.models import BuildInfo
from mcp_coder.mcp_workspace_github import IssueData
from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflows.coordinator import DispatchResult, dispatch_workflow
from tests.github_factories import make_issue_data

_COMMANDS = "mcp_coder.cli.commands.coordinator.commands"
_CYCLE = "mcp_coder.workflows.coordinator.cycle"

JOB = "Jobs/A"
JOB_URL = "https://jenkins.example.com/job/Jobs/job/A/"


def _output_messages(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.levelno == OUTPUT]


def _args() -> argparse.Namespace:
    return argparse.Namespace(
        command="coordinator",
        repo="repo_a",
        all=False,
        log_level="INFO",
        force_refresh=False,
    )


def _waiting_build(number: int) -> BuildInfo:
    return BuildInfo(
        job_path=JOB,
        folder="Jobs",
        job_name="A",
        number=number,
        status="running",
        timestamp=datetime.now(UTC),
        duration_ms=None,
        url=f"https://jenkins.example.com/{JOB}/{number}/",
        display_name=f"#{number}",
    )


class _Run:
    """Patched collaborators of execute_coordinator_run for one repo."""

    def __init__(self, jenkins: MagicMock, dispatch: MagicMock) -> None:
        self.jenkins = jenkins
        self.dispatch = dispatch
        self.issues: list[IssueData] = []
        self.results: dict[int, DispatchResult] = {}


@pytest.fixture
def run() -> Iterator[_Run]:
    """Patch everything around execute_coordinator_run for ``repo_a``.

    Yields:
        The patched Jenkins client and dispatch, plus the issues to return.
    """
    with (
        patch(f"{_COMMANDS}.create_default_config", return_value=False),
        patch(
            f"{_COMMANDS}.get_jenkins_credentials",
            return_value=("https://jenkins.example.com", "u", "t"),
        ),
        patch(f"{_COMMANDS}.JenkinsClient") as jenkins_cls,
        patch(
            f"{_CYCLE}.load_repo_config",
            return_value={
                "repo_url": "https://github.com/user/repo_a.git",
                "executor_job_path": JOB,
                "github_credentials_id": "github-pat-123",
                "executor_os": "linux",
            },
        ),
        patch(f"{_CYCLE}.validate_repo_config"),
        patch(f"{_CYCLE}.get_cache_refresh_minutes", return_value=1440),
        patch(f"{_CYCLE}.IssueManager"),
        patch(f"{_CYCLE}.IssueBranchManager"),
        patch(f"{_CYCLE}.get_all_cached_issues") as get_cached,
        patch(f"{_CYCLE}.dispatch_workflow") as dispatch,
        patch(f"{_CYCLE}.update_issue_labels_in_cache"),
    ):
        jenkins = jenkins_cls.return_value
        jenkins.get_job_url.return_value = JOB_URL
        jenkins.get_recent_builds.return_value = []
        state = _Run(jenkins, dispatch)
        get_cached.side_effect = lambda *_a, **_k: state.issues

        def dispatch_side_effect(**kwargs: Any) -> DispatchResult:
            number = kwargs["issue"]["number"]
            return state.results.get(number, DispatchResult.STARTED)

        dispatch.side_effect = dispatch_side_effect
        yield state


class TestResolvedLogLevel:
    """The coordinator passes the resolved level, not None, to dispatched commands."""

    def test_main_passes_info_without_log_level_flag(self) -> None:
        with (
            patch(
                "mcp_coder.cli.commands.coordinator.commands.execute_coordinator_run"
            ) as execute,
            patch("mcp_coder.cli.pipeline.setup_logging"),
            patch("sys.argv", ["mcp-coder", "coordinator", "--repo", "x"]),
        ):
            execute.return_value = 0
            assert main() == 0

        assert execute.call_args[0][0].log_level == "INFO"

    def test_run_passes_args_log_level_to_dispatch(self, run: _Run) -> None:
        run.issues = [make_issue_data(number=1, labels=["status-05:plan-ready"])]

        execute_coordinator_run(_args())

        assert run.dispatch.call_args.kwargs["log_level"] == "INFO"

    def test_dispatch_command_contains_log_level_info(self) -> None:
        jenkins = MagicMock()
        jenkins.start_job.return_value = 1
        issue = make_issue_data(number=7, labels=["status-02:awaiting-planning"])

        dispatch_workflow(
            issue=issue,
            workflow_name="create-plan",
            repo_config={
                "repo_url": "https://github.com/user/repo.git",
                "executor_job_path": JOB,
                "github_credentials_id": "github-pat-123",
            },
            repo_name="repo",
            jenkins_client=jenkins,
            issue_manager=MagicMock(),
            branch_manager=MagicMock(),
            log_level="INFO",
        )

        command = jenkins.start_job.call_args[0][1]["COMMAND"]
        assert "--log-level INFO" in command


class TestDispatchLines:
    """Dispatch and busy-executor lines are OUTPUT."""

    def test_successful_dispatch_logged_at_output(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        caplog.set_level(OUTPUT)
        jenkins = MagicMock()
        jenkins.start_job.return_value = 1
        jenkins.get_job_status.return_value = MagicMock(url="https://j/b/1/")
        issue = make_issue_data(number=7, labels=["status-02:awaiting-planning"])
        issue_manager = MagicMock()
        issue_manager.transition_issue_label.return_value = True

        result = dispatch_workflow(
            issue=issue,
            workflow_name="create-plan",
            repo_config={
                "repo_url": "https://github.com/user/repo.git",
                "executor_job_path": JOB,
                "github_credentials_id": "github-pat-123",
            },
            repo_name="repo",
            jenkins_client=jenkins,
            issue_manager=issue_manager,
            branch_manager=MagicMock(),
            log_level="INFO",
        )

        assert result is DispatchResult.STARTED
        messages = _output_messages(caplog)
        assert len(messages) == 1
        assert messages[0].startswith(
            "Successfully dispatched create-plan workflow for issue #7: "
        )

    def test_busy_executor_logged_at_output(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        caplog.set_level(OUTPUT)
        client = MagicMock()
        client.get_recent_builds.return_value = [_waiting_build(42)]

        assert find_waiting_build(client, JOB) is not None

        assert _output_messages(caplog) == [
            f"Executor job '{JOB}' busy: build #42 is waiting for an agent "
            f"(https://jenkins.example.com/{JOB}/42/)"
        ]


class TestEndLine:
    """The end line counts the started workflows."""

    def test_counts_only_started_dispatches(
        self, run: _Run, caplog: pytest.LogCaptureFixture
    ) -> None:
        caplog.set_level(OUTPUT)
        run.issues = [
            make_issue_data(number=1, labels=["status-05:plan-ready"]),
            make_issue_data(number=2, labels=["status-05:plan-ready"]),
        ]
        run.results[2] = DispatchResult.NOT_STARTED

        assert execute_coordinator_run(_args()) == 0

        assert run.dispatch.call_count == 2
        assert (
            "Finished dispatching eligible issues: 1 workflow(s) started"
            in _output_messages(caplog)
        )

    def test_nothing_to_dispatch_logs_only_end_line(
        self, run: _Run, caplog: pytest.LogCaptureFixture
    ) -> None:
        caplog.set_level(1)

        assert execute_coordinator_run(_args()) == 0

        run.dispatch.assert_not_called()
        assert _output_messages(caplog) == [
            "Finished dispatching eligible issues: 0 workflow(s) started"
        ]
        assert not any("====" in r.getMessage() for r in caplog.records)
