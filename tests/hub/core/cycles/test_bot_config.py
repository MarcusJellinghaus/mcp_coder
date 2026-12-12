"""Tests for ``bot_config``: the executor-config check of the bot."""

from __future__ import annotations

from typing import Any

import pytest

from mcp_coder.hub.core.cycles import bot_config
from mcp_coder.hub.core.cycles.bot_config import bot_config_error
from mcp_coder.hub.core.model import RepoName


def test_bot_config_error_returns_the_validation_message(
    config_errors: dict[str, str],
) -> None:
    config_errors["b"] = "missing executor_job_path"
    assert bot_config_error(RepoName("a")) is None
    assert bot_config_error(RepoName("b")) == "missing executor_job_path"


_VALID_CONFIG: dict[str, Any] = {
    "repo_url": "https://github.com/o/a.git",
    "executor_job_path": "Folder/a",
    "github_credentials_id": "cred",
}


@pytest.mark.parametrize(
    ("config", "no_job_path"),
    [
        ({**_VALID_CONFIG, "executor_job_path": None}, True),
        ({**_VALID_CONFIG, "repo_url": None}, False),
        (_VALID_CONFIG, None),
    ],
    ids=["no-job-path", "invalid-section", "valid"],
)
def test_bot_config_problem_splits_the_kinds(
    monkeypatch: pytest.MonkeyPatch,
    config: dict[str, Any],
    no_job_path: bool | None,
) -> None:
    monkeypatch.setattr(bot_config, "load_repo_config", lambda _repo: dict(config))
    problem = bot_config.bot_config_problem(RepoName("a"))
    if no_job_path is None:
        assert problem is None
        assert bot_config_error(RepoName("a")) is None
        return
    assert problem is not None
    assert problem.no_job_path is no_job_path
    assert "coordinator.repos.a" in problem.message
    assert bot_config_error(RepoName("a")) == problem.message


def test_bot_config_problem_unreadable_section_is_a_repo_problem(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def broken(_repo: str) -> dict[str, Any]:
        raise ValueError("executor_os must be a string")

    monkeypatch.setattr(bot_config, "load_repo_config", broken)
    problem = bot_config.bot_config_problem(RepoName("a"))
    assert problem == bot_config.BotConfigProblem(False, "executor_os must be a string")
    assert bot_config_error(RepoName("a")) == "executor_os must be a string"
