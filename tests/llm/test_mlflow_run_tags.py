"""Tests for the run tags set on new MLflow runs."""

from importlib.metadata import PackageNotFoundError
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.llm.mlflow_conversation_logger import (
    _mcp_coder_version,
    _run_tags,
    mlflow_conversation,
)

_MODULE = "mcp_coder.llm.mlflow_conversation_logger"

_JENKINS_ENV = {
    "JOB_NAME": "Windows-Agents/Executor",
    "BUILD_NUMBER": "2935",
    "BUILD_URL": "https://jenkins.example/job/Executor/2935/",
    "EXECUTOR_NUMBER": "3",
}


@pytest.fixture(autouse=True)
def _clear_ci_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Run every test without the Jenkins variables of the surrounding build."""
    for var in (
        "JOB_NAME",
        "BUILD_NUMBER",
        "BUILD_URL",
        "WORKSPACE",
        "EXECUTOR_NUMBER",
    ):
        monkeypatch.delenv(var, raising=False)


def _enabled_logger(has_session: bool) -> MagicMock:
    mock_logger = MagicMock()
    mock_logger._is_enabled.return_value = True
    mock_logger.has_session.return_value = has_session
    mock_logger.current_step.return_value = 0
    return mock_logger


class TestRunTags:
    """Tests for ``_run_tags``."""

    def test_full_metadata(self, github_remote_repo: Path) -> None:
        """Repo, issue, branch, workflow and version tags; no ci.* tags locally."""
        tags = _run_tags(
            {
                "branch_name": "1649-x",
                "working_directory": str(github_remote_repo),
                "workflow": "implement",
            }
        )

        assert tags["repo"] == "owner/repo"
        assert tags["issue_number"] == "1649"
        assert tags["branch_name"] == "1649-x"
        assert tags["workflow"] == "implement"
        assert tags["mcp_coder_version"]
        assert not [key for key in tags if key.startswith("ci.")]

    def test_jenkins_env_adds_ci_tags(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """The four Jenkins variables become ci.* tags."""
        for var, value in _JENKINS_ENV.items():
            monkeypatch.setenv(var, value)

        tags = _run_tags({})

        assert tags["ci.job_name"] == _JENKINS_ENV["JOB_NAME"]
        assert tags["ci.build_number"] == _JENKINS_ENV["BUILD_NUMBER"]
        assert tags["ci.build_url"] == _JENKINS_ENV["BUILD_URL"]
        assert tags["ci.executor"] == _JENKINS_ENV["EXECUTOR_NUMBER"]

    def test_branch_without_number(self, github_remote_repo: Path) -> None:
        """A branch without a leading number yields no issue_number tag."""
        tags = _run_tags(
            {"branch_name": "feature", "working_directory": str(github_remote_repo)}
        )

        assert "issue_number" not in tags
        assert tags["branch_name"] == "feature"

    def test_no_working_directory(self) -> None:
        """Without working_directory there is no repo tag and no git lookup."""
        with patch(f"{_MODULE}.get_repository_identifier") as mock_identifier:
            tags = _run_tags({"branch_name": "1649-x"})

        mock_identifier.assert_not_called()
        assert "repo" not in tags
        assert "workflow" not in tags

    def test_no_origin(self, git_repo: tuple[Any, Path]) -> None:
        """A repository without origin yields no repo tag."""
        _, project_dir = git_repo

        tags = _run_tags({"working_directory": str(project_dir)})

        assert "repo" not in tags

    def test_no_none_or_empty_values(self) -> None:
        """Only non-empty string values are returned."""
        tags = _run_tags({"workflow": None, "branch_name": ""})

        assert set(tags) == {"mcp_coder_version"}
        assert all(isinstance(value, str) and value for value in tags.values())


class TestMcpCoderVersion:
    """Tests for ``_mcp_coder_version``."""

    def test_fallback_when_not_installed(self) -> None:
        """A missing distribution falls back to the dev placeholder."""
        with patch(f"{_MODULE}.version", side_effect=PackageNotFoundError):
            assert _mcp_coder_version() == "0.0.0.dev0+unknown"

    def test_installed_version(self) -> None:
        """The installed distribution's version is returned."""
        with patch(f"{_MODULE}.version", return_value="1.2.3"):
            assert _mcp_coder_version() == "1.2.3"


class TestMlflowConversationTags:
    """Tests for the tags ``mlflow_conversation`` passes to ``start_run``."""

    @patch(f"{_MODULE}._run_tags", return_value={"workflow": "implement"})
    @patch(f"{_MODULE}.get_mlflow_logger")
    def test_new_run_gets_run_tags(
        self, mock_get_logger: MagicMock, mock_run_tags: MagicMock
    ) -> None:
        """A new run gets the provider tag and the ``_run_tags`` result."""
        mock_logger = _enabled_logger(has_session=False)
        mock_get_logger.return_value = mock_logger

        with mlflow_conversation(prompt="hi", provider="claude") as result:
            result["response_data"] = {"text": "ok", "provider": "claude"}

        mock_run_tags.assert_called_once()
        tags = mock_logger.start_run.call_args.kwargs["tags"]
        assert tags == {"provider": "claude", "workflow": "implement"}

    @patch(f"{_MODULE}._run_tags", return_value={"workflow": "implement"})
    @patch(f"{_MODULE}.get_mlflow_logger")
    def test_resuming_run_skips_run_tags(
        self, mock_get_logger: MagicMock, mock_run_tags: MagicMock
    ) -> None:
        """A resumed run computes no run tags."""
        mock_logger = _enabled_logger(has_session=True)
        mock_get_logger.return_value = mock_logger

        with mlflow_conversation(
            prompt="hi", provider="claude", session_id="sid-1"
        ) as result:
            result["response_data"] = {"text": "ok", "provider": "claude"}

        mock_run_tags.assert_not_called()
        tags = mock_logger.start_run.call_args.kwargs["tags"]
        assert tags == {"provider": "claude"}

    @patch(f"{_MODULE}._run_tags", side_effect=RuntimeError("git broke"))
    @patch(f"{_MODULE}.get_mlflow_logger")
    def test_run_tags_failure_does_not_break_call(
        self, mock_get_logger: MagicMock, _mock_run_tags: MagicMock
    ) -> None:
        """A failing ``_run_tags`` leaves only the provider tag."""
        mock_logger = _enabled_logger(has_session=False)
        mock_get_logger.return_value = mock_logger

        with mlflow_conversation(prompt="hi", provider="claude") as result:
            result["response_data"] = {"text": "ok", "provider": "claude"}

        tags = mock_logger.start_run.call_args.kwargs["tags"]
        assert tags == {"provider": "claude"}
        mock_logger.end_run.assert_called_once()
