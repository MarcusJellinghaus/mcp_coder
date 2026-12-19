"""Unit tests for the issue_conversation gate of the coordinator cycle."""

import logging

import pytest

from mcp_coder.mcp_workspace_github import IssueData
from mcp_coder.workflows.coordinator.cycle import _drop_issue_conversation
from tests.github_factories import make_issue_data

ANALYSIS = "status-11:issue-analysis-bot"
PLAN_READY = "status-05:plan-ready"


def _issue(number: int, label: str) -> IssueData:
    return make_issue_data(number=number, labels=[label])


def _warnings(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]


class TestDropIssueConversation:
    """_drop_issue_conversation keeps status-11 issues only with the flag on."""

    def test_enabled_returns_issues_unchanged(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        issues = [_issue(1, ANALYSIS), _issue(2, PLAN_READY)]

        with caplog.at_level(logging.DEBUG):
            result = _drop_issue_conversation("repo_a", issues, True)

        assert result == issues
        assert _warnings(caplog) == []

    def test_disabled_drops_analysis_issues_and_warns_once(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        issues = [
            _issue(1, ANALYSIS),
            _issue(2, PLAN_READY),
            _issue(3, ANALYSIS),
            _issue(4, PLAN_READY),
        ]

        with caplog.at_level(logging.DEBUG):
            result = _drop_issue_conversation("repo_a", issues, False)

        assert [issue["number"] for issue in result] == [2, 4]
        warnings = _warnings(caplog)
        assert len(warnings) == 1
        message = warnings[0]
        assert "repo_a" in message
        assert ANALYSIS in message
        assert "issue_conversation" in message
        assert "#1: `mcp-coder gh-tool set-status status-01:created --issue 1`" in (
            message
        )
        assert "#3: `mcp-coder gh-tool set-status status-01:created --issue 3`" in (
            message
        )
        assert "run in that repo's checkout" in message

    def test_disabled_does_not_mutate_input(self) -> None:
        issues = [_issue(1, ANALYSIS), _issue(2, PLAN_READY)]

        _drop_issue_conversation("repo_a", issues, False)

        assert [issue["number"] for issue in issues] == [1, 2]
        assert issues[0]["labels"] == [ANALYSIS]

    def test_disabled_without_analysis_issues_logs_nothing(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        issues = [_issue(2, PLAN_READY)]

        with caplog.at_level(logging.DEBUG):
            result = _drop_issue_conversation("repo_a", issues, False)

        assert result == issues
        assert _warnings(caplog) == []
