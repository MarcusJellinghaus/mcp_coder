"""Fixtures shared by the tests of the analyse-issue steps."""

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from mcp_coder.mcp_workspace_github import BodyTrust, BodyTrustResult
from mcp_coder.workflow_utils.runtime import RunContext
from mcp_coder.workflows.analyse_issue import steps
from mcp_coder.workflows.analyse_issue.definition import ANALYSE_ISSUE

from ._helpers import FULL_NAME, ISSUE_NUMBER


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
    manager.repo_identifier.full_name = FULL_NAME
    manager.repo_identifier.hostname = "github.com"
    manager.list_dependencies.return_value = []
    monkeypatch.setattr(steps, "IssueManager", MagicMock(return_value=manager))
    return manager


@pytest.fixture(name="trust")
def fixture_trust(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    mock = MagicMock(return_value=BodyTrustResult(status=BodyTrust.TRUSTED, reason=""))
    monkeypatch.setattr(steps, "evaluate_body_trust", mock)
    return mock


@pytest.fixture(name="trusted", autouse=True)
def fixture_trusted(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    mock = MagicMock(return_value=frozenset())
    monkeypatch.setattr(steps, "get_trusted_commenters", mock)
    return mock
