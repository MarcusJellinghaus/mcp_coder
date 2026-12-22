"""Tests for the escalations mapping returned by check_pr_health()."""

from typing import Any

import pytest

from mcp_coder.mcp_workspace_github import IssueData
from mcp_coder.workflows.pr_health.checks import check_pr_health
from tests.workflows.pr_health.test_checks import (
    REPO_CONFIG,
    _make_pr_issue,
    _setup,
)

ALERT: dict[str, Any] = {
    "number": 51,
    "rule_id": "py/sql-injection",
    "rule_description": "SQL injection",
    "message": "This query depends on user input",
    "path": "src/x.py",
    "line": 1,
}


class TestCheckPrHealthEscalations:
    """check_pr_health() returns the issues whose label update succeeded."""

    @pytest.mark.parametrize(
        ("attribute", "value", "expected_label"),
        [
            ("mergeable_state", "dirty", "status-71:merge-conflict"),
            (
                "ci_status",
                {
                    "run": {"status": "completed", "conclusion": "failure"},
                    "jobs": [],
                },
                "status-81:failing-ci",
            ),
            (
                "alerts",
                {"alerts": [ALERT], "skipped": None, "final": True},
                "status-91:pr-review-comments",
            ),
        ],
        ids=["merge_conflict", "failing_ci", "alerts"],
    )
    def test_successful_escalation_is_returned(
        self,
        monkeypatch: pytest.MonkeyPatch,
        attribute: str,
        value: Any,
        expected_label: str,
    ) -> None:
        """A successful label update maps the issue number to the target label."""
        _, _, pr_cache = _setup(monkeypatch)
        getattr(pr_cache, attribute).return_value = value

        result = check_pr_health("test-repo", REPO_CONFIG, [_make_pr_issue(999)])

        assert result == {999: expected_label}

    def test_failed_label_update_is_not_returned(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A detected conflict whose label update fails is not reported."""
        issue_manager, _, pr_cache = _setup(monkeypatch)
        pr_cache.mergeable_state.return_value = "dirty"
        issue_manager.transition_issue_label.return_value = False

        result = check_pr_health("test-repo", REPO_CONFIG, [_make_pr_issue(999)])

        assert result == {}

    @pytest.mark.parametrize(
        ("repo_config", "issue"),
        [
            (REPO_CONFIG, _make_pr_issue(1, labels=["status-05:plan-ready"])),
            ({"repo_url": "not-a-url"}, _make_pr_issue(1)),
        ],
        ids=["no_status_10_issue", "setup_failure"],
    )
    def test_returns_empty_dict_without_escalation(
        self,
        monkeypatch: pytest.MonkeyPatch,
        repo_config: dict[str, str],
        issue: IssueData,
    ) -> None:
        """No status-10 issue or a setup failure returns an empty mapping."""
        _setup(monkeypatch)

        result = check_pr_health("test-repo", repo_config, [issue])

        assert result == {}
